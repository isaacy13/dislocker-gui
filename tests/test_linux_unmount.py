"""Linux force/lazy unmount escalation tests."""

from __future__ import annotations

from pathlib import Path

from dislocker_gui.models import DepsStatus, MountSession
from dislocker_gui.platform import linux as linux_mod
from dislocker_gui.util.proc import CommandResult


def test_linux_unmount_escalates_force_then_lazy(tmp_path: Path, monkeypatch) -> None:
    base = tmp_path / "linux-1"
    fuse = base / "fuse"
    clear = base / "clear"
    fuse.mkdir(parents=True)
    clear.mkdir(parents=True)
    calls: list[tuple[str, ...]] = []

    def fake_run(argv, **kwargs):
        calls.append(tuple(argv))
        cmd = tuple(argv)
        if cmd[0] == "sync":
            return CommandResult(argv=cmd, returncode=0, stdout="", stderr="")
        if cmd == ("umount", str(clear)):
            return CommandResult(argv=cmd, returncode=1, stdout="", stderr="target is busy")
        if cmd == ("umount", "-f", str(clear)):
            return CommandResult(argv=cmd, returncode=1, stdout="", stderr="still busy")
        if cmd == ("umount", "-l", str(clear)):
            return CommandResult(argv=cmd, returncode=0, stdout="", stderr="")
        if str(fuse) in cmd:
            return CommandResult(argv=cmd, returncode=0, stdout="", stderr="")
        return CommandResult(argv=cmd, returncode=0, stdout="", stderr="")

    monkeypatch.setattr(linux_mod, "run", fake_run)
    monkeypatch.setattr(linux_mod, "_cleanup_staging", lambda _s: None)

    session = MountSession(
        device="/dev/sdb1",
        fuse_mount=str(fuse),
        clear_mount=str(clear),
        readonly=False,
        platform="linux",
    )
    deps = DepsStatus(platform="linux", paths={"umount": "umount"})
    logs: list[str] = []
    linux_mod.LinuxMountBackend().unmount(session, deps, logs.append)

    assert ("umount", str(clear)) in calls
    assert ("umount", "-f", str(clear)) in calls
    assert ("umount", "-l", str(clear)) in calls
    assert any("Safely ejected" in line for line in logs)
