"""Darwin force-unmount escalation tests."""

from __future__ import annotations

from pathlib import Path

from dislocker_gui.models import DepsStatus, MountSession
from dislocker_gui.platform import darwin as darwin_mod
from dislocker_gui.util.proc import CommandResult


def test_darwin_unmount_escalates_to_force(tmp_path: Path, monkeypatch) -> None:
    fuse = tmp_path / "darwin-1" / "fuse"
    fuse.mkdir(parents=True)
    clear = tmp_path / "Volumes" / "BitLocker"
    clear.mkdir(parents=True)

    calls: list[tuple[str, ...]] = []

    def fake_run(argv, **kwargs):
        calls.append(tuple(argv))
        cmd = tuple(argv)
        # Soft clear-mount fails busy; force succeeds.
        if cmd[:2] == ("diskutil", "unmount") and "force" not in cmd and str(clear) in cmd:
            return CommandResult(argv=cmd, returncode=1, stdout="", stderr="Resource busy")
        if cmd[:3] == ("diskutil", "unmount", "force") and str(clear) in cmd:
            return CommandResult(argv=cmd, returncode=0, stdout="", stderr="")
        if cmd[0] == "umount" and str(clear) in cmd and "-f" not in cmd:
            return CommandResult(argv=cmd, returncode=1, stdout="", stderr="busy")
        if cmd[:2] == ("hdiutil", "detach") and "-force" not in cmd:
            return CommandResult(argv=cmd, returncode=1, stdout="", stderr="busy")
        if cmd[:3] == ("hdiutil", "detach", "-force"):
            return CommandResult(argv=cmd, returncode=0, stdout="", stderr="")
        if cmd[0] == "umount" and str(fuse) in cmd:
            return CommandResult(argv=cmd, returncode=0, stdout="", stderr="")
        if cmd[0] == "lsof":
            return CommandResult(argv=cmd, returncode=1, stdout="", stderr="")
        if cmd[0] == "sync":
            return CommandResult(argv=cmd, returncode=0, stdout="", stderr="")
        return CommandResult(
            argv=cmd, returncode=0, stdout="", stderr=f"unexpected {' '.join(cmd)}"
        )

    monkeypatch.setattr(darwin_mod, "run", fake_run)

    session = MountSession(
        device="/dev/disk9s1",
        fuse_mount=str(fuse),
        clear_mount=str(clear),
        readonly=True,
        platform="darwin",
        raw_disk="/dev/disk99",
        filesystem="exfat",
    )
    deps = DepsStatus(
        platform="darwin",
        paths={
            "umount": "umount",
            "hdiutil": "hdiutil",
            "diskutil": "diskutil",
        },
    )
    logs: list[str] = []
    darwin_mod.DarwinMountBackend().unmount(session, deps, logs.append)

    assert any("Forcing volume unmount" in line for line in logs)
    assert any(c[:3] == ("diskutil", "unmount", "force") for c in calls)
    assert any(c[:3] == ("hdiutil", "detach", "-force") for c in calls)
    assert any("Safely ejected" in line for line in logs)


def test_darwin_force_skips_soft_attempts(tmp_path: Path, monkeypatch) -> None:
    fuse = tmp_path / "darwin-2" / "fuse"
    fuse.mkdir(parents=True)
    clear = tmp_path / "Volumes" / "BitLocker2"
    clear.mkdir(parents=True)
    calls: list[tuple[str, ...]] = []

    def fake_run(argv, **kwargs):
        calls.append(tuple(argv))
        if argv[0] == "lsof":
            return CommandResult(argv=tuple(argv), returncode=1, stdout="", stderr="")
        return CommandResult(argv=tuple(argv), returncode=0, stdout="", stderr="")

    monkeypatch.setattr(darwin_mod, "run", fake_run)
    session = MountSession(
        device="/dev/disk9s1",
        fuse_mount=str(fuse),
        clear_mount=str(clear),
        readonly=True,
        platform="darwin",
        raw_disk="/dev/disk99",
    )
    deps = DepsStatus(
        platform="darwin",
        paths={"umount": "umount", "hdiutil": "hdiutil", "diskutil": "diskutil"},
    )
    darwin_mod.DarwinMountBackend().unmount(session, deps, lambda _m: None, force=True)

    # Soft diskutil unmount (without force) must not run for clear mount.
    soft_clear = [
        c
        for c in calls
        if c[:2] == ("diskutil", "unmount") and "force" not in c and str(clear) in c
    ]
    assert soft_clear == []
    assert any(c[:3] == ("diskutil", "unmount", "force") for c in calls)
    assert any(c[:3] == ("hdiutil", "detach", "-force") for c in calls)


def test_darwin_session_inactive_when_device_missing(tmp_path: Path) -> None:
    clear = tmp_path / "mnt"
    clear.mkdir()
    session = MountSession(
        device="/dev/disk-does-not-exist-xyz",
        fuse_mount=str(tmp_path / "fuse"),
        clear_mount=str(clear),
        platform="darwin",
    )
    assert darwin_mod.DarwinMountBackend().session_active(session) is False
