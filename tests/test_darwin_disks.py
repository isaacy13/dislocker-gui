"""Darwin diskutil plist parsing tests."""

from __future__ import annotations

import plistlib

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
    entries = parse_diskutil_plist(parsed)
    assert any(e.device == "/dev/disk2s1" for e in entries)
    assert any(e.device == "/dev/disk2" for e in entries)
