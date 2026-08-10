"""Darwin diskutil plist parsing tests."""

from __future__ import annotations

import plistlib

from dislocker_gui.platform.darwin import parse_diskutil_plist
from dislocker_gui.util.bitlocker import ProbeResult, ProbeStatus


def test_parse_diskutil() -> None:
    data = {
        "AllDisksAndPartitions": [
            {
                "DeviceIdentifier": "disk2",
                "Size": 16000000000,
                "Partitions": [
                    {
                        "DeviceIdentifier": "disk2s1",
                        "Size": 16000000000,
                        "VolumeName": "USB",
                        "Content": "Microsoft Basic Data",
                    }
                ],
            }
        ]
    }
    # Round-trip through plist to mimic real data types
    raw = plistlib.dumps(data)
    parsed = plistlib.loads(raw)
    entries, denied = parse_diskutil_plist(parsed, probe=False)
    assert denied == []
    assert any(e.device == "/dev/disk2s1" for e in entries)
    assert any(e.device == "/dev/disk2" for e in entries)
    assert all(not e.bitlocker for e in entries)


def test_parse_content_bitlocker_string() -> None:
    data = {
        "AllDisksAndPartitions": [
            {
                "DeviceIdentifier": "disk3",
                "Size": 500000000000,
                "Partitions": [
                    {
                        "DeviceIdentifier": "disk3s1",
                        "Size": 500000000000,
                        "Content": "BitLocker",
                    }
                ],
            }
        ]
    }
    entries, denied = parse_diskutil_plist(data, probe=False)
    assert denied == []
    bl = [e for e in entries if e.device == "/dev/disk3s1"]
    assert len(bl) == 1
    assert bl[0].bitlocker
    assert bl[0].fstype == "BitLocker"


def test_parse_probes_microsoft_basic_data(monkeypatch) -> None:
    def fake_probe(device: str) -> ProbeResult:
        if device.endswith("disk40s1"):
            return ProbeResult(ProbeStatus.BITLOCKER, path_tried="/dev/rdisk40s1")
        return ProbeResult(ProbeStatus.NOT_BITLOCKER, path_tried=device)

    monkeypatch.setattr(
        "dislocker_gui.platform.darwin.probe_bitlocker_device_result",
        fake_probe,
    )
    data = {
        "AllDisksAndPartitions": [
            {
                "DeviceIdentifier": "disk40",
                "Size": 1800000000000,
                "Partitions": [
                    {
                        "DeviceIdentifier": "disk40s1",
                        "Size": 1800000000000,
                        "Content": "Microsoft Basic Data",
                    }
                ],
            },
            {
                "DeviceIdentifier": "disk37",
                "Size": 2200000000,
                "Partitions": [
                    {
                        "DeviceIdentifier": "disk37s1",
                        "Size": 2200000000,
                        "Content": "Apple_APFS",
                        "VolumeName": "Apple_APFS",
                    }
                ],
            },
        ]
    }
    entries, denied = parse_diskutil_plist(data, probe=True)
    assert denied == []
    by_dev = {e.device: e for e in entries}
    assert by_dev["/dev/disk40s1"].bitlocker
    assert by_dev["/dev/disk40s1"].fstype == "BitLocker"
    assert by_dev["/dev/disk40s1"].label == "BitLocker"
    assert not by_dev["/dev/disk40"].bitlocker
    assert not by_dev["/dev/disk37s1"].bitlocker
    assert by_dev["/dev/disk37s1"].fstype == "Apple_APFS"


def test_parse_records_permission_denied(monkeypatch) -> None:
    def fake_probe(device: str) -> ProbeResult:
        return ProbeResult(ProbeStatus.PERMISSION_DENIED, path_tried=device)

    monkeypatch.setattr(
        "dislocker_gui.platform.darwin.probe_bitlocker_device_result",
        fake_probe,
    )
    data = {
        "AllDisksAndPartitions": [
            {
                "DeviceIdentifier": "disk40",
                "Size": 1800000000000,
                "Partitions": [
                    {
                        "DeviceIdentifier": "disk40s1",
                        "Size": 1800000000000,
                        "Content": "Microsoft Basic Data",
                    }
                ],
            }
        ]
    }
    entries, denied = parse_diskutil_plist(data, probe=True)
    assert "/dev/disk40s1" in denied
    assert all(not e.bitlocker for e in entries)


def test_parse_probes_whole_disk_without_partitions(monkeypatch) -> None:
    def fake_probe(device: str) -> ProbeResult:
        if device.endswith("disk40"):
            return ProbeResult(ProbeStatus.BITLOCKER, path_tried=device)
        return ProbeResult(ProbeStatus.NOT_BITLOCKER, path_tried=device)

    monkeypatch.setattr(
        "dislocker_gui.platform.darwin.probe_bitlocker_device_result",
        fake_probe,
    )
    data = {
        "AllDisksAndPartitions": [
            {
                "DeviceIdentifier": "disk40",
                "Size": 1800000000000,
                "Partitions": [],
            }
        ]
    }
    entries, denied = parse_diskutil_plist(data, probe=True)
    assert denied == []
    assert entries[0].bitlocker
    assert entries[0].fstype == "BitLocker"
