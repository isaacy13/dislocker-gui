"""Detect BitLocker volumes by reading on-disk signatures."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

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

# diskutil Content values that often wrap BitLocker on macOS.
_BITLOCKER_CANDIDATE_CONTENTS = frozenset(
    {
        "microsoft_basic_data",
        "windows_basic_data",
        "basic_data",
        "microsoft_data",
    }
)


class ProbeStatus(str, Enum):
    """Outcome of a BitLocker signature probe."""

    BITLOCKER = "bitlocker"
    NOT_BITLOCKER = "not_bitlocker"
    PERMISSION_DENIED = "permission_denied"
    UNAVAILABLE = "unavailable"


@dataclass(frozen=True)
class ProbeResult:
    """Detailed probe result for logging / UI hints."""

    status: ProbeStatus
    path_tried: str = ""

    @property
    def is_bitlocker(self) -> bool:
        return self.status is ProbeStatus.BITLOCKER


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


def looks_like_bitlocker_candidate(fstype_or_content: str) -> bool:
    """True for Content/FS labels that commonly hide BitLocker on macOS."""
    text = (fstype_or_content or "").strip().lower().replace(" ", "_")
    if not text:
        return True
    if "bitlocker" in text or "fve" in text:
        return True
    return text in _BITLOCKER_CANDIDATE_CONTENTS


def header_is_bitlocker(header: bytes) -> bool:
    """True when volume header bytes match BitLocker signatures."""
    if len(header) < 11:
        return False
    # Classic BitLocker OEM ID at offset 3.
    if len(header) >= 11 and header[3:11] == _FVE_SIGNATURE:
        return True
    # Signature can sit slightly off the first sector on some images / alignments.
    if _FVE_SIGNATURE in header[:4096]:
        return True
    if len(header) >= 11 and header[3:11] == _TO_GO_SIGNATURE:
        # BitLocker To Go shares the FAT OEM name; require a metadata GUID.
        return _INFO_OFFSET_GUID in header or _EOW_INFO_OFFSET_GUID in header
    # Metadata GUID alone is strong evidence when present in the boot area.
    return _INFO_OFFSET_GUID in header[:4096] or _EOW_INFO_OFFSET_GUID in header[:4096]


def _candidate_device_paths(device: str) -> list[str]:
    """Prefer raw rdisk nodes on macOS — they are more reliably readable."""
    paths: list[str] = []
    if device.startswith("/dev/disk"):
        paths.append("/dev/r" + device[len("/dev/") :])
    paths.append(device)
    # Preserve order, drop duplicates.
    seen: set[str] = set()
    ordered: list[str] = []
    for path in paths:
        if path not in seen:
            seen.add(path)
            ordered.append(path)
    return ordered


def probe_bitlocker_device_result(device: str) -> ProbeResult:
    """
    Read the start of ``device`` and classify BitLocker signatures.

    Tries ``/dev/rdisk*`` before ``/dev/disk*`` on macOS. Returns a structured
    result so callers can warn when elevation is required.
    """
    saw_permission = False
    saw_other_error = False
    last_path = device
    for path in _candidate_device_paths(device):
        last_path = path
        try:
            with open(path, "rb", buffering=0) as fh:
                # 4 KiB covers 512- and 4096-byte sector devices.
                header = fh.read(4096)
        except PermissionError:
            saw_permission = True
            continue
        except OSError:
            saw_other_error = True
            continue
        if len(header) < 512:
            saw_other_error = True
            continue
        if header_is_bitlocker(header):
            return ProbeResult(ProbeStatus.BITLOCKER, path_tried=path)
        return ProbeResult(ProbeStatus.NOT_BITLOCKER, path_tried=path)
    if saw_permission:
        return ProbeResult(ProbeStatus.PERMISSION_DENIED, path_tried=last_path)
    if saw_other_error:
        return ProbeResult(ProbeStatus.UNAVAILABLE, path_tried=last_path)
    return ProbeResult(ProbeStatus.UNAVAILABLE, path_tried=last_path)


def probe_bitlocker_device(device: str) -> bool:
    """Convenience boolean wrapper around :func:`probe_bitlocker_device_result`."""
    return probe_bitlocker_device_result(device).is_bitlocker
