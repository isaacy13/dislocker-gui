"""Shared pytest fixtures for dislocker-gui tests."""

from __future__ import annotations

from pathlib import Path

import pytest

from dislocker_gui.util import paths


@pytest.fixture
def app_state_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Isolate session/staging paths under a temporary directory."""
    root = tmp_path / "dislocker-gui"
    monkeypatch.setattr(paths, "state_dir", lambda home=None: root)
    monkeypatch.setattr(paths, "staging_dir", lambda home=None: root / "staging")
    monkeypatch.setattr(paths, "session_path", lambda home=None: root / "session.json")
    return root
