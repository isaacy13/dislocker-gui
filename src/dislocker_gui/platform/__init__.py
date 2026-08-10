"""Platform subpackage."""

from dislocker_gui.platform.detect import get_disk_provider, get_mount_backend

__all__ = ["get_disk_provider", "get_mount_backend"]
