"""Linux lsblk parsing tests."""

from __future__ import annotations

from pathlib import Path

from dislocker_gui.platform import linux as linux_mod
from dislocker_gui.util.proc import CommandResult as CR


def test_lsblk_parse(monkeypatch) -> None:
    fixture = Path(__file__).parent / "fixtures" / "lsblk.json"
    payload = fixture.read_text(encoding="utf-8")

    def fake_run(argv, **kwargs):
        assert argv[0] == "lsblk"
        return CR(argv=tuple(argv), returncode=0, stdout=payload, stderr="")

    monkeypatch.setattr(linux_mod, "run", fake_run)
    entries = linux_mod.LinuxDiskProvider().list_disks()
    devices = [e.device for e in entries]
    assert "/dev/sdb1" in devices
    assert "/dev/sda2" in devices
    bitlocker = [e for e in entries if e.bitlocker]
    assert len(bitlocker) == 2
    # BitLocker / removable sorted first
    assert entries[0].bitlocker
