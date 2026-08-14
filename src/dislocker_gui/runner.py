"""Mount/unmount orchestration facade."""

from __future__ import annotations

import os
from collections.abc import Callable
from pathlib import Path

from dislocker_gui.deps import discover_deps
from dislocker_gui.models import DepsStatus, MountRequest, MountSession, RunnerError
from dislocker_gui.platform.base import MountBackend
from dislocker_gui.platform.detect import get_mount_backend
from dislocker_gui.safety import assert_safe_session_paths
from dislocker_gui.session import clear_session, load_session, save_session, session_path
from dislocker_gui.util.paths import APP_NAME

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
    force: bool = False,
) -> None:
    """Safely eject the active session.

    Soft unmount escalates to force automatically when the volume is busy.
    Pass ``force=True`` for emergency teardown (e.g. underlying device yanked).
    """
    log = log or (lambda _msg: None)
    deps = deps or discover_deps()
    target = session_file or session_path()
    session = load_session(target)
    if session is None:
        raise RunnerError("No active mount session to eject.")

    if backend is None:
        backend = get_mount_backend(mock=mock or session.platform == "mock")

    home = _home_for_session_file(target)
    try:
        assert_safe_session_paths(session, home=home)
    except ValueError as exc:
        raise RunnerError(str(exc)) from exc

    device_gone = (
        session.platform != "mock" and bool(session.device) and not os.path.exists(session.device)
    )
    if device_gone:
        force = True
        log(
            "Underlying device is gone (drive was unplugged). "
            "Forcing emergency eject to avoid a stuck IOMedia/FUSE stack…"
        )

    if not mock and session.platform != "mock" and not elevated and os.geteuid() != 0:
        from dislocker_gui.elevate import run_elevated_unmount

        run_elevated_unmount(log, session_path=target, force=force)
        return

    try:
        backend.unmount(session, deps, log, force=force)
    except RunnerError:
        if not device_gone:
            raise
        # Device already vanished — clear session so the UI is not stuck, even
        # if some layers could not be torn down cleanly.
        log("Emergency eject finished with warnings; clearing session.")
    clear_session(target)


def reconcile_session(
    deps: DepsStatus | None = None,
    *,
    backend: MountBackend | None = None,
    mock: bool = False,
    session_file: Path | None = None,
    log: LogFn | None = None,
) -> MountSession | None:
    """Return active session if mounts still exist; otherwise clear stale state.

    When the underlying device disappeared but mounts linger, attempt a
    best-effort force eject so macOS does not sit in a busy IOMedia state.
    """
    log = log or (lambda _msg: None)
    target = session_file or session_path()
    session = load_session(target)
    if session is None:
        return None
    if backend is None:
        backend = get_mount_backend(mock=mock or session.platform == "mock")

    device_gone = (
        session.platform != "mock" and bool(session.device) and not os.path.exists(session.device)
    )
    if device_gone:
        log("Device missing while session active — attempting emergency eject.")
        try:
            unmount_volume(
                deps,
                log,
                backend=backend,
                mock=mock,
                session_file=target,
                elevated=os.geteuid() == 0 or mock,
                force=True,
            )
        except Exception as exc:
            log(f"Emergency eject warning: {exc}")
            clear_session(target)
        return None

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


def _home_for_session_file(session_file: Path) -> Path:
    """
    Infer the owning home directory from a session.json path.

    Critical when running elevated as root so we do not use /root as home.
    """
    try:
        path = session_file.resolve()
    except OSError:
        return Path.home()
    if path.name != "session.json" or path.parent.name != APP_NAME:
        return Path.home()
    parent = path.parent.parent
    # Linux: ~/.local/state/dislocker-gui/session.json
    if parent.name == "state" and parent.parent.name == ".local":
        return parent.parent.parent
    # macOS: ~/Library/Application Support/dislocker-gui/session.json
    if parent.name == "Application Support" and parent.parent.name == "Library":
        return parent.parent.parent
    return Path.home()
