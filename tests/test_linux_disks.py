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


def test_lsblk_probes_unknown_fstype(monkeypatch) -> None:
    payload = """
    {
      "blockdevices": [
        {
          "name": "sdc",
          "path": "/dev/sdc",
          "size": "1800000000000",
          "type": "disk",
          "fstype": null,
          "label": null,
          "mountpoint": null,
          "rm": true
        }
      ]
    }
    """

    def fake_run(argv, **kwargs):
        return CR(argv=tuple(argv), returncode=0, stdout=payload, stderr="")

    monkeypatch.setattr(linux_mod, "run", fake_run)

    from dislocker_gui.util.bitlocker import ProbeResult, ProbeStatus

    monkeypatch.setattr(
        linux_mod,
        "probe_bitlocker_device_result",
        lambda device: (
            ProbeResult(ProbeStatus.BITLOCKER, path_tried=device)
            if device == "/dev/sdc"
            else ProbeResult(ProbeStatus.NOT_BITLOCKER, path_tried=device)
        ),
    )
    provider = linux_mod.LinuxDiskProvider()
    entries = provider.list_disks()
    assert len(entries) == 1
    assert entries[0].bitlocker
    assert entries[0].fstype == "BitLocker"
    assert entries[0].label == "BitLocker"
    assert entries[0].size_bytes == 1800000000000
