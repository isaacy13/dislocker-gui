"""Mock backend + runner integration tests."""

from __future__ import annotations

from pathlib import Path

from dislocker_gui.deps import discover_deps
from dislocker_gui.models import MountRequest, UnlockMethod
from dislocker_gui.platform.mock import MockMountBackend
from dislocker_gui.runner import mount_volume, reconcile_session, unmount_volume
from dislocker_gui.util import paths


def test_mock_mount_unmount(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    # Re-import path helpers pick up env via Path.home still — override state_dir.
    monkeypatch.setattr(paths, "state_dir", lambda home=None: tmp_path / "state" / "dislocker-gui")
    monkeypatch.setattr(
        paths, "staging_dir", lambda home=None: tmp_path / "state" / "dislocker-gui" / "staging"
    )
    monkeypatch.setattr(
        paths,
        "session_path",
        lambda home=None: tmp_path / "state" / "dislocker-gui" / "session.json",
    )

    session_file = paths.session_path()
    backend = MockMountBackend()
    deps = discover_deps("linux")
    # Force core_ok for mock elevated path
    deps.missing_core.clear()
    deps.paths["dislocker"] = "/mock/dislocker"

    logs: list[str] = []
    req = MountRequest(
        volume="/dev/sdb1",
        method=UnlockMethod.USER_PASSWORD,
        secret="password",
        readonly=True,
    )
    session = mount_volume(
        req,
        deps,
        log=logs.append,
        backend=backend,
        mock=True,
        session_file=session_file,
        elevated=True,
    )
    assert Path(session.clear_mount).is_dir()
    assert (Path(session.clear_mount) / "README.txt").exists()
    active = reconcile_session(deps, backend=backend, mock=True, session_file=session_file)
    assert active is not None

    unmount_volume(
        deps,
        log=logs.append,
        backend=backend,
        mock=True,
        session_file=session_file,
        elevated=True,
    )
    assert reconcile_session(deps, backend=backend, mock=True, session_file=session_file) is None
    assert any("Safely ejected" in line or "ejected" in line.lower() for line in logs)


def test_wrong_password(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(paths, "state_dir", lambda home=None: tmp_path / "s")
    monkeypatch.setattr(paths, "staging_dir", lambda home=None: tmp_path / "s" / "staging")
    monkeypatch.setattr(paths, "session_path", lambda home=None: tmp_path / "s" / "session.json")
    backend = MockMountBackend()
    deps = discover_deps("linux")
    deps.missing_core.clear()
    req = MountRequest(
        volume="/dev/sdb1",
        method=UnlockMethod.USER_PASSWORD,
        secret="wrong",
        readonly=True,
    )
    try:
        mount_volume(
            req,
            deps,
            backend=backend,
            mock=True,
            session_file=paths.session_path(),
            elevated=True,
        )
        raised = False
    except Exception as exc:
        raised = True
        assert "password" in str(exc).lower() or "unlock" in str(exc).lower()
    assert raised
