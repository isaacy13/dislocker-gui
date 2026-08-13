"""Privileged request validation tests."""

from __future__ import annotations

import os
import pwd

import pytest

from dislocker_gui.privileged import _validate


def _ids() -> tuple[int, int]:
    uid = os.getuid()
    gid = pwd.getpwuid(uid).pw_gid
    return uid, gid


def test_validate_mount_ok() -> None:
    uid, gid = _ids()
    _validate(
        {
            "action": "mount",
            "uid": uid,
            "gid": gid,
            "volume": "/dev/sdb1",
            "method": "user_password",
            "secret": "x",
            "readonly": True,
        },
        expected_action="mount",
        expected_uid=uid,
    )


def test_validate_rejects_uid_mismatch() -> None:
    uid, gid = _ids()
    with pytest.raises(ValueError, match="uid mismatch"):
        _validate(
            {
                "action": "mount",
                "uid": uid + 1,
                "gid": gid,
                "volume": "/dev/sdb1",
                "method": "user_password",
                "secret": "x",
                "readonly": True,
            },
            expected_action="mount",
            expected_uid=uid,
        )


def test_validate_unmount_force_ok() -> None:
    uid, gid = _ids()
    _validate(
        {"action": "unmount", "uid": uid, "gid": gid, "force": True},
        expected_action="unmount",
        expected_uid=uid,
    )


def test_validate_unmount_force_must_be_bool() -> None:
    uid, gid = _ids()
    with pytest.raises(ValueError, match="force"):
        _validate(
            {"action": "unmount", "uid": uid, "gid": gid, "force": "yes"},
            expected_action="unmount",
            expected_uid=uid,
        )
