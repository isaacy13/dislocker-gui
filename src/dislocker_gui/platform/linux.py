"""Linux disk enumeration and mount backend."""

from __future__ import annotations

import contextlib
import json
import os
import shutil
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
from dislocker_gui.util.bitlocker import ProbeStatus, probe_bitlocker_device_result
from dislocker_gui.util.proc import run


class LinuxDiskProvider:
    """Enumerate block devices via lsblk JSON."""

    def __init__(self) -> None:
        self.last_probe_denied: list[str] = []

    def list_disks(self) -> list[DiskEntry]:
        """Return partitions (and disks) from lsblk."""
        result = run(
            ["lsblk", "-J", "-b", "-o", "NAME,SIZE,TYPE,FSTYPE,LABEL,MOUNTPOINT,RM,PATH"],
            timeout=30,
        )
        if not result.ok:
            raise RuntimeError(result.stderr.strip() or "lsblk failed")
        try:
            data = json.loads(result.stdout)
        except json.JSONDecodeError as exc:
            raise RuntimeError("lsblk returned invalid JSON") from exc
        entries: list[DiskEntry] = []
        denied: list[str] = []
        for node in data.get("blockdevices", []) or []:
            self._walk(node, entries, denied)
        self.last_probe_denied = denied
        # Prefer BitLocker / removable partitions first.
        entries.sort(key=lambda e: (not e.bitlocker, not e.removable, e.device))
        return entries

    def _walk(self, node: dict, out: list[DiskEntry], denied: list[str]) -> None:
        device = node.get("path") or f"/dev/{node.get('name', '')}"
        typ = (node.get("type") or "").lower()
        if typ in {"part", "disk", "crypt", "loop"}:
            fstype = node.get("fstype") or ""
            mountpoint = node.get("mountpoint") or ""
            size = _fmt_size(node.get("size"))
            bitlocker = fstype.lower() == "bitlocker"
            # When blkid/lsblk omit a type (common for some BitLocker volumes),
            # probe the first sector. Skip mounted nodes and known types.
            if not bitlocker and not mountpoint and typ in {"part", "disk"} and not fstype:
                result = probe_bitlocker_device_result(device)
                if result.is_bitlocker:
                    bitlocker = True
                    fstype = "BitLocker"
                elif result.status is ProbeStatus.PERMISSION_DENIED:
                    denied.append(device)
            out.append(
                DiskEntry(
                    device=device,
                    size=size,
                    label=node.get("label") or ("BitLocker" if bitlocker else ""),
                    fstype=fstype or ("BitLocker" if bitlocker else ""),
                    removable=bool(node.get("rm")),
                    bitlocker=bitlocker,
                    mountpoint=mountpoint,
                    size_bytes=_size_bytes(node.get("size")),
                )
            )
        for child in node.get("children") or []:
            self._walk(child, out, denied)


