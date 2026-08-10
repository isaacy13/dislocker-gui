"""Shared data models for dislocker-gui."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from enum import Enum
from typing import Any


class UnlockMethod(str, Enum):
    """How BitLocker keys are unlocked via dislocker."""

    USER_PASSWORD = "user_password"
    RECOVERY_PASSWORD = "recovery_password"
    BEK_FILE = "bek_file"


@dataclass(frozen=True)
class DiskEntry:
    """One selectable disk or partition."""

    device: str
    size: str = "?"
    label: str = ""
    fstype: str = ""
    removable: bool = False
    bitlocker: bool = False
    mountpoint: str = ""
    size_bytes: int | None = None

    @property
    def summary(self) -> str:
        """Short human-readable row text."""
        parts = [self.device]
        if self.label:
            parts.append(self.label)
        if self.fstype:
            parts.append(self.fstype)
        if self.size and self.size != "?":
            parts.append(self.size)
        return " · ".join(parts)

    @property
    def status(self) -> str:
        """Locked / Mounted heuristic for table display."""
        return "Mounted" if self.mountpoint else "Locked"


@dataclass
class MountRequest:
    """User choices for a Mount operation."""

    volume: str
    method: UnlockMethod
    secret: str
    readonly: bool = True
    volume_label: str = "BitLocker"
    open_after_mount: bool = True


@dataclass
class MountSession:
    """Persisted state for a successful mount (needed for clean eject)."""

    device: str
    fuse_mount: str
    clear_mount: str
    readonly: bool = True
    platform: str = ""
    raw_disk: str = ""
    filesystem: str = ""
    volume_label: str = "BitLocker"

    def to_dict(self) -> dict[str, Any]:
        """Serialize for JSON session file."""
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> MountSession:
        """Deserialize from JSON session file."""
        known = {f.name for f in cls.__dataclass_fields__.values()}  # type: ignore[attr-defined]
        filtered = {k: v for k, v in data.items() if k in known}
        return cls(**filtered)


@dataclass
class DepsStatus:
    """Result of locating required external tools."""

    platform: str
    paths: dict[str, str] = field(default_factory=dict)
    missing_core: list[str] = field(default_factory=list)
    missing_optional: list[str] = field(default_factory=list)
    hints: list[str] = field(default_factory=list)

    @property
    def core_ok(self) -> bool:
        """True when all required tools were found."""
        return not self.missing_core

    def summary_line(self) -> str:
        """One-line status for the UI banner."""
        if self.core_ok and not self.missing_optional:
            return "All required tools found."
        if self.core_ok:
            missing = ", ".join(self.missing_optional)
            return f"Ready (optional missing: {missing})."
        missing = ", ".join(self.missing_core)
        return f"Missing required tools: {missing}."


class RunnerError(RuntimeError):
    """Raised when a mount/unmount step fails."""
