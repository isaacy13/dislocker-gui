"""Tests for path confinement and request-file hardening."""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from dislocker_gui.models import MountSession
from dislocker_gui.safety import assert_safe_session_paths, load_and_unlink_request
from dislocker_gui.util import paths


def test_rejects_session_pointing_at_root(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(paths, "state_dir", lambda home=None: tmp_path / "state")
    monkeypatch.setattr(paths, "staging_dir", lambda home=None: tmp_path / "state" / "staging")
    session = MountSession(
        device="/dev/sdb1",
        fuse_mount="/mnt/evil-fuse",
        clear_mount="/",
        platform="linux",
    )
    with pytest.raises(ValueError, match="unsafe"):
        assert_safe_session_paths(session, home=tmp_path)


def test_accepts_session_under_staging(tmp_path: Path, monkeypatch) -> None:
    staging = tmp_path / "state" / "staging" / "linux-1"
    fuse = staging / "fuse"
    clear = staging / "clear"
    fuse.mkdir(parents=True)
    clear.mkdir(parents=True)
    monkeypatch.setattr(paths, "state_dir", lambda home=None: tmp_path / "state")
    monkeypatch.setattr(paths, "staging_dir", lambda home=None: tmp_path / "state" / "staging")
    session = MountSession(
        device="/dev/sdb1",
        fuse_mount=str(fuse),
        clear_mount=str(clear),
        platform="linux",
    )
    assert_safe_session_paths(session, home=tmp_path)


def test_load_request_happy_path(tmp_path: Path, monkeypatch) -> None:
    uid = os.getuid()
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setattr(
        paths, "state_dir", lambda home_arg=None: home / ".local" / "state" / "dislocker-gui"
    )
    req_dir = paths.ensure_dir(paths.state_dir() / "requests")
    os.chmod(req_dir, 0o700)
    path = req_dir / "dislocker-gui-req-abc123.json"
    path.write_text(
        json.dumps({"action": "unmount", "uid": uid, "gid": os.getgid()}), encoding="utf-8"
    )
    os.chmod(path, 0o600)
    data = load_and_unlink_request(path, uid=uid, home=home)
    assert data["action"] == "unmount"
    assert not path.exists()


def test_load_request_rejects_world_readable(tmp_path: Path, monkeypatch) -> None:
    uid = os.getuid()
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setattr(
        paths, "state_dir", lambda home_arg=None: home / ".local" / "state" / "dislocker-gui"
    )
    req_dir = paths.ensure_dir(paths.state_dir() / "requests")
    os.chmod(req_dir, 0o700)
    path = req_dir / "dislocker-gui-req-abc123.json"
    path.write_text("{}", encoding="utf-8")
    os.chmod(path, 0o644)
    with pytest.raises(ValueError, match="group/world"):
        load_and_unlink_request(path, uid=uid, home=home)
