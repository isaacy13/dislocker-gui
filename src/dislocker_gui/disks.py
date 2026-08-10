"""Disk enumeration facade."""

from __future__ import annotations

from dataclasses import dataclass, field

from dislocker_gui.models import DiskEntry
from dislocker_gui.platform.detect import get_disk_provider
from dislocker_gui.platform.mock import MockDiskProvider


@dataclass
class DiskListing:
    """Disk enumeration result with probe diagnostics."""

    entries: list[DiskEntry]
    probe_denied: list[str] = field(default_factory=list)


def list_disk_entries(*, mock: bool = False, platform: str | None = None) -> list[DiskEntry]:
    """List candidate volumes for the UI."""
    return list_disks(mock=mock, platform=platform).entries


def list_disks(*, mock: bool = False, platform: str | None = None) -> DiskListing:
    """List volumes and report devices that could not be probed for BitLocker."""
    if mock:
        return DiskListing(entries=MockDiskProvider().list_disks())
    provider = get_disk_provider(platform)
    entries = provider.list_disks()
    denied = list(getattr(provider, "last_probe_denied", []) or [])
    return DiskListing(entries=entries, probe_denied=denied)
