"""Persist and recover the active mount session."""

from __future__ import annotations

import contextlib
import json
import os
import tempfile
from pathlib import Path

from dislocker_gui.models import MountSession
from dislocker_gui.util.paths import ensure_dir, session_path, state_dir


def save_session(session: MountSession, path: Path | None = None) -> Path:
    """Atomically write session JSON with mode 0600."""
    target = path or session_path()
    ensure_dir(target.parent)
    payload = json.dumps(session.to_dict(), indent=2, sort_keys=True) + "\n"
    fd, tmp_name = tempfile.mkstemp(prefix=".session-", suffix=".tmp", dir=str(target.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
        os.chmod(tmp_name, 0o600)
        os.replace(tmp_name, target)
        os.chmod(target, 0o600)
    finally:
        if os.path.exists(tmp_name):
            with contextlib.suppress(OSError):
                os.unlink(tmp_name)
    return target


def load_session(path: Path | None = None) -> MountSession | None:
    """Load session or return None if missing/invalid."""
    target = path or session_path()
    if not target.is_file():
        return None
    try:
        data = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    if not isinstance(data, dict):
        return None
    try:
        return MountSession.from_dict(data)
    except TypeError:
        return None


def clear_session(path: Path | None = None) -> None:
    """Remove the session file if present."""
    target = path or session_path()
    with contextlib.suppress(OSError):
        target.unlink(missing_ok=True)


def ensure_state_tree() -> Path:
    """Create the state directory tree and return it."""
    return ensure_dir(state_dir())
