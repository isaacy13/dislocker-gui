"""macOS disk enumeration and mount backend."""

from __future__ import annotations

import os
import plistlib
import re
import shutil
import subprocess
import time
from pathlib import Path

from dislocker_gui.models import DepsStatus, DiskEntry, MountRequest, MountSession, RunnerError
from dislocker_gui.platform.base import LogFn
from dislocker_gui.platform.dislocker_cmd import (
    assert_safe_device,
    assert_safe_volume_label,
    build_dislocker_argv,
    merge_env,
    wait_for_dislocker_file,
)
from dislocker_gui.util import paths
from dislocker_gui.util.bitlocker import (
    ProbeStatus,
    looks_like_non_bitlocker,
    probe_bitlocker_device_result,
)
from dislocker_gui.util.proc import run


def _friendly_dislocker_error(stderr: str, code: int) -> str:
    text = (stderr or "").strip()
    lower = text.lower()
    if "password" in lower or "auth" in lower or code in {1, 2}:
        return "Unlock failed — check the password or recovery key."
    return text or f"dislocker failed (exit {code})"


def parse_diskutil_plist(data: dict, *, probe: bool = True) -> tuple[list[DiskEntry], list[str]]:
    """
    Parse diskutil list -plist structure into DiskEntry rows.

    Returns ``(entries, permission_denied_devices)`` where the second list holds
    devices that looked like BitLocker candidates but could not be read.
    """
    entries: list[DiskEntry] = []
    denied: list[str] = []
    for disk in data.get("AllDisksAndPartitions", []) or []:
        disk_id = disk.get("DeviceIdentifier")
        partitions = disk.get("Partitions") or []
        if disk_id:
            device = f"/dev/{disk_id}"
            # Whole-disk rows matter on macOS: BitLocker volumes often appear
            # with no readable partition table (label "disk", empty Content).
            bitlocker = False
            fstype = ""
            label = "disk"
            size_bytes = _size_bytes(disk.get("Size"))
            if probe and not partitions:
                result = probe_bitlocker_device_result(device)
                if result.is_bitlocker:
                    bitlocker = True
                elif result.status is ProbeStatus.PERMISSION_DENIED:
                    denied.append(device)
            if bitlocker:
                fstype = "BitLocker"
                label = "BitLocker"
            entries.append(
                DiskEntry(
                    device=device,
                    size=_fmt_size(disk.get("Size")),
                    label=label,
                    fstype=fstype,
                    removable=False,
                    bitlocker=bitlocker,
                    size_bytes=size_bytes,
                )
            )
        for part in partitions:
            part_id = part.get("DeviceIdentifier")
            if not part_id:
                continue
            content = str(part.get("Content") or "")
            name = part.get("VolumeName") or content or "partition"
            content_l = content.lower()
            device = f"/dev/{part_id}"
            bitlocker = "bitlocker" in content_l or "fve" in content_l
            if not bitlocker and probe and not looks_like_non_bitlocker(content):
                result = probe_bitlocker_device_result(device)
                if result.is_bitlocker:
                    bitlocker = True
                elif result.status is ProbeStatus.PERMISSION_DENIED:
                    denied.append(device)
            fstype = content
            label = str(name)
            if bitlocker:
                fstype = "BitLocker"
                if not part.get("VolumeName"):
                    label = "BitLocker"
            entries.append(
                DiskEntry(
                    device=device,
                    size=_fmt_size(part.get("Size")),
                    label=label,
                    fstype=fstype,
                    removable=False,
                    bitlocker=bitlocker,
                    mountpoint="",
                    size_bytes=_size_bytes(part.get("Size")),
                )
            )
    entries.sort(key=lambda e: (not e.bitlocker, e.device))
    return entries, denied