class LinuxMountBackend:
    """dislocker FUSE + loop mount pipeline for Linux."""

    def mount(
        self,
        req: MountRequest,
        deps: DepsStatus,
        log: LogFn,
        *,
        uid: int | None = None,
        gid: int | None = None,
    ) -> MountSession:
        assert_safe_device(req.volume, platform="linux")
        label = assert_safe_volume_label(req.volume_label)
        dislocker_bin = deps.paths.get("dislocker")
        mount_bin = deps.paths.get("mount")
        if not dislocker_bin or not mount_bin:
            raise RunnerError("Missing dislocker or mount binary")

        uid = os.getuid() if uid is None else uid
        gid = os.getgid() if gid is None else gid

        stamp = str(int(time.time()))
        base = paths.ensure_dir(paths.staging_dir() / f"linux-{stamp}")
        fuse_mp = paths.ensure_dir(base / "fuse")
        clear_mp = paths.ensure_dir(base / "clear")
        session = MountSession(
            device=req.volume,
            fuse_mount=str(fuse_mp),
            clear_mount=str(clear_mp),
            readonly=req.readonly,
            platform="linux",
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

            fstype = _probe_fstype(str(dislocker_file), deps)
            session.filesystem = fstype
            log(f"Detected filesystem: {fstype or 'auto'}")

            options = [f"uid={uid}", f"gid={gid}", "loop"]
            if req.readonly:
                options.append("ro")
            mount_argv = [mount_bin, "-o", ",".join(options)]
            if fstype:
                mount_argv.extend(["-t", fstype])
            mount_argv.extend([str(dislocker_file), str(clear_mp)])
            log(f"Mounting decrypted volume at {clear_mp}…")
            mres = run(mount_argv, timeout=60)
            if not mres.ok:
                raise RunnerError(mres.stderr.strip() or "mount failed")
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
        errors: list[str] = []

        if not force and not session.readonly:
            log("Syncing pending writes…")
            run(["sync"], timeout=30)

        if session.clear_mount and not _linux_unmount_path(
            session.clear_mount, umount, log, force=force, label="volume"
        ):
            errors.append(f"umount failed: {session.clear_mount}")
        if session.fuse_mount and not _linux_unmount_path(
            session.fuse_mount, umount, log, force=force, label="FUSE"
        ):
            errors.append(f"umount failed: {session.fuse_mount}")
        _cleanup_staging(session)
        if errors:
            raise RunnerError("Eject incomplete: " + "; ".join(errors))
        log("Safely ejected.")

    def session_active(self, session: MountSession) -> bool:
        if not session.clear_mount:
            return False
        if session.device and not os.path.exists(session.device):
            return False
        findmnt = which_findmnt()
        if findmnt:
            res = run([findmnt, "--mountpoint", session.clear_mount], timeout=10)
            return res.ok
        # Fallback: mountpoint exists and is a mount.
        path = Path(session.clear_mount)
        return path.is_dir() and os.path.ismount(path)

    def _rollback(self, session: MountSession, deps: DepsStatus, log: LogFn) -> None:
        log("Rolling back partial mount…")
        try:
            self.unmount(session, deps, log, force=True)
        except Exception as exc:
            log(f"Rollback warning: {exc}")


def _linux_unmount_path(
    mountpoint: str,
    umount: str,
    log: LogFn,
    *,
    force: bool,
    label: str,
) -> bool:
    """Unmount with soft → force → lazy escalation. Returns True on success."""
    soft_timeout = 15.0
    force_timeout = 12.0

    def attempt(argv: list[str], timeout: float) -> bool:
        res = run(argv, timeout=timeout)
        return res.ok or _umount_already_gone(res.stderr)

    if not force:
        log(f"Unmounting {label} {mountpoint}…")
        if attempt([umount, mountpoint], soft_timeout):
            return True
        log(f"{label} busy — forcing unmount…")

    else:
        log(f"Forcing {label} unmount {mountpoint}…")

    if attempt([umount, "-f", mountpoint], force_timeout):
        return True
    # Lazy unmount detaches immediately so the device can disappear safely.
    log(f"Lazy-unmounting {label} {mountpoint}…")
    return attempt([umount, "-l", mountpoint], force_timeout)


def _umount_already_gone(stderr: str) -> bool:
    text = (stderr or "").lower()
    return (
        "not mounted" in text
        or "no mount point" in text
        or "not currently mounted" in text
        or "no such file" in text
    )


def which_findmnt() -> str | None:
    from dislocker_gui.util.proc import which

    return which("findmnt")


def _probe_fstype(dislocker_file: str, deps: DepsStatus) -> str:
    blkid = deps.paths.get("blkid")
    if blkid:
        res = run([blkid, "-o", "value", "-s", "TYPE", dislocker_file], timeout=15)
        if res.ok:
            value = res.stdout.strip().lower()
            if value in {"ntfs", "exfat", "vfat", "fat", "msdos"}:
                return "vfat" if value in {"fat", "msdos"} else value
    # Default assumption for classic BitLocker volumes.
    return "ntfs"


def _friendly_dislocker_error(stderr: str, code: int) -> str:
    text = (stderr or "").strip()
    lower = text.lower()
    if "password" in lower or "auth" in lower or code in {1, 2}:
        return "Unlock failed — check the password or recovery key."
    return text or f"dislocker failed (exit {code})"


def _cleanup_staging(session: MountSession) -> None:
    for path in (session.clear_mount, session.fuse_mount):
        if not path:
            continue
        try:
            p = Path(path)
            if p.is_dir():
                with contextlib.suppress(OSError):
                    p.rmdir()
            parent = p.parent
            if parent.name.startswith("linux-") and parent.is_dir():
                shutil.rmtree(parent, ignore_errors=True)
        except OSError:
            pass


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
