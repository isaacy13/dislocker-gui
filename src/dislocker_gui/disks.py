"""Disk enumeration facade."""

from __future__ import annotations

from dislocker_gui.models import DiskEntry
from dislocker_gui.platform.detect import get_disk_provider
from dislocker_gui.platform.mock import MockDiskProvider


def list_disk_entries(*, mock: bool = False, platform: str | None = None) -> list[DiskEntry]:
    """List candidate volumes for the UI."""
    if mock:
        return MockDiskProvider().list_disks()
    provider = get_disk_provider(platform)
    return provider.list_disks()
