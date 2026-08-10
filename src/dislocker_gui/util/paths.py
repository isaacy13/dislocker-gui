"""Platform state/config directory helpers."""

from __future__ import annotations

import contextlib
import os
import sys
from pathlib import Path

APP_NAME = "dislocker-gui"


def state_dir(home: Path | None = None) -> Path:
    """
    Return the per-user state directory for session files.

    Linux: $XDG_STATE_HOME/dislocker-gui or ~/.local/state/dislocker-gui
    macOS: ~/Library/Application Support/dislocker-gui
    """
    home = home or Path.home()
    if sys.platform == "darwin":
        return home / "Library" / "Application Support" / APP_NAME
    xdg = os.environ.get("XDG_STATE_HOME")
    base = Path(xdg) if xdg else home / ".local" / "state"
    return base / APP_NAME


def staging_dir(home: Path | None = None) -> Path:
    """Private directory for FUSE/clear mount staging points."""
    return state_dir(home) / "staging"


def session_path(home: Path | None = None) -> Path:
    """Path to the active mount session JSON file."""
    return state_dir(home) / "session.json"


def ensure_dir(path: Path, mode: int = 0o700) -> Path:
    """Create a directory with restrictive permissions."""
    path.mkdir(parents=True, exist_ok=True)
    with contextlib.suppress(OSError):
        path.chmod(mode)
    return path
