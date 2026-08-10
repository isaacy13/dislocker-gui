"""Elevation helper tests."""

from __future__ import annotations

from pathlib import Path

from dislocker_gui.deps import discover_deps
from dislocker_gui.elevate import needs_elevation
from dislocker_gui.models import MountRequest, UnlockMethod
from dislocker_gui.platform.mock import MockMountBackend
from dislocker_gui.runner import mount_volume


def test_needs_elevation_false_when_root(monkeypatch) -> None:
    monkeypatch.setattr("dislocker_gui.elevate.os.geteuid", lambda: 0)
    assert needs_elevation() is False


def test_needs_elevation_true_when_unprivileged(monkeypatch) -> None:
    monkeypatch.setattr("dislocker_gui.elevate.os.geteuid", lambda: 1000)
    assert needs_elevation() is True


def test_mount_skips_elevation_when_euid_zero(app_state_dir: Path, monkeypatch) -> None:
    """Root processes must mount in-process (no pkexec/osascript)."""
    monkeypatch.setattr("dislocker_gui.runner.os.geteuid", lambda: 0)

    called = {"elevated": False}

    def boom(*_args, **_kwargs):
        called["elevated"] = True
        raise AssertionError("elevation should be skipped when euid==0")

    monkeypatch.setattr("dislocker_gui.elevate.run_elevated_mount", boom)

    deps = discover_deps("linux")
    deps.missing_core.clear()
    deps.paths["dislocker"] = "/mock/dislocker"
    req = MountRequest(
        volume="/dev/sdb1",
        method=UnlockMethod.USER_PASSWORD,
        secret="ok",
        readonly=True,
    )
    session = mount_volume(
        req,
        deps,
        backend=MockMountBackend(),
        mock=False,  # exercise real elevation gate
        session_file=app_state_dir / "session.json",
        elevated=False,
    )
    assert called["elevated"] is False
    assert session.device == "/dev/sdb1"
    assert Path(session.clear_mount).is_dir()
