"""Build dislocker argv without putting secrets on the command line."""

from __future__ import annotations

import os
import time
from collections.abc import Mapping
from pathlib import Path

from dislocker_gui.models import MountRequest, UnlockMethod


def build_dislocker_argv(
    dislocker_bin: str,
    req: MountRequest,
    fuse_mount: str,
) -> tuple[list[str], str | None, dict[str, str] | None]:
    """
    Return ``(argv, stdin_data, env_updates)``.

    User passwords are passed via ``DISLOCKER_PASSWORD`` (read by dislocker
    before stdin prompting). Recovery keys use stdin with ``-p``. Secrets are
    never placed on the argv list.
    """
    argv = [dislocker_bin, "-V", req.volume]
    if req.readonly:
        argv.append("-r")

    stdin: str | None = None
    env_updates: dict[str, str] | None = None

    if req.method == UnlockMethod.USER_PASSWORD:
        argv.append("-u")
        # Prefer the env var dislocker documents for non-interactive use.
        env_updates = {"DISLOCKER_PASSWORD": req.secret}
    elif req.method == UnlockMethod.RECOVERY_PASSWORD:
        # Recovery prompts read /dev/tty (not stdin). Pass the key as the
        # optional -p argument; dislocker zeroes it via hide_opt after parse.
        secret = req.secret.replace(" ", "").strip()
        argv.extend(["-p", secret])
    elif req.method == UnlockMethod.BEK_FILE:
        from dislocker_gui.safety import assert_safe_bek_file

        bek = assert_safe_bek_file(req.secret)
        argv.extend(["-f", str(bek)])
    else:
        raise ValueError(f"Unsupported unlock method: {req.method}")

    argv.extend(["--", fuse_mount])
    return argv, stdin, env_updates


def merge_env(updates: Mapping[str, str] | None) -> dict[str, str] | None:
    """Return a full environment mapping with ``updates`` applied, or None."""
    if not updates:
        return None
    env = os.environ.copy()
    env.update(updates)
    return env


def wait_for_dislocker_file(fuse_mount: Path, *, timeout: float = 20.0) -> Path:
    """
    Wait until FUSE presents ``dislocker-file`` under ``fuse_mount``.

    dislocker often returns before macFUSE finishes publishing the virtual file.
    """
    target = fuse_mount / "dislocker-file"
    deadline = time.monotonic() + timeout
    last_listing = ""
    while time.monotonic() < deadline:
        try:
            if target.exists():
                return target
        except OSError:
            pass
        try:
            names = sorted(os.listdir(fuse_mount))
            last_listing = ", ".join(names) if names else "(empty)"
            if "dislocker-file" in names:
                return target
        except OSError as exc:
            last_listing = f"(listdir failed: {exc})"
        time.sleep(0.25)
    detail = f" Mount contents: {last_listing}." if last_listing else ""
    raise FileNotFoundError(f"dislocker did not create dislocker-file under {fuse_mount}.{detail}")


def assert_safe_device(device: str, *, platform: str) -> None:
    """Reject device paths that do not look like local block devices."""
    import re

    if platform == "darwin":
        pattern = r"^/dev/disk\d+(s\d+)?$"
    else:
        # Removable/physical block devices only — no loop/dm (too easy to abuse).
        pattern = (
            r"^/dev/"
            r"(sd[a-z]+\d*|nvme\d+n\d+(p\d+)?|vd[a-z]+\d*|xvd[a-z]+\d*|"
            r"mmcblk\d+(p\d+)?)$"
        )
    if not re.fullmatch(pattern, device):
        raise ValueError(f"Refusing unsafe device path: {device}")


def assert_safe_volume_label(label: str) -> str:
    """Allow only simple volume labels suitable for /Volumes names."""
    import re

    cleaned = label.strip() or "BitLocker"
    if not re.fullmatch(r"[A-Za-z0-9._-]{1,32}", cleaned):
        raise ValueError("Volume label must be 1-32 chars of [A-Za-z0-9._-]")
    return cleaned
