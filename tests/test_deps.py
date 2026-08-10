"""Dependency discovery tests."""

from __future__ import annotations

from dislocker_gui import deps


def test_linux_missing_core(monkeypatch) -> None:
    monkeypatch.setattr(deps, "which", lambda _name: None)
    status = deps.discover_deps("linux")
    assert not status.core_ok
    assert "dislocker" in status.missing_core
    assert status.hints


def test_linux_all_present(monkeypatch) -> None:
    mapping = {
        "dislocker": "/usr/bin/dislocker",
        "dislocker-fuse": "/usr/bin/dislocker-fuse",
        "mount": "/bin/mount",
        "umount": "/bin/umount",
        "lsblk": "/bin/lsblk",
        "blkid": "/sbin/blkid",
        "findmnt": "/bin/findmnt",
        "ntfs-3g": "/bin/ntfs-3g",
        "mount.ntfs-3g": "/sbin/mount.ntfs-3g",
        "pkexec": "/usr/bin/pkexec",
    }
    monkeypatch.setattr(deps, "which", lambda name: mapping.get(name))
    status = deps.discover_deps("linux")
    assert status.core_ok
    assert status.paths["dislocker"] == "/usr/bin/dislocker"


def test_darwin_hints(monkeypatch) -> None:
    monkeypatch.setattr(deps, "which", lambda _name: None)
    status = deps.discover_deps("darwin")
    assert not status.core_ok
    assert any("macFUSE" in h or "dislocker" in h for h in status.hints)
