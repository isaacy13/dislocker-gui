"""Tests for safe dislocker argv construction."""

from __future__ import annotations

import pytest

from dislocker_gui.models import MountRequest, UnlockMethod
from dislocker_gui.platform.dislocker_cmd import (
    assert_safe_device,
    assert_safe_volume_label,
    build_dislocker_argv,
)


def test_user_password_uses_stdin_not_argv() -> None:
    req = MountRequest(
        volume="/dev/sdb1",
        method=UnlockMethod.USER_PASSWORD,
        secret="s3cret",
        readonly=True,
    )
    argv, stdin = build_dislocker_argv("/usr/bin/dislocker", req, "/mnt/fuse")
    assert "-u" in argv
    assert "s3cret" not in argv
    assert stdin == "s3cret\n"
    assert argv[-2:] == ["--", "/mnt/fuse"]
    assert "-r" in argv


def test_recovery_password_strips_spaces() -> None:
    req = MountRequest(
        volume="/dev/sdb1",
        method=UnlockMethod.RECOVERY_PASSWORD,
        secret="123456-789012-345678-901234-567890-123456-789012-345678",
        readonly=False,
    )
    argv, stdin = build_dislocker_argv("dislocker", req, "/mnt/fuse")
    assert "-p" in argv
    assert "-r" not in argv
    assert "123456" not in " ".join(argv)
    assert stdin.startswith("123456-789012")


def test_bek_file_on_argv(tmp_path) -> None:
    bek = tmp_path / "key.BEK"
    bek.write_bytes(b"bek")
    req = MountRequest(
        volume="/dev/disk2s1",
        method=UnlockMethod.BEK_FILE,
        secret=str(bek),
        readonly=True,
    )
    argv, stdin = build_dislocker_argv("dislocker", req, "/mnt/fuse")
    assert stdin is None
    assert "-f" in argv
    assert str(bek.resolve()) in argv


def test_bek_rejects_relative(tmp_path) -> None:
    req = MountRequest(
        volume="/dev/sdb1",
        method=UnlockMethod.BEK_FILE,
        secret="relative.bek",
        readonly=True,
    )
    with pytest.raises(ValueError, match="absolute"):
        build_dislocker_argv("dislocker", req, "/mnt/fuse")


def test_safe_device_linux() -> None:
    assert_safe_device("/dev/sdb1", platform="linux")
    assert_safe_device("/dev/nvme0n1p3", platform="linux")
    with pytest.raises(ValueError):
        assert_safe_device("/tmp/evil", platform="linux")
    with pytest.raises(ValueError):
        assert_safe_device("/dev/loop0", platform="linux")


def test_safe_device_darwin() -> None:
    assert_safe_device("/dev/disk2s1", platform="darwin")
    with pytest.raises(ValueError):
        assert_safe_device("/dev/sda1", platform="darwin")


def test_volume_label() -> None:
    assert assert_safe_volume_label("MyDisk") == "MyDisk"
    with pytest.raises(ValueError):
        assert_safe_volume_label("../etc")
