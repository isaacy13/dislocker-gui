"""Privileged request validation tests."""

from __future__ import annotations

from dislocker_gui.privileged import _validate


def test_validate_mount_ok() -> None:
    _validate(
        {
            "action": "mount",
            "uid": 1000,
            "gid": 1000,
            "volume": "/dev/sdb1",
            "method": "user_password",
            "secret": "x",
            "readonly": True,
        },
        expected_action="mount",
        expected_uid=1000,
    )


def test_validate_rejects_uid_mismatch() -> None:
    try:
        _validate(
            {
                "action": "mount",
                "uid": 1,
                "gid": 1,
                "volume": "/dev/sdb1",
                "method": "user_password",
                "secret": "x",
                "readonly": True,
            },
            expected_action="mount",
            expected_uid=1000,
        )
        ok = True
    except ValueError:
        ok = False
    assert not ok
