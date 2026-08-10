"""Main application window."""

from __future__ import annotations

from datetime import datetime

from PySide6.QtCore import Qt
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QRadioButton,
    QStatusBar,
    QTableWidget,
    QTableWidgetItem,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from dislocker_gui import __version__
from dislocker_gui.deps import discover_deps
from dislocker_gui.disks import list_disk_entries
from dislocker_gui.gui.styles import APP_STYLE
from dislocker_gui.gui.workers import MountWorker, UnmountWorker
from dislocker_gui.models import DepsStatus, DiskEntry, MountRequest, MountSession, UnlockMethod
from dislocker_gui.runner import open_folder, reconcile_session
from dislocker_gui.session import load_session
from dislocker_gui.util.paths import session_path


class MainWindow(QMainWindow):
    """Primary dislocker-gui window."""

    def __init__(self, *, mock: bool = False) -> None:
        super().__init__()
        self.mock = mock
        self.deps: DepsStatus = discover_deps()
        self.entries: list[DiskEntry] = []
        self.session: MountSession | None = None
        self._worker: MountWorker | UnmountWorker | None = None
        self._session_file = session_path()

        title = f"dislocker-gui {__version__}"
        if mock:
            title += " [mock]"
        self.setWindowTitle(title)
        self.setMinimumSize(780, 640)
        self.setStyleSheet(APP_STYLE)

        root = QWidget()
        self.setCentralWidget(root)
        layout = QVBoxLayout(root)

        # Deps banner
        deps_row = QHBoxLayout()
        self.deps_label = QLabel()
        self.deps_label.setWordWrap(True)
        deps_row.addWidget(self.deps_label, stretch=1)
        recheck = QPushButton("Recheck deps")
        recheck.clicked.connect(self.refresh_deps)
        deps_row.addWidget(recheck)
        layout.addLayout(deps_row)

        # Volumes
        vol_box = QGroupBox("Volumes")
        vol_layout = QVBoxLayout(vol_box)
        tools = QHBoxLayout()
        refresh = QPushButton("Refresh")
        refresh.clicked.connect(self.refresh_disks)
        tools.addWidget(refresh)
        self.bitlocker_only = QCheckBox("BitLocker only")
        self.bitlocker_only.setChecked(True)
        self.bitlocker_only.stateChanged.connect(self._rebuild_table)
        tools.addWidget(self.bitlocker_only)
        tools.addStretch(1)
        vol_layout.addLayout(tools)

        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(["Device", "Size", "Label", "Type", "Status"])
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.verticalHeader().setVisible(False)
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.itemSelectionChanged.connect(self._on_selection_changed)
        vol_layout.addWidget(self.table)
        layout.addWidget(vol_box, stretch=2)

        # Actions
        act_box = QGroupBox("Unlock & Mount")
        act_layout = QVBoxLayout(act_box)

        method_row = QHBoxLayout()
        self.method_password = QRadioButton("Password")
        self.method_recovery = QRadioButton("Recovery key")
        self.method_bek = QRadioButton("BEK file")
        self.method_password.setChecked(True)
        for btn in (self.method_password, self.method_recovery, self.method_bek):
            btn.toggled.connect(self._on_method_changed)
            method_row.addWidget(btn)
        method_row.addStretch(1)
        act_layout.addLayout(method_row)

        form = QFormLayout()
        secret_row = QHBoxLayout()
        self.secret_edit = QLineEdit()
        self.secret_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.secret_edit.returnPressed.connect(self.mount_selected)
        secret_row.addWidget(self.secret_edit, stretch=1)
        self.show_secret = QPushButton("Show")
        self.show_secret.setCheckable(True)
        self.show_secret.toggled.connect(self._toggle_secret)
        secret_row.addWidget(self.show_secret)
        self.browse_bek = QPushButton("Browse…")
        self.browse_bek.clicked.connect(self._browse_bek)
        self.browse_bek.setEnabled(False)
        secret_row.addWidget(self.browse_bek)
        self.secret_label = QLabel("Password:")
        form.addRow(self.secret_label, secret_row)
        act_layout.addLayout(form)

        opts = QHBoxLayout()
        self.readonly = QCheckBox("Read-only (recommended)")
        self.readonly.setChecked(True)
        opts.addWidget(self.readonly)
        self.open_after = QCheckBox("Open folder after mount")
        self.open_after.setChecked(True)
        opts.addWidget(self.open_after)
        opts.addStretch(1)
        act_layout.addLayout(opts)

        btn_row = QHBoxLayout()
        self.mount_btn = QPushButton("Unlock & Mount")
        self.mount_btn.setObjectName("primaryButton")
        self.mount_btn.clicked.connect(self.mount_selected)
        btn_row.addWidget(self.mount_btn)
        self.open_btn = QPushButton("Open Folder")
        self.open_btn.clicked.connect(self.open_mounted)
        self.open_btn.setEnabled(False)
        btn_row.addWidget(self.open_btn)
        self.eject_btn = QPushButton("Safely Eject")
        self.eject_btn.setObjectName("dangerButton")
        self.eject_btn.clicked.connect(self.eject_mounted)
        self.eject_btn.setEnabled(False)
        btn_row.addWidget(self.eject_btn)
        btn_row.addStretch(1)
        act_layout.addLayout(btn_row)

        self.mount_path_label = QLabel("Not mounted")
        act_layout.addWidget(self.mount_path_label)
        self.progress = QProgressBar()
        self.progress.setRange(0, 0)  # indeterminate when shown
        self.progress.setTextVisible(False)
        self.progress.hide()
        act_layout.addWidget(self.progress)
        layout.addWidget(act_box)

        # Log
        log_box = QGroupBox("Activity")
        log_layout = QVBoxLayout(log_box)
        self.log_view = QTextEdit()
        self.log_view.setObjectName("logView")
        self.log_view.setReadOnly(True)
        log_layout.addWidget(self.log_view)
        layout.addWidget(log_box, stretch=1)

        self.setStatusBar(QStatusBar())
        self.statusBar().showMessage("Ready")

        # Esc must not abort an in-flight mount (unsafe partial FUSE state).
        # When idle, Esc clears the secret field for a quick retry.
        QShortcut(QKeySequence(Qt.Key.Key_Escape), self, activated=self._on_escape)

        self.refresh_deps()
        self.refresh_disks()
        self._restore_session()

    # --- deps / disks -------------------------------------------------
    def refresh_deps(self) -> None:
        if self.mock:
            self.deps = DepsStatus(
                platform="mock",
                paths={
                    "dislocker": "/mock/dislocker",
                    "mount": "/mock/mount",
                    "umount": "/mock/umount",
                },
            )
            self.deps_label.setText("Mock mode — no real disks or dislocker required.")
            self.deps_label.setObjectName("depsOk")
        else:
            self.deps = discover_deps()
            text = self.deps.summary_line()
            if self.deps.hints:
                text += "\n" + " ".join(self.deps.hints[:2])
            self.deps_label.setText(text)
            if self.deps.core_ok and not self.deps.missing_optional:
                self.deps_label.setObjectName("depsOk")
            elif self.deps.core_ok:
                self.deps_label.setObjectName("depsWarn")
            else:
                self.deps_label.setObjectName("depsBad")
        # Force style refresh for objectName changes
        self.deps_label.style().unpolish(self.deps_label)
        self.deps_label.style().polish(self.deps_label)

    def refresh_disks(self) -> None:
        try:
            self.entries = list_disk_entries(mock=self.mock)
            self._log(f"Found {len(self.entries)} volume(s).")
        except Exception as exc:
            self.entries = []
            self._log(f"Failed to list disks: {exc}")
            QMessageBox.warning(self, "Disk listing failed", str(exc))
        self._rebuild_table()

    def _rebuild_table(self) -> None:
        rows = self.entries
        if self.bitlocker_only.isChecked():
            filtered = [e for e in rows if e.bitlocker]
            # On macOS detection is weak — fall back to all if empty.
            if filtered or any(e.bitlocker for e in rows):
                rows = filtered
        mounted_device = self.session.device if self.session else None
        self.table.setRowCount(0)
        for entry in rows:
            r = self.table.rowCount()
            self.table.insertRow(r)
            status = (
                "Mounted" if mounted_device and entry.device == mounted_device else entry.status
            )
            values = [entry.device, entry.size, entry.label, entry.fstype or "?", status]
            for c, value in enumerate(values):
                item = QTableWidgetItem(value)
                item.setData(Qt.ItemDataRole.UserRole, entry.device)
                self.table.setItem(r, c, item)
        self.table.resizeColumnsToContents()
        self._on_selection_changed()

    def _selected_entry(self) -> DiskEntry | None:
        selected = self.table.selectionModel().selectedRows()
        if not selected:
            return None
        device = self.table.item(selected[0].row(), 0).text()
        for entry in self.entries:
            if entry.device == device:
                return entry
        return None

    def _on_selection_changed(self) -> None:
        has = self._selected_entry() is not None
        busy = self._worker is not None and self._worker.isRunning()
        mounted = self.session is not None
        self.mount_btn.setEnabled(has and not busy and not mounted)
        self.eject_btn.setEnabled(mounted and not busy)
        self.open_btn.setEnabled(mounted and not busy)

    # --- unlock method ------------------------------------------------
    def _on_method_changed(self) -> None:
        if self.method_bek.isChecked():
            self.secret_label.setText("BEK file:")
            self.secret_edit.setEchoMode(QLineEdit.EchoMode.Normal)
            self.browse_bek.setEnabled(True)
            self.show_secret.setEnabled(False)
        elif self.method_recovery.isChecked():
            self.secret_label.setText("Recovery key:")
            self.secret_edit.setEchoMode(
                QLineEdit.EchoMode.Normal
                if self.show_secret.isChecked()
                else QLineEdit.EchoMode.Password
            )
            self.browse_bek.setEnabled(False)
            self.show_secret.setEnabled(True)
        else:
            self.secret_label.setText("Password:")
            self.secret_edit.setEchoMode(
                QLineEdit.EchoMode.Normal
                if self.show_secret.isChecked()
                else QLineEdit.EchoMode.Password
            )
            self.browse_bek.setEnabled(False)
            self.show_secret.setEnabled(True)

    def _toggle_secret(self, checked: bool) -> None:
        if self.method_bek.isChecked():
            return
        self.secret_edit.setEchoMode(
            QLineEdit.EchoMode.Normal if checked else QLineEdit.EchoMode.Password
        )
        self.show_secret.setText("Hide" if checked else "Show")

    def _browse_bek(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "Select BEK file", "", "BEK files (*.bek *.BEK);;All files (*)"
        )
        if path:
            self.secret_edit.setText(path)

    def _unlock_method(self) -> UnlockMethod:
        if self.method_bek.isChecked():
            return UnlockMethod.BEK_FILE
        if self.method_recovery.isChecked():
            return UnlockMethod.RECOVERY_PASSWORD
        return UnlockMethod.USER_PASSWORD

    # --- mount / eject ------------------------------------------------
    def mount_selected(self) -> None:
        entry = self._selected_entry()
        if entry is None:
            QMessageBox.information(self, "Select a volume", "Choose a volume from the list first.")
            return
        if self.session is not None:
            QMessageBox.information(
                self, "Already mounted", "Safely eject the current volume first."
            )
            return
        secret = self.secret_edit.text()
        method = self._unlock_method()
        if method != UnlockMethod.BEK_FILE and not secret:
            QMessageBox.warning(self, "Missing credential", "Enter a password or recovery key.")
            return
        if method == UnlockMethod.BEK_FILE and not secret:
            QMessageBox.warning(self, "Missing BEK file", "Choose a .bek file.")
            return

        readonly = self.readonly.isChecked()
        if not readonly:
            answer = QMessageBox.warning(
                self,
                "Write access",
                "Write mode changes the underlying BitLocker volume.\n"
                "Continue with read/write mounting?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if answer != QMessageBox.StandardButton.Yes:
                return

        label = entry.label.strip() or "BitLocker"
        # Sanitize label for mount path.
        safe = (
            "".join(ch if ch.isalnum() or ch in "._-" else "-" for ch in label)[:32] or "BitLocker"
        )
        req = MountRequest(
            volume=entry.device,
            method=method,
            secret=secret,
            readonly=readonly,
            volume_label=safe,
            open_after_mount=self.open_after.isChecked(),
        )
        self._set_busy(True, "Mounting…")
        worker = MountWorker(
            req,
            self.deps,
            mock=self.mock,
            session_file=self._session_file,
            parent=self,
        )
        worker.log_line.connect(self._log)
        worker.finished_ok.connect(self._on_mount_ok)
        worker.finished_err.connect(self._on_mount_err)
        self._worker = worker
        worker.start()

    def _on_mount_ok(self, session: object) -> None:
        assert isinstance(session, MountSession)
        self.session = session
        self.mount_path_label.setText(f"Mounted at: {session.clear_mount}")
        self._set_busy(False, "Mounted")
        self.secret_edit.clear()
        self._log(f"Success — mounted at {session.clear_mount}")
        self._rebuild_table()
        if self.open_after.isChecked():
            try:
                open_folder(session.clear_mount)
            except Exception as exc:
                self._log(f"Could not open folder: {exc}")

    def _on_mount_err(self, message: str) -> None:
        self._set_busy(False, "Mount failed")
        self._log(f"Error: {message}")
        QMessageBox.critical(self, "Mount failed", message)

    def eject_mounted(self) -> None:
        if self.session is None:
            return
        self._set_busy(True, "Ejecting…")
        worker = UnmountWorker(
            self.deps,
            mock=self.mock or self.session.platform == "mock",
            session_file=self._session_file,
            parent=self,
        )
        worker.log_line.connect(self._log)
        worker.finished_ok.connect(self._on_eject_ok)
        worker.finished_err.connect(self._on_eject_err)
        self._worker = worker
        worker.start()

    def _on_eject_ok(self) -> None:
        self.session = None
        self.mount_path_label.setText("Not mounted")
        self._set_busy(False, "Ejected")
        self._log("Volume safely ejected.")
        self.refresh_disks()

    def _on_eject_err(self, message: str) -> None:
        self._set_busy(False, "Eject failed")
        self._log(f"Error: {message}")
        QMessageBox.critical(self, "Eject failed", message)

    def open_mounted(self) -> None:
        if not self.session:
            return
        try:
            open_folder(self.session.clear_mount)
        except Exception as exc:
            QMessageBox.warning(self, "Open failed", str(exc))

    def _restore_session(self) -> None:
        session = reconcile_session(self.deps, mock=self.mock, session_file=self._session_file)
        if session is None:
            # Still show a loaded-but-stale? already cleared.
            leftover = load_session(self._session_file)
            if leftover:
                self._log("Cleared stale session file.")
            return
        self.session = session
        self.mount_path_label.setText(f"Mounted at: {session.clear_mount}")
        self._log(f"Restored active session at {session.clear_mount}")
        self._rebuild_table()

    def _set_busy(self, busy: bool, status: str) -> None:
        self.statusBar().showMessage(status)
        if busy:
            self.progress.show()
        else:
            self.progress.hide()
            self._worker = None
        self.mount_btn.setEnabled(
            False if busy else self._selected_entry() is not None and self.session is None
        )
        self.eject_btn.setEnabled(False if busy else self.session is not None)
        self.open_btn.setEnabled(False if busy else self.session is not None)
        self.table.setEnabled(not busy)
        self.secret_edit.setEnabled(not busy)

    def _on_escape(self) -> None:
        """Ignore Esc while a mount/eject worker runs; otherwise clear the secret."""
        if self._worker is not None and self._worker.isRunning():
            self._log("Cannot cancel while a mount/eject is in progress.")
            return
        self.secret_edit.clear()
        self.secret_edit.setFocus()

    def _log(self, message: str) -> None:
        stamp = datetime.now().strftime("%H:%M:%S")
        self.log_view.append(f"[{stamp}] {message}")

    def closeEvent(self, event) -> None:
        if self.session is not None:
            answer = QMessageBox.question(
                self,
                "Safely eject?",
                "A BitLocker volume is still mounted.\nSafely eject before quitting?",
                QMessageBox.StandardButton.Yes
                | QMessageBox.StandardButton.No
                | QMessageBox.StandardButton.Cancel,
                QMessageBox.StandardButton.Yes,
            )
            if answer == QMessageBox.StandardButton.Cancel:
                event.ignore()
                return
            if answer == QMessageBox.StandardButton.Yes:
                try:
                    from dislocker_gui.runner import unmount_volume

                    unmount_volume(
                        self.deps,
                        log=self._log,
                        mock=self.mock or self.session.platform == "mock",
                        session_file=self._session_file,
                        elevated=self.mock,
                    )
                    self.session = None
                except Exception as exc:
                    QMessageBox.critical(self, "Eject failed", str(exc))
                    event.ignore()
                    return
        event.accept()
