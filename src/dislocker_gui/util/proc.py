"""Safe subprocess helpers — never shell=True for privileged/secret commands."""

from __future__ import annotations

import subprocess
from collections.abc import Sequence
from dataclasses import dataclass


@dataclass(frozen=True)
class CommandResult:
    """Captured subprocess outcome."""

    argv: tuple[str, ...]
    returncode: int
    stdout: str
    stderr: str

    @property
    def ok(self) -> bool:
        """True when exit code is zero."""
        return self.returncode == 0


def run(
    argv: Sequence[str],
    *,
    stdin_data: str | None = None,
    timeout: float | None = 120.0,
    check: bool = False,
    env: dict[str, str] | None = None,
) -> CommandResult:
    """
    Run a command as an argv list (never via a shell).

    Secrets must be passed through ``stdin_data``, not interpolated into argv.
    """
    if not argv:
        raise ValueError("argv must not be empty")
    # Defense in depth: refuse accidental shell invocation patterns.
    if len(argv) == 1 and any(ch in argv[0] for ch in ("|", ";", "&&", "||", ">")):
        raise ValueError("refusing shell-like single-string argv")

    try:
        completed = subprocess.run(
            list(argv),
            input=stdin_data,
            text=True,
            capture_output=True,
            timeout=timeout,
            check=False,
            env=env,
        )
    except subprocess.TimeoutExpired as exc:
        # Unmount/detach can hang when media was yanked; treat as soft failure
        # so callers can escalate to force teardown instead of crashing.
        out = exc.stdout or ""
        err = exc.stderr or ""
        if isinstance(out, bytes):
            out = out.decode("utf-8", errors="replace")
        if isinstance(err, bytes):
            err = err.decode("utf-8", errors="replace")
        secs = timeout if timeout is not None else "?"
        result = CommandResult(
            argv=tuple(argv),
            returncode=124,
            stdout=out,
            stderr=(err.strip() + f"\ncommand timed out after {secs}s").strip(),
        )
        if check:
            raise
        return result
    result = CommandResult(
        argv=tuple(argv),
        returncode=completed.returncode,
        stdout=completed.stdout or "",
        stderr=completed.stderr or "",
    )
    if check and not result.ok:
        raise subprocess.CalledProcessError(
            result.returncode,
            result.argv,
            output=result.stdout,
            stderr=result.stderr,
        )
    return result


def which(name: str, path_env: str | None = None) -> str | None:
    """Locate an executable on PATH (or a custom PATH string)."""
    import os
    import shutil

    if path_env is not None:
        return shutil.which(name, path=path_env)
    return shutil.which(name) or (
        # Common privileged install prefixes that may not be on a GUI PATH.
        shutil.which(name, path="/usr/local/sbin:/usr/sbin:/sbin:/opt/local/sbin:/usr/local/bin")
        if os.name != "nt"
        else None
    )
