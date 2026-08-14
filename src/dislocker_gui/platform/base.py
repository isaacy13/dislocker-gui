"""Platform protocol definitions."""

from __future__ import annotations

from collections.abc import Callable
from typing import Protocol

from dislocker_gui.models import DepsStatus, DiskEntry, MountRequest, MountSession

LogFn = Callable[[str], None]


class DiskProvider(Protocol):
    """Enumerate candidate block devices."""

    def list_disks(self) -> list[DiskEntry]:
        """Return selectable disks/partitions."""
        ...


class MountBackend(Protocol):
    """Unlock and mount / unmount BitLocker volumes."""

    def mount(
        self,
        req: MountRequest,
        deps: DepsStatus,
        log: LogFn,
        *,
        uid: int | None = None,
        gid: int | None = None,
    ) -> MountSession:
        """Unlock and mount; return session state."""
        ...

    def unmount(
        self,
        session: MountSession,
        deps: DepsStatus,
        log: LogFn,
        *,
        force: bool = False,
    ) -> None:
        """Tear down clear mount, raw disk (if any), and FUSE mount.

        When ``force`` is True, skip soft attempts and use force flags
        immediately (emergency teardown after a device yank).
        """
        ...

    def session_active(self, session: MountSession) -> bool:
        """Return True if the clear mount still appears active."""
        ...