class DarwinDiskProvider:
    """Enumerate disks via diskutil list -plist."""

    def __init__(self) -> None:
        self.last_probe_denied: list[str] = []

    def list_disks(self) -> list[DiskEntry]:
        proc = subprocess.run(
            ["diskutil", "list", "-plist"],
            check=False,
            capture_output=True,
            timeout=30,
        )
        if proc.returncode != 0:
            err = proc.stderr.decode("utf-8", errors="replace").strip()
            raise RuntimeError(err or "diskutil list failed")
        data = plistlib.loads(proc.stdout)
        entries, denied = parse_diskutil_plist(data)
        self.last_probe_denied = denied
        return entries


class DarwinMountBackend:
    """dislocker → hdiutil attach → filesystem mount on macOS."""

    def mount(
        self,
        req: MountRequest,
        deps: DepsStatus,
        log: LogFn,
        *,
        uid: int | None = None,
        gid: int | None = None,
    ) -> MountSession:
        assert_safe_device(req.volume, platform="darwin")
        label = assert_safe_volume_label(req.volume_label)
        dislocker_bin = deps.paths.get("dislocker")
        hdiutil = deps.paths.get("hdiutil") or "hdiutil"
        if not dislocker_bin:
            raise RunnerError("Missing dislocker binary")

        uid = os.getuid() if uid is None else uid
        gid = os.getgid() if gid is None else gid

        stamp = str(int(time.time()))
        base = paths.ensure_dir(paths.staging_dir() / f"darwin-{stamp}")
        fuse_mp = paths.ensure_dir(base / "fuse")
        clear_mp = Path("/Volumes") / label
        if clear_mp.exists():
            clear_mp = Path("/Volumes") / f"{label}-{stamp[-4:]}"

        session = MountSession(
            device=req.volume,
            fuse_mount=str(fuse_mp),
            clear_mount=str(clear_mp),
            readonly=req.readonly,
            platform="darwin",
            volume_label=label,
        )

        try:
            log(f"Unlocking {req.volume} with dislocker…")
            argv, stdin, env_updates = build_dislocker_argv(dislocker_bin, req, str(fuse_mp))
            result = run(argv, stdin_data=stdin, timeout=180, env=merge_env(env_updates))
            if not result.ok:
                raise RunnerError(_friendly_dislocker_error(result.stderr, result.returncode))

            try:
                dislocker_file = wait_for_dislocker_file(fuse_mp)
            except FileNotFoundError as exc:
                detail = (result.stderr or result.stdout or "").strip()
                message = str(exc)
                if detail:
                    message = f"{message}\n{detail}"
                raise RunnerError(message) from exc

            log("Attaching decrypted image with hdiutil…")
            attach = run(
                [
                    hdiutil,
                    "attach",
                    "-imagekey",
                    "diskimage-class=CRawDiskImage",
                    "-nomount",
                    str(dislocker_file),
                ],
                timeout=60,
            )
            if not attach.ok:
                raise RunnerError(attach.stderr.strip() or "hdiutil attach failed")
            raw_disk = _parse_hdiutil_disk(attach.stdout)
            if not raw_disk:
                raise RunnerError("Could not parse hdiutil attach output")
            session.raw_disk = raw_disk
            log(f"Attached raw disk {raw_disk}")

            fstype = _probe_darwin_fs(raw_disk)
            session.filesystem = fstype
            clear_mp.mkdir(parents=True, exist_ok=True)

            log(f"Mounting {fstype or 'filesystem'} at {clear_mp}…")
            _mount_fs(deps, raw_disk, clear_mp, fstype, req.readonly, uid, gid, log)
            log(f"Mounted at {clear_mp}")
            return session
        except Exception:
            self._rollback(session, deps, log)
            raise

    def unmount(
        self,
        session: MountSession,
        deps: DepsStatus,
        log: LogFn,
        *,
        force: bool = False,
    ) -> None:
        umount = deps.paths.get("umount") or "umount"
        hdiutil = deps.paths.get("hdiutil") or "hdiutil"
        diskutil = deps.paths.get("diskutil") or "diskutil"
        errors: list[str] = []

        # Flush pending writes before soft eject (skip on emergency force path).
        if not force and not session.readonly:
            log("Syncing pending writes…")
            run(["sync"], timeout=30)

        if session.clear_mount and not _darwin_unmount_path(
            session.clear_mount,
            diskutil=diskutil,
            umount=umount,
            log=log,
            force=force,
            label="volume",
        ):
            errors.append(f"volume unmount failed: {session.clear_mount}")

        if session.raw_disk and not _darwin_detach_disk(
            session.raw_disk,
            hdiutil=hdiutil,
            diskutil=diskutil,
            log=log,
            force=force,
        ):
            errors.append(f"hdiutil detach failed: {session.raw_disk}")

        if session.fuse_mount and not _darwin_unmount_path(
            session.fuse_mount,
            diskutil=diskutil,
            umount=umount,
            log=log,
            force=force,
            label="FUSE",
            prefer_umount=True,
        ):
            errors.append(f"FUSE unmount failed: {session.fuse_mount}")

        if session.fuse_mount:
            parent = Path(session.fuse_mount).parent
            if parent.name.startswith("darwin-"):
                shutil.rmtree(parent, ignore_errors=True)
        if errors:
            raise RunnerError("Eject incomplete: " + "; ".join(errors))
        log("Safely ejected.")

    def session_active(self, session: MountSession) -> bool:
        if not session.clear_mount:
            return False
        # If the USB/device was yanked, clear mount may linger as a stale path;
        # treat missing underlying device as inactive so reconcile can clean up.
        if session.device and not os.path.exists(session.device):
            return False
        return Path(session.clear_mount).is_dir() and os.path.ismount(session.clear_mount)

    def _rollback(self, session: MountSession, deps: DepsStatus, log: LogFn) -> None:
        log("Rolling back partial mount…")
        try:
            self.unmount(session, deps, log, force=True)
        except Exception as exc:
            log(f"Rollback warning: {exc}")


