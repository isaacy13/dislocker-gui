"""dislocker-gui: cross-platform BitLocker GUI wrapper for dislocker."""

from __future__ import annotations

from pathlib import Path

__all__ = ["__version__"]


def _read_version() -> str:
    """Read version from the repo VERSION file or installed metadata."""
    here = Path(__file__).resolve()
    for parent in here.parents:
        candidate = parent / "VERSION"
        if candidate.is_file():
            return candidate.read_text(encoding="utf-8").strip()
    try:
        from importlib.metadata import version

        return version("dislocker-gui")
    except Exception:
        return "0.0.0"


__version__ = _read_version()
