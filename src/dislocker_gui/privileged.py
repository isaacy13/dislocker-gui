"""Elevated child entry point for mount/unmount operations."""

from __future__ import annotations

import argparse
import os
import pwd
import sys
from pathlib import Path

from dislocker_gui.deps import discover_deps
from dislocker_gui.models import MountRequest, RunnerError, UnlockMethod
from dislocker_gui.platform.dislocker_cmd import assert_safe_device, assert_safe_volume_label
from dislocker_gui.runner import mount_volume, unmount_volume
from dislocker_gui.safety import assert_safe_session_paths, load_and_unlink_request
from dislocker_gui.session import load_session, session_path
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

        user_home = Path(pwd.getpwuid(args.uid).pw_dir)
        payload = load_and_unlink_request(args.request, uid=args.uid, home=user_home)
        _validate(payload, expected_action=args.action, expected_uid=args.uid)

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
            # Confirm saved paths are confined (defense in depth).
            saved = load_session(sess)
            if saved is not None:
                assert_safe_session_paths(saved, home=user_home)
        else:
            existing = load_session(sess)
            if existing is None:
                raise RunnerError("No active mount session to eject.")
            assert_safe_session_paths(existing, home=user_home)
            unmount_volume(
                deps,
                log,
                session_file=sess,
                elevated=True,
                force=bool(payload.get("force", False)),
            )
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


def _validate(payload: dict, *, expected_action: str, expected_uid: int) -> None:
    allowed_mount = {
        "action",
        "uid",
        "gid",
        "volume",
        "method",
        "secret",
        "readonly",
        "volume_label",
    }
    allowed_unmount = {"action", "uid", "gid", "force"}
    allowed = allowed_mount if expected_action == "mount" else allowed_unmount
    extra = set(payload) - allowed
    if extra:
        raise ValueError(f"unexpected fields: {sorted(extra)}")
    if payload.get("action") != expected_action:
        raise ValueError("action mismatch")
    if int(payload.get("uid", -1)) != expected_uid:
        raise ValueError("uid mismatch")
    if "gid" not in payload:
        raise ValueError("gid required")
    if (
        expected_action == "unmount"
        and "force" in payload
        and not isinstance(payload["force"], bool)
    ):
        raise ValueError("force must be a boolean")
    # gid must belong to the same user (primary group check is best-effort)
    try:
        pw = pwd.getpwuid(expected_uid)
        if int(payload["gid"]) != int(pw.pw_gid):
            # Allow supplementary groups? Keep strict primary gid for v1.
            raise ValueError("gid does not match invoking user primary group")
    except KeyError as exc:
        raise ValueError("uid has no passwd entry") from exc
    if expected_action == "mount":
        for key in ("volume", "method", "secret", "readonly"):
            if key not in payload:
                raise ValueError(f"missing field: {key}")
        UnlockMethod(str(payload["method"]))


if __name__ == "__main__":
    raise SystemExit(main())