def _darwin_unmount_path(
    mountpoint: str,
    *,
    diskutil: str,
    umount: str,
    log: LogFn,
    force: bool,
    label: str,
    prefer_umount: bool = False,
) -> bool:
    """Unmount a path, escalating to force when busy. Returns True on success."""
    soft_timeout = 15.0
    force_timeout = 12.0

    def soft() -> bool:
        log(f"Unmounting {label} {mountpoint}…")
        attempts: list[list[str]]
        if prefer_umount:
            attempts = [
                [umount, mountpoint],
                [diskutil, "unmount", mountpoint],
            ]
        else:
            attempts = [
                [diskutil, "unmount", mountpoint],
                [umount, mountpoint],
            ]
        for argv in attempts:
            res = run(argv, timeout=soft_timeout)
            if res.ok or _umount_already_gone(res.stderr):
                return True
        return False

    def hard() -> bool:
        log(f"Forcing {label} unmount {mountpoint}…")
        _best_effort_release_holders(mountpoint, log)
        attempts = [
            [diskutil, "unmount", "force", mountpoint],
            [umount, "-f", mountpoint],
            [diskutil, "unmount", "force", mountpoint],
        ]
        for argv in attempts:
            res = run(argv, timeout=force_timeout)
            if res.ok or _umount_already_gone(res.stderr):
                return True
        return False

    if force:
        return hard()
    if soft():
        return True
    return hard()


def _darwin_detach_disk(
    raw_disk: str,
    *,
    hdiutil: str,
    diskutil: str,
    log: LogFn,
    force: bool,
) -> bool:
    """Detach an hdiutil disk image, escalating to -force. Returns True on success."""

    def gone(stderr: str) -> bool:
        text = (stderr or "").lower()
        return "not attached" in text or "no such" in text or _umount_already_gone(stderr)

    if not force:
        log(f"Detaching {raw_disk}…")
        res = run([hdiutil, "detach", raw_disk], timeout=15)
        if res.ok or gone(res.stderr):
            return True

    log(f"Forcing detach of {raw_disk}…")
    res = run([hdiutil, "detach", "-force", raw_disk], timeout=12)
    if res.ok or gone(res.stderr):
        return True
    # Nuclear: unmount every volume on the attached disk image.
    res2 = run([diskutil, "unmountDisk", "force", raw_disk], timeout=12)
    if res2.ok or gone(res2.stderr):
        res3 = run([hdiutil, "detach", "-force", raw_disk], timeout=12)
        if res3.ok or gone(res3.stderr):
            return True
    return False


