"""BitLocker on-disk signature detection tests."""

from __future__ import annotations

from pathlib import Path

from dislocker_gui.util.bitlocker import (
    ProbeStatus,
    header_is_bitlocker,
    looks_like_bitlocker_candidate,
    looks_like_non_bitlocker,
    probe_bitlocker_device,
    probe_bitlocker_device_result,
)


def _sector(*, signature: bytes, guid: bytes | None = None) -> bytes:
    data = bytearray(4096)
    data[0:3] = b"\xeb\x58\x90"
    data[3:11] = signature
    if guid is not None:
        data[160:176] = guid
    return bytes(data)


def test_fve_signature_detected() -> None:
    assert header_is_bitlocker(_sector(signature=b"-FVE-FS-"))


def test_plain_fat_not_bitlocker() -> None:
    assert not header_is_bitlocker(_sector(signature=b"MSWIN4.1"))


def test_bitlocker_to_go_with_guid() -> None:
    guid = bytes(
        [
            0x3B,
            0xD6,
            0x67,
            0x49,
            0x29,
            0x2E,
            0xD8,
            0x4A,
            0x83,
            0x99,
            0xF6,
            0xA3,
            0x39,
            0xE3,
            0xD0,
            0x01,
        ]
    )
    assert header_is_bitlocker(_sector(signature=b"MSWIN4.1", guid=guid))


def test_guid_alone_detected() -> None:
    guid = bytes(
        [
            0x3B,
            0xD6,
            0x67,
            0x49,
            0x29,
            0x2E,
            0xD8,
            0x4A,
            0x83,
            0x99,
            0xF6,
            0xA3,
            0x39,
            0xE3,
            0xD0,
            0x01,
        ]
    )
    data = bytearray(512)
    data[200:216] = guid
    assert header_is_bitlocker(bytes(data))


def test_short_header_rejected() -> None:
    assert not header_is_bitlocker(b"-FVE-FS-")


def test_looks_like_non_bitlocker() -> None:
    assert looks_like_non_bitlocker("Apple_APFS")
    assert looks_like_non_bitlocker("ext4")
    assert not looks_like_non_bitlocker("")
    assert not looks_like_non_bitlocker("Microsoft Basic Data")
    assert not looks_like_non_bitlocker("BitLocker")


def test_looks_like_bitlocker_candidate() -> None:
    assert looks_like_bitlocker_candidate("Microsoft Basic Data")
    assert looks_like_bitlocker_candidate("")
    assert not looks_like_bitlocker_candidate("Apple_APFS")


def test_probe_device_file(tmp_path: Path) -> None:
    path = tmp_path / "vol.img"
    path.write_bytes(_sector(signature=b"-FVE-FS-"))
    assert probe_bitlocker_device(str(path))
    path.write_bytes(_sector(signature=b"NTFS    "))
    assert not probe_bitlocker_device(str(path))


def test_probe_missing_device() -> None:
    result = probe_bitlocker_device_result("/dev/does-not-exist-dislocker-gui")
    assert result.status is ProbeStatus.UNAVAILABLE
    assert not result.is_bitlocker


def test_probe_prefers_rdisk(tmp_path: Path, monkeypatch) -> None:
    # Simulate macOS paths: only rdisk variant is readable with FVE data.
    rdisk = tmp_path / "rdisk40s1"
    disk = tmp_path / "disk40s1"
    rdisk.write_bytes(_sector(signature=b"-FVE-FS-"))
    disk.write_bytes(_sector(signature=b"NTFS    "))

    real_open = open

    def fake_open(path, *args, **kwargs):
        text = str(path)
        if text.endswith("/dev/rdisk40s1"):
            return real_open(rdisk, *args, **kwargs)
        if text.endswith("/dev/disk40s1"):
            return real_open(disk, *args, **kwargs)
        return real_open(path, *args, **kwargs)

    monkeypatch.setattr("builtins.open", fake_open)
    result = probe_bitlocker_device_result("/dev/disk40s1")
    assert result.is_bitlocker
    assert result.path_tried.endswith("rdisk40s1")
