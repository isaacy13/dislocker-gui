"""Background workers for mount/unmount."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QObject, QThread, Signal

from dislocker_gui.models import DepsStatus, MountRequest
from dislocker_gui.runner import mount_volume, unmount_volume


class MountWorker(QThread):
    """Run mount_volume off the UI thread."""

    log_line = Signal(str)
    finished_ok = Signal(object)  # MountSession
    finished_err = Signal(str)

    def __init__(
        self,
        req: MountRequest,
        deps: DepsStatus,
        *,
        mock: bool = False,
        session_file: Path | None = None,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self._req = req
        self._deps = deps
        self._mock = mock
        self._session_file = session_file

    def run(self) -> None:
        try:
            session = mount_volume(
                self._req,
                self._deps,
                log=self.log_line.emit,
                mock=self._mock,
                session_file=self._session_file,
                elevated=self._mock,  # mock never elevates
            )
            self.finished_ok.emit(session)
        except Exception as exc:
            self.finished_err.emit(str(exc))


class UnmountWorker(QThread):
    """Run unmount_volume off the UI thread."""

    log_line = Signal(str)
    finished_ok = Signal()
    finished_err = Signal(str)

    def __init__(
        self,
        deps: DepsStatus,
        *,
        mock: bool = False,
        session_file: Path | None = None,
        force: bool = False,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self._deps = deps
        self._mock = mock
        self._session_file = session_file
        self._force = force

    def run(self) -> None:
        try:
            unmount_volume(
                self._deps,
                log=self.log_line.emit,
                mock=self._mock,
                session_file=self._session_file,
                elevated=self._mock,
                force=self._force,
            )
            self.finished_ok.emit()
        except Exception as exc:
            self.finished_err.emit(str(exc))
