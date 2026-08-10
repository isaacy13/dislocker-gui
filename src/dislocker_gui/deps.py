"""Locate dislocker and related system tools."""

from __future__ import annotations

import sys

from dislocker_gui.models import DepsStatus
from dislocker_gui.util.proc import which


def discover_deps(platform: str | None = None) -> DepsStatus:
    """Discover required and optional tools for the current platform."""
    plat = platform or sys.platform
    if plat == "darwin":
        return _discover_darwin()
    if plat.startswith("linux"):
        return _discover_linux()
    status = DepsStatus(platform=plat)
    status.missing_core.append("unsupported-platform")
    status.hints.append("dislocker-gui supports Linux and macOS only.")
    return status


def _discover_linux() -> DepsStatus:
    status = DepsStatus(platform="linux")
    _require(status, "dislocker", ["dislocker", "dislocker-fuse"])
    _require(status, "mount", ["mount"])
    _require(status, "umount", ["umount"])
    _require(status, "lsblk", ["lsblk"])
    _optional(status, "blkid", ["blkid"])
    _optional(status, "findmnt", ["findmnt"])
    _optional(status, "ntfs-3g", ["ntfs-3g", "mount.ntfs-3g"])
    _optional(status, "pkexec", ["pkexec"])
    if status.missing_core:
        status.hints.append(
            "On Debian/Ubuntu: sudo apt install dislocker fuse ntfs-3g. "
            "On Fedora: sudo dnf install dislocker fuse ntfs-3g."
        )
    if "pkexec" in status.missing_optional:
        status.hints.append(
            "Install policykit-1 / pkexec for graphical elevation, or launch with sudo."
        )
    return status


def _discover_darwin() -> DepsStatus:
    status = DepsStatus(platform="darwin")
    _require(status, "dislocker", ["dislocker", "dislocker-fuse"])
    _require(status, "hdiutil", ["hdiutil"])
    _require(status, "diskutil", ["diskutil"])
    _require(status, "umount", ["umount"])
    _optional(status, "ntfs-3g", ["ntfs-3g", "mount_ntfs"])
    _optional(status, "mount_exfat", ["mount_exfat"])
    _optional(status, "mount_msdos", ["mount_msdos"])
    if status.missing_core:
        status.hints.append(
            "Install macFUSE, then dislocker (e.g. brew tap gromgit/homebrew-fuse && "
            "brew install gromgit/fuse/dislocker-mac)."
        )
    if "ntfs-3g" in status.missing_optional:
        status.hints.append(
            "Install ntfs-3g for NTFS mounts on modern macOS "
            "(brew install gromgit/fuse/ntfs-3g-mac)."
        )
    status.hints.append(
        "On macOS, launch with sudo ./run.sh so the GUI can open /dev/disk* devices."
    )
    return status


def _require(status: DepsStatus, key: str, names: list[str]) -> None:
    path = _first_which(names)
    if path:
        status.paths[key] = path
    else:
        status.missing_core.append(key)


def _optional(status: DepsStatus, key: str, names: list[str]) -> None:
    path = _first_which(names)
    if path:
        status.paths[key] = path
    else:
        status.missing_optional.append(key)


def _first_which(names: list[str]) -> str | None:
    for name in names:
        found = which(name)
        if found:
            return found
    return None
