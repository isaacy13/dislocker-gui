"""Select platform implementations."""

from __future__ import annotations

import sys

from dislocker_gui.platform.base import DiskProvider, MountBackend


def get_disk_provider(platform: str | None = None) -> DiskProvider:
    """Return the disk enumerator for this OS."""
    plat = platform or sys.platform
    if plat == "darwin":
        from dislocker_gui.platform.darwin import DarwinDiskProvider

        return DarwinDiskProvider()
    if plat.startswith("linux"):
        from dislocker_gui.platform.linux import LinuxDiskProvider

        return LinuxDiskProvider()
    raise RuntimeError(f"Unsupported platform: {plat}")


def get_mount_backend(platform: str | None = None, *, mock: bool = False) -> MountBackend:
    """Return the mount backend for this OS (or a mock)."""
    if mock:
        from dislocker_gui.platform.mock import MockMountBackend

        return MockMountBackend()
    plat = platform or sys.platform
    if plat == "darwin":
        from dislocker_gui.platform.darwin import DarwinMountBackend

        return DarwinMountBackend()
    if plat.startswith("linux"):
        from dislocker_gui.platform.linux import LinuxMountBackend

        return LinuxMountBackend()
    raise RuntimeError(f"Unsupported platform: {plat}")
