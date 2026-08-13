"""Privilege elevation helpers for mount/unmount."""

from __future__ import annotations

import contextlib
import json
import os
import shlex
import sys
import tempfile
from collections.abc import Callable
from pathlib import Path

from dislocker_gui.models import MountRequest, MountSession, RunnerError
from dislocker_gui.session import load_session
from dislocker_gui.util import paths
from dislocker_gui.util.proc import run, which

LogFn = Callable[[str], None]


def needs_elevation() -> bool:
    """True when the process is not root."""
    return os.geteuid() != 0


def run_elevated_mount(
    req: MountRequest,
    log: LogFn,
    *,
    session_path: Path,
) -> MountSession:
    """Elevate and perform a mount, then return the resulting session."""
    log("Administrator privileges required for mounting…")
    request = _write_request(
        {
            "action": "mount",
            "uid": os.getuid(),
            "gid": os.getgid(),
            "volume": req.volume,
            "method": req.method.value,
            "secret": req.secret,
            "readonly": req.readonly,
            "volume_label": req.volume_label,
        }
    )
    try:
        _run_privileged("mount", request, log)
    finally:
        request.unlink(missing_ok=True)
    session = load_session(session_path)
    if session is None:
        raise RunnerError("Elevated mount finished but no session was saved.")
    return session


def run_elevated_unmount(log: LogFn, *, session_path: Path, force: bool = False) -> None:
    """Elevate and unmount the active session."""
    del session_path  # privileged child derives the trusted session path from uid
    log("Administrator privileges required for eject…")
    request = _write_request(
        {
            "action": "unmount",
            "uid": os.getuid(),
            "gid": os.getgid(),
            "force": bool(force),
        }
    )
    try:
        _run_privileged("unmount", request, log)
    finally:
        request.unlink(missing_ok=True)


def _write_request(payload: dict) -> Path:
    base = paths.ensure_dir(paths.requests_dir())
    # Ensure directory is not group/world writable.
    with contextlib.suppress(OSError):
        os.chmod(base, 0o700)
    fd, name = tempfile.mkstemp(prefix="dislocker-gui-req-", suffix=".json", dir=str(base))
    path = Path(name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(payload, handle)
            handle.flush()
            os.fsync(handle.fileno())
        os.chmod(path, 0o600)
    except Exception:
        path.unlink(missing_ok=True)
        raise
    return path


def _run_privileged(action: str, request: Path, log: LogFn) -> None:
    python = sys.executable
    module_argv = [
        python,
        "-m",
        "dislocker_gui.privileged",
        action,
        "--uid",
        str(os.getuid()),
        "--request",
        str(request),
    ]

    if sys.platform == "darwin":
        # Quote each argv for /bin/sh so spaces/$/` cannot break out of do shell script.
        quoted = " ".join(shlex.quote(a) for a in module_argv)
        script = f"do shell script {json.dumps(quoted)} with administrator privileges"
        result = run(["osascript", "-e", script], timeout=300)
        if not result.ok:
            raise RunnerError(
                "Could not elevate on macOS. Launch with: sudo ./run.sh\n"
                + (result.stderr.strip() or result.stdout.strip())
            )
        log("Elevated operation completed.")
        return

    pkexec = which("pkexec")
    if pkexec:
        result = run([pkexec, *module_argv], timeout=300)
        if result.ok:
            log("Elevated operation completed.")
            return
        raise RunnerError(
            "pkexec elevation failed.\n"
            + (result.stderr.strip() or result.stdout.strip() or f"exit {result.returncode}")
        )

    raise RunnerError(
        "Mounting BitLocker volumes requires administrator privileges.\n"
        "Install pkexec (policykit-1) or relaunch with: sudo ./run.sh"
    )
