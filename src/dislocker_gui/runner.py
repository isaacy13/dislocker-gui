"""Mount/unmount orchestration facade."""

from __future__ import annotations

import os
from collections.abc import Callable
from pathlib import Path

from dislocker_gui.deps import discover_deps
from dislocker_gui.models import DepsStatus, MountRequest, MountSession, RunnerError
from dislocker_gui.platform.base import MountBackend
from dislocker_gui.platform.detect import get_mount_backend
from dislocker_gui.session import clear_session, load_session, save_session, session_path

LogFn = Callable[[str], None]


def mount_volume(
    req: MountRequest,
    deps: DepsStatus | None = None,
    log: LogFn | None = None,
    *,
    backend: MountBackend | None = None,
    mock: bool = False,
    session_file: Path | None = None,
    elevated: bool = False,
    uid: int | None = None,
    gid: int | None = None,
) -> MountSession:
    """
    Unlock and mount a BitLocker volume.

    When not elevated and not root, delegates to the platform elevation helper.
    """
    log = log or (lambda _msg: None)
    deps = deps or discover_deps()
    target = session_file or session_path()

    existing = load_session(target)
    if existing is not None:
        raise RunnerError(
            "A volume is already mounted. Click Safely Eject before mounting another.\n"
            f"Mounted at: {existing.clear_mount}"
        )

    if backend is None:
        backend = get_mount_backend(mock=mock)

    if not mock and not elevated and os.geteuid() != 0:
        from dislocker_gui.elevate import run_elevated_mount

        return run_elevated_mount(req, log, session_path=target)

    if not mock and not deps.core_ok:
        raise RunnerError("Missing required tools: " + ", ".join(deps.missing_core))

    session = backend.mount(req, deps, log, uid=uid, gid=gid)
    save_session(session, target)
    return session


def unmount_volume(
    deps: DepsStatus | None = None,
    log: LogFn | None = None,
    *,
    backend: MountBackend | None = None,
    mock: bool = False,
    session_file: Path | None = None,
    elevated: bool = False,
) -> None:
    """Safely eject the active session."""
    log = log or (lambda _msg: None)
    deps = deps or discover_deps()
    target = session_file or session_path()
    session = load_session(target)
    if session is None:
        raise RunnerError("No active mount session to eject.")

    if backend is None:
        backend = get_mount_backend(mock=mock or session.platform == "mock")

    if not mock and session.platform != "mock" and not elevated and os.geteuid() != 0:
        from dislocker_gui.elevate import run_elevated_unmount

        run_elevated_unmount(log, session_path=target)
        return

    backend.unmount(session, deps, log)
    clear_session(target)


def reconcile_session(
    deps: DepsStatus | None = None,
    *,
    backend: MountBackend | None = None,
    mock: bool = False,
    session_file: Path | None = None,
) -> MountSession | None:
    """Return active session if mounts still exist; otherwise clear stale state."""
    target = session_file or session_path()
    session = load_session(target)
    if session is None:
        return None
    if backend is None:
        backend = get_mount_backend(mock=mock or session.platform == "mock")
    if backend.session_active(session):
        return session
    clear_session(target)
    return None


def open_folder(path: str) -> None:
    """Open a mounted path in the system file manager."""
    import sys

    from dislocker_gui.util.proc import run

    if sys.platform == "darwin":
        run(["open", path], timeout=15)
    else:
        run(["xdg-open", path], timeout=15)
