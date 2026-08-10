"""BitLocker on-disk signature detection tests."""

from __future__ import annotations

from pathlib import Path

from dislocker_gui.util.bitlocker import (
    header_is_bitlocker,
    looks_like_non_bitlocker,
    probe_bitlocker_device,
)


def _sector(*, signature: bytes, guid: bytes | None = None) -> bytes:
    data = bytearray(512)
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


def test_short_header_rejected() -> None:
    assert not header_is_bitlocker(b"-FVE-FS-")


def test_looks_like_non_bitlocker() -> None:
    assert looks_like_non_bitlocker("Apple_APFS")
    assert looks_like_non_bitlocker("ext4")
    assert not looks_like_non_bitlocker("")
    assert not looks_like_non_bitlocker("Microsoft Basic Data")
    assert not looks_like_non_bitlocker("BitLocker")


def test_probe_device_file(tmp_path: Path) -> None:
    path = tmp_path / "vol.img"
    path.write_bytes(_sector(signature=b"-FVE-FS-"))
    assert probe_bitlocker_device(str(path))
    path.write_bytes(_sector(signature=b"NTFS    "))
    assert not probe_bitlocker_device(str(path))


def test_probe_missing_device() -> None:
    assert not probe_bitlocker_device("/dev/does-not-exist-dislocker-gui")
