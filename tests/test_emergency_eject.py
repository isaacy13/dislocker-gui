"""Emergency eject when the underlying device node disappears."""

from __future__ import annotations

from pathlib import Path

from dislocker_gui.models import DepsStatus, MountSession
from dislocker_gui.runner import reconcile_session, unmount_volume
from dislocker_gui.session import load_session, save_session


class _RecordingBackend:
    def __init__(self) -> None:
        self.unmount_calls: list[bool] = []

    def mount(self, *args, **kwargs):  # pragma: no cover - unused
        raise NotImplementedError

    def unmount(self, session, deps, log, *, force: bool = False) -> None:
        self.unmount_calls.append(force)
        log(f"unmount force={force}")

    def session_active(self, session: MountSession) -> bool:
        return True


def test_unmount_forces_when_device_missing(tmp_path: Path, monkeypatch) -> None:
    session_file = tmp_path / "session.json"
    staging = tmp_path / "staging" / "linux-1"
    fuse = staging / "fuse"
    clear = staging / "clear"
    fuse.mkdir(parents=True)
    clear.mkdir(parents=True)
    session = MountSession(
        device=str(tmp_path / "missing-block-device"),
        fuse_mount=str(fuse),
        clear_mount=str(clear),
        platform="linux",
    )
    save_session(session, session_file)

    backend = _RecordingBackend()
    deps = DepsStatus(platform="linux", paths={})
    logs: list[str] = []
    # Confine paths: monkeypatch home-based safety by pointing session under staging.
    monkeypatch.setattr(
        "dislocker_gui.runner.assert_safe_session_paths",
        lambda *a, **k: None,
    )
    unmount_volume(
        deps,
        log=logs.append,
        backend=backend,
        mock=False,
        session_file=session_file,
        elevated=True,
    )
    assert backend.unmount_calls == [True]
    assert any("emergency" in line.lower() or "gone" in line.lower() for line in logs)
    assert load_session(session_file) is None


def test_reconcile_emergency_ejects_missing_device(tmp_path: Path, monkeypatch) -> None:
    session_file = tmp_path / "session.json"
    staging = tmp_path / "staging" / "linux-1"
    fuse = staging / "fuse"
    clear = staging / "clear"
    fuse.mkdir(parents=True)
    clear.mkdir(parents=True)
    session = MountSession(
        device=str(tmp_path / "gone"),
        fuse_mount=str(fuse),
        clear_mount=str(clear),
        platform="linux",
    )
    save_session(session, session_file)
    backend = _RecordingBackend()
    monkeypatch.setattr(
        "dislocker_gui.runner.assert_safe_session_paths",
        lambda *a, **k: None,
    )
    monkeypatch.setattr("dislocker_gui.runner.os.geteuid", lambda: 0)
    result = reconcile_session(
        DepsStatus(platform="linux", paths={}),
        backend=backend,
        session_file=session_file,
        log=lambda _m: None,
    )
    assert result is None
    assert backend.unmount_calls == [True]
    assert load_session(session_file) is None
