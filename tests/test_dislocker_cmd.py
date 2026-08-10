"""Tests for safe dislocker argv construction."""

from __future__ import annotations

from pathlib import Path

import pytest

from dislocker_gui.models import MountRequest, UnlockMethod
from dislocker_gui.platform.dislocker_cmd import (
    assert_safe_device,
    assert_safe_volume_label,
    build_dislocker_argv,
    merge_env,
    wait_for_dislocker_file,
)


def test_user_password_uses_env_not_argv() -> None:
    req = MountRequest(
        volume="/dev/sdb1",
        method=UnlockMethod.USER_PASSWORD,
        secret="s3cret",
        readonly=True,
    )
    argv, stdin, env = build_dislocker_argv("/usr/bin/dislocker", req, "/mnt/fuse")
    assert "-u" in argv
    assert "s3cret" not in argv
    assert stdin is None
    assert env == {"DISLOCKER_PASSWORD": "s3cret"}
    assert argv[-2:] == ["--", "/mnt/fuse"]
    assert "-r" in argv
    merged = merge_env(env)
    assert merged is not None
    assert merged["DISLOCKER_PASSWORD"] == "s3cret"


def test_recovery_password_on_argv_optional() -> None:
    req = MountRequest(
        volume="/dev/sdb1",
        method=UnlockMethod.RECOVERY_PASSWORD,
        secret="123456-789012-345678-901234-567890-123456-789012-345678",
        readonly=False,
    )
    argv, stdin, env = build_dislocker_argv("dislocker", req, "/mnt/fuse")
    assert "-p" in argv
    assert "-r" not in argv
    assert stdin is None
    assert env is None
    assert "123456-789012-345678-901234-567890-123456-789012-345678" in argv


def test_bek_file_on_argv(tmp_path) -> None:
    bek = tmp_path / "key.BEK"
    bek.write_bytes(b"bek")
    req = MountRequest(
        volume="/dev/disk2s1",
        method=UnlockMethod.BEK_FILE,
        secret=str(bek),
        readonly=True,
    )
    argv, stdin, env = build_dislocker_argv("dislocker", req, "/mnt/fuse")
    assert stdin is None
    assert env is None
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


def test_wait_for_dislocker_file(tmp_path: Path) -> None:
    fuse = tmp_path / "fuse"
    fuse.mkdir()
    target = fuse / "dislocker-file"
    target.write_text("x", encoding="utf-8")
    assert wait_for_dislocker_file(fuse, timeout=1.0) == target


def test_wait_for_dislocker_file_timeout(tmp_path: Path) -> None:
    fuse = tmp_path / "fuse"
    fuse.mkdir()
    with pytest.raises(FileNotFoundError, match="dislocker-file"):
        wait_for_dislocker_file(fuse, timeout=0.3)


def test_darwin_staging_avoids_spaces() -> None:
    from dislocker_gui.util.paths import staging_dir

    path = staging_dir(home=Path("/Users/demo"), platform="darwin")
    assert " " not in str(path)
    assert "Caches" in path.parts
