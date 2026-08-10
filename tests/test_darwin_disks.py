"""Darwin diskutil plist parsing tests."""

from __future__ import annotations

import plistlib
from pathlib import Path

from dislocker_gui.platform.darwin import parse_diskutil_plist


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
    entries = parse_diskutil_plist(parsed, probe=False)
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
    entries = parse_diskutil_plist(data, probe=False)
    bl = [e for e in entries if e.device == "/dev/disk3s1"]
    assert len(bl) == 1
    assert bl[0].bitlocker
    assert bl[0].fstype == "BitLocker"


def test_parse_probes_whole_disk_without_partitions(tmp_path: Path, monkeypatch) -> None:
    img = tmp_path / "disk40.img"
    sector = bytearray(512)
    sector[3:11] = b"-FVE-FS-"
    img.write_bytes(bytes(sector))

    def fake_probe(device: str) -> bool:
        return device.endswith("disk40")

    monkeypatch.setattr(
        "dislocker_gui.platform.darwin.probe_bitlocker_device",
        fake_probe,
    )
    data = {
        "AllDisksAndPartitions": [
            {
                "DeviceIdentifier": "disk40",
                "Size": 1800000000000,
                "Partitions": [],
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
    entries = parse_diskutil_plist(data, probe=True)
    by_dev = {e.device: e for e in entries}
    assert by_dev["/dev/disk40"].bitlocker
    assert by_dev["/dev/disk40"].fstype == "BitLocker"
    assert by_dev["/dev/disk40"].label == "BitLocker"
    assert not by_dev["/dev/disk37s1"].bitlocker
    assert by_dev["/dev/disk37s1"].fstype == "Apple_APFS"