def _best_effort_release_holders(mountpoint: str, log: LogFn) -> None:
    """SIGTERM processes that still have files open on the mount (Finder, etc.)."""
    res = run(["lsof", "-t", mountpoint], timeout=5)
    if not res.ok or not res.stdout.strip():
        return
    pids: list[int] = []
    for token in res.stdout.split():
        try:
            pid = int(token)
        except ValueError:
            continue
        if pid > 1 and pid != os.getpid():
            pids.append(pid)
    if not pids:
        return
    log(f"Closing processes holding {mountpoint}: {', '.join(str(p) for p in pids)}")
    for pid in pids:
        try:
            os.kill(pid, 15)  # SIGTERM
        except OSError:
            continue
    time.sleep(0.4)


def _umount_already_gone(stderr: str) -> bool:
    text = (stderr or "").lower()
    return (
        "not mounted" in text
        or "no mount point" in text
        or "not currently mounted" in text
        or "could not find" in text
        or "no such file" in text
        or "does not exist" in text
    )


def _parse_hdiutil_disk(stdout: str) -> str:
    for line in stdout.splitlines():
        match = re.search(r"(/dev/disk\d+)", line)
        if match:
            return match.group(1)
    return ""


def _probe_darwin_fs(raw_disk: str) -> str:
    proc = subprocess.run(
        ["diskutil", "info", "-plist", raw_disk],
        check=False,
        capture_output=True,
        timeout=30,
    )
    if proc.returncode != 0:
        return "ntfs"
    try:
        info = plistlib.loads(proc.stdout)
    except Exception:
        return "ntfs"
    filesystem = str(info.get("FilesystemType") or info.get("FilesystemName") or "").lower()
    if "exfat" in filesystem:
        return "exfat"
    if "fat" in filesystem or "msdos" in filesystem:
        return "msdos"
    return "ntfs"


def _mount_fs(
    deps: DepsStatus,
    raw_disk: str,
    clear_mp: Path,
    fstype: str,
    readonly: bool,
    uid: int,
    gid: int,
    log: LogFn,
) -> None:
    if fstype == "ntfs":
        ntfs = deps.paths.get("ntfs-3g")
        if not ntfs:
            raise RunnerError(
                "ntfs-3g is required to mount NTFS BitLocker volumes on macOS. "
                "Install it or use a FAT/ExFAT BitLocker To Go volume."
            )
        opts = [f"uid={uid}", f"gid={gid}"]
        if readonly:
            opts.append("ro")
        res = run([ntfs, "-o", ",".join(opts), raw_disk, str(clear_mp)], timeout=60)
        if not res.ok:
            raise RunnerError(res.stderr.strip() or "ntfs-3g mount failed")
        return

    if fstype == "exfat":
        helper = deps.paths.get("mount_exfat") or "mount_exfat"
    else:
        helper = deps.paths.get("mount_msdos") or "mount_msdos"
    argv = [helper]
    if readonly:
        argv.extend(["-o", "rdonly"])
    argv.extend([raw_disk, str(clear_mp)])
    log(f"Using {helper}")
    res = run(argv, timeout=60)
    if not res.ok:
        raise RunnerError(res.stderr.strip() or f"{helper} failed")


def _size_bytes(num_bytes: object) -> int | None:
    try:
        return int(float(num_bytes))  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None


def _fmt_size(num_bytes: object) -> str:
    try:
        n = float(num_bytes)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return "?"
    units = ["B", "KB", "MB", "GB", "TB"]
    idx = 0
    while n >= 1024 and idx < len(units) - 1:
        n /= 1024.0
        idx += 1
    if idx == 0:
        return f"{int(n)} {units[idx]}"
    return f"{n:.1f} {units[idx]}"
