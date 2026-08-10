"""Elevated child entry point for mount/unmount operations."""

from __future__ import annotations

import argparse
import contextlib
import json
import os
import sys
from pathlib import Path
from typing import Any

from dislocker_gui.deps import discover_deps
from dislocker_gui.models import MountRequest, RunnerError, UnlockMethod
from dislocker_gui.platform.dislocker_cmd import assert_safe_device, assert_safe_volume_label
from dislocker_gui.runner import mount_volume, unmount_volume
from dislocker_gui.session import session_path
from dislocker_gui.util import paths

EXIT_OK = 0
EXIT_VALIDATION = 2
EXIT_RUNNER = 3
EXIT_UNEXPECTED = 4


def main(argv: list[str] | None = None) -> int:
    """Parse request and run elevated mount/unmount."""
    parser = argparse.ArgumentParser(prog="dislocker_gui.privileged")
    parser.add_argument("action", choices=("mount", "unmount"))
    parser.add_argument("--uid", required=True, type=int)
    parser.add_argument("--request", required=True, type=Path)
    args = parser.parse_args(argv)

    try:
        if os.geteuid() != 0:
            print("privileged module must run as root", file=sys.stderr)
            return EXIT_VALIDATION

        payload = _load_request(args.request)
        _validate(payload, expected_action=args.action, expected_uid=args.uid)

        import pwd

        user_home = Path(pwd.getpwuid(args.uid).pw_dir)
        sess = session_path(home=user_home)
        paths.ensure_dir(sess.parent)

        def log(message: str) -> None:
            print(message, flush=True)

        deps = discover_deps()
        if args.action == "mount":
            req = MountRequest(
                volume=str(payload["volume"]),
                method=UnlockMethod(str(payload["method"])),
                secret=str(payload["secret"]),
                readonly=bool(payload["readonly"]),
                volume_label=assert_safe_volume_label(
                    str(payload.get("volume_label", "BitLocker"))
                ),
            )
            platform = "darwin" if sys.platform == "darwin" else "linux"
            assert_safe_device(req.volume, platform=platform)
            mount_volume(
                req,
                deps,
                log,
                session_file=sess,
                elevated=True,
                uid=args.uid,
                gid=int(payload["gid"]),
            )
        else:
            unmount_volume(deps, log, session_file=sess, elevated=True)
        return EXIT_OK
    except (ValueError, KeyError, TypeError) as exc:
        print(f"validation error: {exc}", file=sys.stderr)
        return EXIT_VALIDATION
    except RunnerError as exc:
        print(f"runner error: {exc}", file=sys.stderr)
        return EXIT_RUNNER
    except Exception as exc:
        print(f"unexpected error: {exc}", file=sys.stderr)
        return EXIT_UNEXPECTED


def _load_request(path: Path) -> dict[str, Any]:
    raw = path.read_text(encoding="utf-8")
    data = json.loads(raw)
    if not isinstance(data, dict):
        raise ValueError("request root must be an object")
    # Best-effort unlink so the secret does not linger.
    with contextlib.suppress(OSError):
        path.unlink(missing_ok=True)
    return data


def _validate(payload: dict[str, Any], *, expected_action: str, expected_uid: int) -> None:
    if payload.get("action") != expected_action:
        raise ValueError("action mismatch")
    if int(payload.get("uid", -1)) != expected_uid:
        raise ValueError("uid mismatch")
    if "gid" not in payload:
        raise ValueError("gid required")
    if expected_action == "mount":
        for key in ("volume", "method", "secret", "readonly"):
            if key not in payload:
                raise ValueError(f"missing field: {key}")
        UnlockMethod(str(payload["method"]))


if __name__ == "__main__":
    raise SystemExit(main())
