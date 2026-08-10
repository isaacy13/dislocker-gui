"""Detect BitLocker volumes by reading on-disk signatures."""

from __future__ import annotations

# Matches dislocker (include/dislocker/common.h).
_FVE_SIGNATURE = b"-FVE-FS-"
_TO_GO_SIGNATURE = b"MSWIN4.1"

# BitLocker metadata GUIDs embedded in the volume header (dislocker guid.c).
_INFO_OFFSET_GUID = bytes(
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
_EOW_INFO_OFFSET_GUID = bytes(
    [
        0x3B,
        0x4D,
        0xA8,
        0x92,
        0x80,
        0xDD,
        0x0E,
        0x4D,
        0x9E,
        0x4E,
        0xB1,
        0xE3,
        0x28,
        0x4E,
        0xAE,
        0xD8,
    ]
)

# Filesystem / content hints that are never BitLocker — skip probing.
_NON_BITLOCKER_HINTS = frozenset(
    {
        "apfs",
        "apple_apfs",
        "apple_hfs",
        "apple_boot",
        "apple_partition_scheme",
        "efi",
        "esp",
        "ext2",
        "ext3",
        "ext4",
        "xfs",
        "btrfs",
        "zfs",
        "ufs",
        "hfs",
        "hfs+",
        "hfsplus",
        "iso9660",
        "udf",
        "swap",
        "crypto_luks",
        "luks",
        "linux_raid_member",
        "lvm2_member",
        "vfat",
        "fat",
        "fat16",
        "fat32",
        "msdos",
        "exfat",
        "ntfs",
    }
)


def looks_like_non_bitlocker(fstype_or_content: str) -> bool:
    """Return True when a reported type clearly rules out BitLocker."""
    text = (fstype_or_content or "").strip().lower().replace(" ", "_")
    if not text:
        return False
    if "bitlocker" in text or "fve" in text:
        return False
    if text in _NON_BITLOCKER_HINTS:
        return True
    return text.startswith("apple_")


def header_is_bitlocker(header: bytes) -> bool:
    """True when a 512-byte volume header matches BitLocker signatures."""
    if len(header) < 512:
        return False
    signature = header[3:11]
    if signature == _FVE_SIGNATURE:
        return True
    if signature == _TO_GO_SIGNATURE:
        # BitLocker To Go shares the FAT OEM name; require a metadata GUID.
        return _INFO_OFFSET_GUID in header or _EOW_INFO_OFFSET_GUID in header
    return False


def probe_bitlocker_device(device: str) -> bool:
    """
    Read the first sector of ``device`` and check for BitLocker signatures.

    Returns False on permission errors, busy devices, or I/O failures so callers
    can keep listing disks when not running elevated.
    """
    try:
        with open(device, "rb", buffering=0) as fh:
            header = fh.read(512)
    except OSError:
        return False
    return header_is_bitlocker(header)
