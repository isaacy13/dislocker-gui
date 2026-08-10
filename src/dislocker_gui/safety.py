"""Safety checks for devices, BEK files, request files, and session mount paths."""

from __future__ import annotations

import contextlib
import json
import os
import re
import stat
from pathlib import Path
from typing import Any

from dislocker_gui.models import MountSession
from dislocker_gui.platform.dislocker_cmd import assert_safe_device, assert_safe_volume_label
from dislocker_gui.util.paths import staging_dir, state_dir

_BEK_NAME = re.compile(r"^[A-Za-z0-9._-]+\.bek$", re.IGNORECASE)
_REQUEST_NAME = re.compile(r"^dislocker-gui-req-.+\.json$")


def assert_safe_bek_file(path_str: str) -> Path:
    """Require an absolute, existing regular file with a .bek-like name."""
    if not path_str or not str(path_str).strip():
        raise ValueError("BEK file path is required")
    path = Path(path_str).expanduser()
    if not path.is_absolute():
        raise ValueError("BEK file path must be absolute")
    try:
        resolved = path.resolve(strict=True)
    except FileNotFoundError as exc:
        raise ValueError(f"BEK file not found: {path}") from exc
    if not resolved.is_file():
        raise ValueError("BEK path must be a regular file")
    if not _BEK_NAME.fullmatch(resolved.name):
        raise ValueError("BEK file name must end in .bek")
    return resolved


def assert_safe_session_paths(session: MountSession, *, home: Path | None = None) -> None:
    """
    Ensure session mount paths are confined before privileged unmount.

    Prevents a user-writable session.json from directing root to unmount
    arbitrary system paths.
    """
    staging = staging_dir(home).resolve()
    fuse = _resolve_absolute(session.fuse_mount)
    clear = _resolve_absolute(session.clear_mount)

    if not _is_under(fuse, staging):
        raise ValueError(f"Refusing unsafe FUSE mount path: {session.fuse_mount}")

    platform = (session.platform or "").lower()
    if platform == "darwin":
        volumes = Path("/Volumes").resolve()
        if not _is_under(clear, volumes):
            raise ValueError(f"Refusing unsafe clear mount path: {session.clear_mount}")
        assert_safe_volume_label(clear.name)
    else:
        # linux + mock: clear mount stays under private staging
        if not _is_under(clear, staging):
            raise ValueError(f"Refusing unsafe clear mount path: {session.clear_mount}")

    if session.raw_disk:
        assert_safe_device(session.raw_disk, platform="darwin")


def load_and_unlink_request(path: Path, *, uid: int, home: Path) -> dict[str, Any]:
    """
    Validate, read, and unlink an elevation request file containing secrets.

    The file must be a regular file owned by ``uid``, not group/world-accessible,
    living directly under ``<state_dir>/requests/``.
    """
    base = (state_dir(home) / "requests").resolve()
    try:
        base_stat = os.lstat(base)
    except OSError as exc:
        raise ValueError(f"request directory unavailable: {exc}") from exc
    if stat.S_ISLNK(base_stat.st_mode) or not stat.S_ISDIR(base_stat.st_mode):
        raise ValueError("request directory must be a real directory")
    if base_stat.st_uid != uid or base_stat.st_mode & 0o022:
        raise ValueError("request directory ownership or mode is unsafe")

    if not path.is_absolute():
        raise ValueError("request path must be absolute")
    try:
        # Resolve the directory prefix only; final component checked via O_NOFOLLOW.
        if path.parent.resolve() != base:
            raise ValueError("request must be inside the request directory")
    except OSError as exc:
        raise ValueError(f"invalid request path: {exc}") from exc

    name = path.name
    if not _REQUEST_NAME.fullmatch(name):
        raise ValueError("request entry name is invalid")

    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
    try:
        fd = os.open(str(base / name), flags)
    except OSError as exc:
        raise ValueError(f"cannot open request: {exc}") from exc
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode):
            raise ValueError("request must be a regular file")
        if info.st_uid != uid:
            raise ValueError("request must be owned by the invoking user")
        if stat.S_IMODE(info.st_mode) & 0o077:
            raise ValueError("request must not be group/world accessible")
        with os.fdopen(fd, "r", encoding="utf-8") as handle:
            fd = -1
            raw = handle.read()
    finally:
        if fd >= 0:
            os.close(fd)

    with contextlib.suppress(OSError):
        os.unlink(base / name)

    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ValueError(f"invalid JSON: {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError("request root must be an object")
    return data


def _resolve_absolute(path_str: str) -> Path:
    path = Path(path_str)
    if not path.is_absolute():
        raise ValueError(f"Mount path must be absolute: {path_str}")
    return path.resolve(strict=False)


def _is_under(path: Path, parent: Path) -> bool:
    try:
        path.relative_to(parent)
        return True
    except ValueError:
        return False
