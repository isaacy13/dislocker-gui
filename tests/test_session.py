"""Session persistence tests."""

from __future__ import annotations

from pathlib import Path

from dislocker_gui.models import MountSession
from dislocker_gui.session import clear_session, load_session, save_session


def test_session_roundtrip(tmp_path: Path) -> None:
    path = tmp_path / "session.json"
    session = MountSession(
        device="/dev/sdb1",
        fuse_mount="/tmp/fuse",
        clear_mount="/tmp/clear",
        readonly=True,
        platform="linux",
        filesystem="ntfs",
    )
    save_session(session, path)
    assert path.exists()
    assert oct(path.stat().st_mode & 0o777) == "0o600"
    loaded = load_session(path)
    assert loaded is not None
    assert loaded.device == "/dev/sdb1"
    assert loaded.clear_mount == "/tmp/clear"
    clear_session(path)
    assert load_session(path) is None


def test_invalid_session_returns_none(tmp_path: Path) -> None:
    path = tmp_path / "session.json"
    path.write_text("{not-json", encoding="utf-8")
    assert load_session(path) is None
