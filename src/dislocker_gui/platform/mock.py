"""In-process mock backend for GUI demos and tests without BitLocker hardware."""

from __future__ import annotations

import time
from pathlib import Path

from dislocker_gui.models import DepsStatus, DiskEntry, MountRequest, MountSession
from dislocker_gui.platform.base import LogFn
from dislocker_gui.util import paths


class MockDiskProvider:
    """Return a couple of fake BitLocker volumes."""

    def list_disks(self) -> list[DiskEntry]:
        return [
            DiskEntry(
                device="/dev/sdb1",
                size="16.0 GB",
                label="USB_BITLOCKER",
                fstype="BitLocker",
                removable=True,
                bitlocker=True,
                size_bytes=16_000_000_000,
            ),
            DiskEntry(
                device="/dev/sdc1",
                size="500.1 GB",
                label="WINDOWS",
                fstype="BitLocker",
                removable=False,
                bitlocker=True,
                size_bytes=500_100_000_000,
            ),
            DiskEntry(
                device="/dev/sda1",
                size="512 MB",
                label="EFI",
                fstype="vfat",
                removable=False,
                bitlocker=False,
                size_bytes=512_000_000,
            ),
        ]


class MockMountBackend:
    """Simulate unlock/mount/unmount with local directories."""

    def __init__(self) -> None:
        self._active: MountSession | None = None

    def mount(
        self,
        req: MountRequest,
        deps: DepsStatus,
        log: LogFn,
        *,
        uid: int | None = None,
        gid: int | None = None,
    ) -> MountSession:
        del deps, uid, gid
        if not req.secret and req.method.value != "bek_file":
            raise RuntimeError("Unlock failed — check the password or recovery key.")
        if req.secret == "wrong":
            raise RuntimeError("Unlock failed — check the password or recovery key.")

        log(f"[mock] Unlocking {req.volume}…")
        time.sleep(0.15)
        stamp = str(int(time.time()))
        base = paths.ensure_dir(paths.staging_dir() / f"mock-{stamp}")
        fuse_mp = paths.ensure_dir(base / "fuse")
        clear_mp = paths.ensure_dir(base / "clear")
        (fuse_mp / "dislocker-file").write_text("mock", encoding="utf-8")
        (clear_mp / "README.txt").write_text(
            "Mock BitLocker volume mounted by dislocker-gui.\n",
            encoding="utf-8",
        )
        log(f"[mock] Mounted at {clear_mp}")
        session = MountSession(
            device=req.volume,
            fuse_mount=str(fuse_mp),
            clear_mount=str(clear_mp),
            readonly=req.readonly,
            platform="mock",
            filesystem="ntfs",
            volume_label=req.volume_label,
        )
        self._active = session
        return session

    def unmount(
        self,
        session: MountSession,
        deps: DepsStatus,
        log: LogFn,
        *,
        force: bool = False,
    ) -> None:
        del deps
        if force:
            log(f"[mock] Force-unmounting {session.clear_mount}…")
        else:
            log(f"[mock] Unmounting {session.clear_mount}…")
        time.sleep(0.1)
        for path in (session.clear_mount, session.fuse_mount):
            p = Path(path)
            if p.exists():
                import shutil

                parent = p.parent
                shutil.rmtree(parent, ignore_errors=True)
        self._active = None
        log("[mock] Safely ejected.")

    def session_active(self, session: MountSession) -> bool:
        return Path(session.clear_mount).is_dir()
