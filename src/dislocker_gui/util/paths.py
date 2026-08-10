"""Platform state/config directory helpers."""

from __future__ import annotations

import contextlib
import sys
from pathlib import Path

APP_NAME = "dislocker-gui"


def state_dir(home: Path | None = None) -> Path:
    """
    Return the per-user state directory for session files.

    Always home-based (not XDG_STATE_HOME) so the unprivileged GUI and the
    privileged child agree on the same paths after elevation.
    """
    home = home or Path.home()
    if sys.platform == "darwin":
        return home / "Library" / "Application Support" / APP_NAME
    return home / ".local" / "state" / APP_NAME


def staging_dir(home: Path | None = None, *, platform: str | None = None) -> Path:
    """
    Private directory for FUSE/clear mount staging points.

    On macOS this intentionally avoids ``Application Support`` (spaces break
    macFUSE/dislocker mounts). Session JSON still lives under :func:`state_dir`.
    """
    home = home or Path.home()
    plat = platform or sys.platform
    if plat == "darwin":
        return home / "Library" / "Caches" / APP_NAME / "staging"
    return state_dir(home) / "staging"


def session_path(home: Path | None = None) -> Path:
    """Path to the active mount session JSON file."""
    return state_dir(home) / "session.json"


def requests_dir(home: Path | None = None) -> Path:
    """Directory for short-lived elevation request files."""
    return state_dir(home) / "requests"


def ensure_dir(path: Path, mode: int = 0o700) -> Path:
    """Create a directory with restrictive permissions."""
    path.mkdir(parents=True, exist_ok=True)
    with contextlib.suppress(OSError):
        path.chmod(mode)
    return path
