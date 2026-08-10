"""Linux mount rollback tests with mocked subprocess."""

from __future__ import annotations

from pathlib import Path

from dislocker_gui.models import DepsStatus, MountRequest, RunnerError, UnlockMethod
from dislocker_gui.platform import linux as linux_mod
from dislocker_gui.util.proc import CommandResult


def test_linux_mount_rolls_back_when_loop_mount_fails(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(
        linux_mod.paths,
        "staging_dir",
        lambda home=None: tmp_path / "staging",
    )
    monkeypatch.setattr(
        linux_mod.paths,
        "ensure_dir",
        lambda p, mode=0o700: Path(p).mkdir(parents=True, exist_ok=True) or Path(p),
    )

    calls: list[tuple[str, ...]] = []

    def fake_run(argv, **kwargs):
        calls.append(tuple(argv))
        cmd = argv[0]
        if cmd.endswith("dislocker") or cmd == "/usr/bin/dislocker":
            # Simulate successful FUSE unlock by creating dislocker-file.
            fuse_mp = Path(argv[-1])
            fuse_mp.mkdir(parents=True, exist_ok=True)
            (fuse_mp / "dislocker-file").write_text("x", encoding="utf-8")
            return CommandResult(argv=tuple(argv), returncode=0, stdout="", stderr="")
        if "blkid" in cmd:
            return CommandResult(argv=tuple(argv), returncode=0, stdout="ntfs\n", stderr="")
        if cmd.endswith("mount") or cmd == "/bin/mount":
            return CommandResult(argv=tuple(argv), returncode=1, stdout="", stderr="mount failed")
        if cmd.endswith("umount") or cmd == "/bin/umount":
            return CommandResult(argv=tuple(argv), returncode=0, stdout="", stderr="")
        return CommandResult(argv=tuple(argv), returncode=0, stdout="", stderr="")

    monkeypatch.setattr(linux_mod, "run", fake_run)

    deps = DepsStatus(
        platform="linux",
        paths={
            "dislocker": "/usr/bin/dislocker",
            "mount": "/bin/mount",
            "umount": "/bin/umount",
            "blkid": "/sbin/blkid",
        },
    )
    req = MountRequest(
        volume="/dev/sdb1",
        method=UnlockMethod.USER_PASSWORD,
        secret="pw",
        readonly=True,
    )
    logs: list[str] = []
    backend = linux_mod.LinuxMountBackend()
    try:
        backend.mount(req, deps, logs.append)
        failed = False
    except RunnerError as exc:
        failed = True
        assert "mount failed" in str(exc).lower()
    assert failed
    assert any("Rolling back" in line for line in logs)
    # Rollback should attempt umount of fuse/clear staging.
    assert any(argv and argv[0].endswith("umount") for argv in calls)
    # Secret must never appear in argv.
    assert all("pw" not in " ".join(argv) for argv in calls)
