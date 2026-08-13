"""Main application window."""

from __future__ import annotations

import os
from datetime import datetime

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QBrush, QColor, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QRadioButton,
    QSizePolicy,
    QSplitter,
    QStatusBar,
    QTableWidget,
    QTableWidgetItem,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from dislocker_gui import __version__
from dislocker_gui.deps import discover_deps
from dislocker_gui.disks import list_disks
from dislocker_gui.gui.branding import brand_font, make_app_icon
from dislocker_gui.gui.styles import APP_STYLE
from dislocker_gui.gui.workers import MountWorker, UnmountWorker
from dislocker_gui.models import DepsStatus, DiskEntry, MountRequest, MountSession, UnlockMethod
from dislocker_gui.runner import open_folder, reconcile_session
from dislocker_gui.session import load_session
from dislocker_gui.util.paths import session_path


class _SortableItem(QTableWidgetItem):
    """Table item that sorts by UserRole+1 when present, else by display text."""

    def __lt__(self, other: QTableWidgetItem) -> bool:  # type: ignore[override]
        left = self.data(Qt.ItemDataRole.UserRole + 1)
        right = other.data(Qt.ItemDataRole.UserRole + 1)
        if left is not None and right is not None:
            try:
                return left < right
            except TypeError:
                return str(left) < str(right)
        return self.text().lower() < other.text().lower()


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
        self.setWindowIcon(make_app_icon())
        self.setMinimumSize(860, 700)
        self.setStyleSheet(APP_STYLE)

        root = QWidget()
        self.setCentralWidget(root)
        layout = QVBoxLayout(root)
        layout.setContentsMargins(16, 16, 16, 12)
        layout.setSpacing(12)

        # Brand header
        header = QHBoxLayout()
        header.setSpacing(12)
        logo = QLabel()
        logo.setObjectName("brandLogo")
        logo.setPixmap(make_app_icon().pixmap(44, 44))
        logo.setFixedSize(44, 44)
        header.addWidget(logo, alignment=Qt.AlignmentFlag.AlignTop)
        brand_col = QVBoxLayout()
        brand_col.setSpacing(2)
        brand = QLabel("dislocker-gui")
        brand.setObjectName("brandLabel")
        brand.setFont(brand_font(22))
        tagline = QLabel("BitLocker unlock for Linux and macOS")
        tagline.setObjectName("subtitleLabel")
        tagline.setWordWrap(True)
        brand_col.addWidget(brand)
        brand_col.addWidget(tagline)
        header.addLayout(brand_col, stretch=1)
        layout.addLayout(header)

        # Deps banner
        deps_row = QHBoxLayout()
        self.deps_label = QLabel()
        self.deps_label.setWordWrap(True)
        deps_row.addWidget(self.deps_label, stretch=1)
        recheck = QPushButton("Recheck")
        recheck.setObjectName("ghostButton")
        recheck.clicked.connect(self.refresh_deps)
        deps_row.addWidget(recheck)
        layout.addLayout(deps_row)

        # Volumes card
        vol_card = QFrame()
        vol_card.setObjectName("card")
        vol_layout = QVBoxLayout(vol_card)
        vol_layout.setContentsMargins(14, 14, 14, 14)
        vol_head = QHBoxLayout()
        vol_title = QLabel("Volumes")
        vol_title.setObjectName("sectionTitle")
        vol_head.addWidget(vol_title)
        vol_head.addStretch(1)
        self.bitlocker_only = QCheckBox("BitLocker only")
        self.bitlocker_only.setChecked(True)
        self.bitlocker_only.stateChanged.connect(self._rebuild_table)
        vol_head.addWidget(self.bitlocker_only)
        refresh = QPushButton("Refresh")
        refresh.setObjectName("ghostButton")
        refresh.clicked.connect(self.refresh_disks)
        vol_head.addWidget(refresh)
        vol_layout.addLayout(vol_head)

        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(["Device", "Size", "Label", "Type", "Status"])
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        self.table.verticalHeader().setVisible(False)
        self.table.setShowGrid(False)
        self.table.setWordWrap(False)
        self.table.setTextElideMode(Qt.TextElideMode.ElideMiddle)
        self.table.setSortingEnabled(True)
        header = self.table.horizontalHeader()
        header.setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        header.setStretchLastSection(False)
        header.setSectionsClickable(True)
        header.setSortIndicatorShown(True)
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)  # Device
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)  # Size
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)  # Label
        header.setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)  # Type
        header.setSectionResizeMode(4, QHeaderView.ResizeMode.ResizeToContents)  # Status
        self.table.setMinimumHeight(120)
        self.table.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.table.itemSelectionChanged.connect(self._on_selection_changed)
        self.table.cellDoubleClicked.connect(self._on_row_activated)
        vol_layout.addWidget(self.table, stretch=1)

        self.empty_label = QLabel(
            "No volumes to show.\nPlug in a BitLocker drive and click Refresh, "
            "or uncheck “BitLocker only”."
        )
        self.empty_label.setObjectName("emptyState")
        self.empty_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty_label.hide()
        vol_layout.addWidget(self.empty_label, stretch=1)

        # Splitter so the volumes list can be resized vs unlock/activity below.
        splitter = QSplitter(Qt.Orientation.Vertical)
        splitter.setChildrenCollapsible(False)
        splitter.setHandleWidth(8)
        splitter.addWidget(vol_card)

        bottom = QWidget()
        bottom_layout = QVBoxLayout(bottom)
        bottom_layout.setContentsMargins(0, 0, 0, 0)
        bottom_layout.setSpacing(12)

        # Mounted status card (visible when mounted)
        self.mounted_card = QFrame()
        self.mounted_card.setObjectName("mountedCard")
        mounted_layout = QVBoxLayout(self.mounted_card)
        mounted_layout.setContentsMargins(14, 14, 14, 14)
        mounted_title = QLabel("Volume unlocked and mounted")
        mounted_title.setObjectName("mountedTitle")
        mounted_layout.addWidget(mounted_title)
        self.mount_path_label = QLabel("")
        self.mount_path_label.setObjectName("mountedPath")
        self.mount_path_label.setWordWrap(True)
        self.mount_path_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        mounted_layout.addWidget(self.mount_path_label)
        tip = QLabel(
            "Always use Safely Eject before unplugging. "
            "Yanking a mounted drive can kernel-panic macOS (IOMedia busy timeout)."
        )
        tip.setObjectName("helperLabel")
        tip.setWordWrap(True)
        mounted_layout.addWidget(tip)
        mounted_btns = QHBoxLayout()
        self.open_btn = QPushButton("Open folder")
        self.open_btn.clicked.connect(self.open_mounted)
        mounted_btns.addWidget(self.open_btn)
        self.eject_btn = QPushButton("Safely Eject")
        self.eject_btn.setObjectName("dangerButton")
        self.eject_btn.clicked.connect(self.eject_mounted)
        mounted_btns.addWidget(self.eject_btn)
        mounted_btns.addStretch(1)
        mounted_layout.addLayout(mounted_btns)
        self.mounted_card.hide()
        bottom_layout.addWidget(self.mounted_card)

        # Unlock card (hidden while mounted)
        self.unlock_card = QFrame()
        self.unlock_card.setObjectName("card")
        act_layout = QVBoxLayout(self.unlock_card)
        act_layout.setContentsMargins(14, 14, 14, 14)
        unlock_title = QLabel("Unlock")
        unlock_title.setObjectName("sectionTitle")
        act_layout.addWidget(unlock_title)
        self.helper_label = QLabel("Choose how you unlock this volume.")
        self.helper_label.setObjectName("helperLabel")
        self.helper_label.setWordWrap(True)
        act_layout.addWidget(self.helper_label)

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

        secret_row = QHBoxLayout()
        self.secret_label = QLabel("Password")
        self.secret_label.setMinimumWidth(90)
        secret_row.addWidget(self.secret_label)
        self.secret_edit = QLineEdit()
        self.secret_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.secret_edit.setPlaceholderText("BitLocker password")
        self.secret_edit.returnPressed.connect(self.mount_selected)
        secret_row.addWidget(self.secret_edit, stretch=1)
        self.show_secret = QPushButton("Show")
        self.show_secret.setCheckable(True)
        self.show_secret.setObjectName("ghostButton")
        self.show_secret.toggled.connect(self._toggle_secret)
        secret_row.addWidget(self.show_secret)
        self.browse_bek = QPushButton("Browse…")
        self.browse_bek.setObjectName("ghostButton")
        self.browse_bek.clicked.connect(self._browse_bek)
        self.browse_bek.setEnabled(False)
        secret_row.addWidget(self.browse_bek)
        act_layout.addLayout(secret_row)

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
        self.mount_btn = QPushButton("Unlock Mount")
        self.mount_btn.setObjectName("primaryButton")
        self.mount_btn.clicked.connect(self.mount_selected)
        btn_row.addWidget(self.mount_btn)
        btn_row.addStretch(1)
        act_layout.addLayout(btn_row)

        self.progress = QProgressBar()
        self.progress.setRange(0, 0)
        self.progress.setTextVisible(False)
        self.progress.setFixedHeight(6)
        self.progress.hide()
        act_layout.addWidget(self.progress)
        bottom_layout.addWidget(self.unlock_card)

        # Activity card
        log_card = QFrame()
        log_card.setObjectName("card")
        log_layout = QVBoxLayout(log_card)
        log_layout.setContentsMargins(14, 14, 14, 14)
        log_title = QLabel("Activity")
        log_title.setObjectName("sectionTitle")
        log_layout.addWidget(log_title)
        self.log_view = QTextEdit()
        self.log_view.setObjectName("logView")
        self.log_view.setReadOnly(True)
        self.log_view.setMinimumHeight(100)
        self.log_view.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        log_layout.addWidget(self.log_view)
        bottom_layout.addWidget(log_card, stretch=1)

        splitter.addWidget(bottom)
        splitter.setStretchFactor(0, 3)
        splitter.setStretchFactor(1, 2)
        splitter.setSizes([320, 380])
        layout.addWidget(splitter, stretch=1)

        self.setStatusBar(QStatusBar())
        self.statusBar().showMessage("Ready")

        QShortcut(QKeySequence(Qt.Key.Key_Escape), self, activated=self._on_escape)

        self._device_watch = QTimer(self)
        self._device_watch.setInterval(2000)
        self._device_watch.timeout.connect(self._check_device_present)

        self.refresh_deps()
        self.refresh_disks()
        self._restore_session()
        self._update_mode_ui()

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
            self.deps_label.setText("✓ Mock mode — safe demo without real disks or dislocker.")
            self.deps_label.setObjectName("depsOk")
        else:
            self.deps = discover_deps()
            text = self.deps.summary_line()
            if self.deps.hints:
                text += "\n" + " ".join(self.deps.hints[:2])
            prefix = "✓ " if self.deps.core_ok else "⚠ "
            self.deps_label.setText(prefix + text)
            if self.deps.core_ok and not self.deps.missing_optional:
                self.deps_label.setObjectName("depsOk")
            elif self.deps.core_ok:
                self.deps_label.setObjectName("depsWarn")
            else:
                self.deps_label.setObjectName("depsBad")
        self.deps_label.style().unpolish(self.deps_label)
        self.deps_label.style().polish(self.deps_label)

    def refresh_disks(self) -> None:
        try:
            listing = list_disks(mock=self.mock)
            self.entries = listing.entries
            bitlocker_n = sum(1 for e in self.entries if e.bitlocker)
            self._log(f"Found {len(self.entries)} volume(s), {bitlocker_n} BitLocker.")
            if listing.probe_denied:
                shown = ", ".join(listing.probe_denied[:4])
                more = "" if len(listing.probe_denied) <= 4 else "…"
                self._log(
                    "Could not read BitLocker signatures on "
                    f"{len(listing.probe_denied)} volume(s) ({shown}{more}). "
                    "Launch with sudo ./run.sh so /dev/rdisk* can be probed."
                )
        except Exception as exc:
            self.entries = []
            self._log(f"Failed to list disks: {exc}")
            QMessageBox.warning(self, "Disk listing failed", str(exc))
        self._rebuild_table()

    def _rebuild_table(self) -> None:
        rows = self.entries
        if self.bitlocker_only.isChecked():
            rows = [e for e in rows if e.bitlocker]
        mounted_device = self.session.device if self.session else None
        sorting = self.table.isSortingEnabled()
        self.table.setSortingEnabled(False)
        self.table.setRowCount(0)
        align = Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
        for entry in rows:
            r = self.table.rowCount()
            self.table.insertRow(r)
            status = (
                "Mounted" if mounted_device and entry.device == mounted_device else entry.status
            )
            values = [entry.device, entry.size, entry.label, entry.fstype or "?", status]
            sort_keys: list[object] = [
                entry.device.lower(),
                entry.size_bytes if entry.size_bytes is not None else -1,
                entry.label.lower(),
                (entry.fstype or "?").lower(),
                status.lower(),
            ]
            for c, value in enumerate(values):
                item = _SortableItem(value)
                item.setTextAlignment(align)
                item.setData(Qt.ItemDataRole.UserRole, entry.device)
                item.setData(Qt.ItemDataRole.UserRole + 1, sort_keys[c])
                if c == 4:
                    if status == "Mounted":
                        item.setForeground(QBrush(QColor("#047857")))
                    else:
                        item.setForeground(QBrush(QColor("#b45309")))
                self.table.setItem(r, c, item)
        self.table.setSortingEnabled(sorting)
        self.table.setVisible(bool(rows))
        self.empty_label.setVisible(not bool(rows))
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

    def _can_mount_selection(self) -> bool:
        entry = self._selected_entry()
        busy = self._worker is not None and self._worker.isRunning()
        return entry is not None and entry.bitlocker and self.session is None and not busy

    def _on_selection_changed(self) -> None:
        entry = self._selected_entry()
        busy = self._worker is not None and self._worker.isRunning()
        mounted = self.session is not None
        self.mount_btn.setEnabled(self._can_mount_selection())
        self.eject_btn.setEnabled(mounted and not busy)
        self.open_btn.setEnabled(mounted and not busy)
        if mounted:
            return
        if entry is None:
            self.helper_label.setText("Choose how you unlock this volume.")
        elif not entry.bitlocker:
            self.helper_label.setText(
                "Selected volume is not BitLocker. Unlock Mount is only available "
                "for BitLocker volumes — uncheck “BitLocker only” only to inspect others."
            )
        else:
            self._on_method_changed()

    def _on_row_activated(self, *_args) -> None:
        entry = self._selected_entry()
        if self.session is None and entry is not None and entry.bitlocker:
            self.secret_edit.setFocus()
            self.secret_edit.selectAll()

    # --- unlock method ------------------------------------------------
    def _on_method_changed(self) -> None:
        entry = self._selected_entry()
        if entry is not None and not entry.bitlocker and self.session is None:
            self.helper_label.setText(
                "Selected volume is not BitLocker. Unlock Mount is only available "
                "for BitLocker volumes — uncheck “BitLocker only” only to inspect others."
            )
        elif self.method_bek.isChecked():
            self.secret_label.setText("BEK file")
            self.helper_label.setText(
                "Select a .bek key file from a USB recovery key. Path must be absolute."
            )
            self.secret_edit.setEchoMode(QLineEdit.EchoMode.Normal)
            self.secret_edit.setPlaceholderText("/path/to/XXXX.BEK")
            self.browse_bek.setEnabled(True)
            self.show_secret.setEnabled(False)
        elif self.method_recovery.isChecked():
            self.secret_label.setText("Recovery key")
            self.helper_label.setText(
                "Enter the 48-digit recovery key (dashes optional), usually from your Microsoft account."
            )
            self.secret_edit.setEchoMode(
                QLineEdit.EchoMode.Normal
                if self.show_secret.isChecked()
                else QLineEdit.EchoMode.Password
            )
            self.secret_edit.setPlaceholderText(
                "XXXXXX-XXXXXX-XXXXXX-XXXXXX-XXXXXX-XXXXXX-XXXXXX-XXXXXX"
            )
            self.browse_bek.setEnabled(False)
            self.show_secret.setEnabled(True)
        else:
            self.secret_label.setText("Password")
            self.helper_label.setText("Enter the BitLocker password used to unlock this volume.")
            self.secret_edit.setEchoMode(
                QLineEdit.EchoMode.Normal
                if self.show_secret.isChecked()
                else QLineEdit.EchoMode.Password
            )
            self.secret_edit.setPlaceholderText("BitLocker password")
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

    def _update_mode_ui(self) -> None:
        mounted = self.session is not None
        self.mounted_card.setVisible(mounted)
        self.unlock_card.setVisible(not mounted)
        if mounted and self.session is not None:
            self.mount_path_label.setText(self.session.clear_mount)
            if not self._device_watch.isActive():
                self._device_watch.start()
        else:
            self._device_watch.stop()
        self._on_selection_changed()

    def _check_device_present(self) -> None:
        """Detect USB yank early and force-tear down before the 60s IOMedia panic."""
        if self.session is None or self.mock:
            return
        if self._worker is not None and self._worker.isRunning():
            return
        if self.session.platform == "mock":
            return
        device = self.session.device
        if not device or os.path.exists(device):
            return
        self._log(
            f"Drive disconnected ({device}) — starting emergency force eject "
            "to avoid a kernel busy-timeout panic…"
        )
        self.eject_mounted(force=True)

    # --- mount / eject ------------------------------------------------
    def mount_selected(self) -> None:
        entry = self._selected_entry()
        if entry is None:
            QMessageBox.information(self, "Select a volume", "Choose a volume from the list first.")
            return
        if not entry.bitlocker:
            QMessageBox.information(
                self,
                "Not a BitLocker volume",
                "Unlock Mount is only available for BitLocker volumes.\n"
                "If this is your BitLocker disk, click Refresh after launching with "
                "sudo so the signature can be read.",
            )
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
        self._set_busy(False, "Mounted")
        self.secret_edit.clear()
        self._log(f"Success — mounted at {session.clear_mount}")
        self._update_mode_ui()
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
        self.secret_edit.setFocus()
        self.secret_edit.selectAll()

    def eject_mounted(self, *, force: bool = False) -> None:
        if self.session is None:
            return
        if self._worker is not None and self._worker.isRunning():
            return
        self._set_busy(True, "Force ejecting…" if force else "Ejecting…")
        worker = UnmountWorker(
            self.deps,
            mock=self.mock or self.session.platform == "mock",
            session_file=self._session_file,
            force=force,
            parent=self,
        )
        worker.log_line.connect(self._log)
        worker.finished_ok.connect(self._on_eject_ok)
        worker.finished_err.connect(self._on_eject_err)
        self._worker = worker
        worker.start()

    def _on_eject_ok(self) -> None:
        self.session = None
        self._set_busy(False, "Ejected")
        self._log("Volume safely ejected.")
        self._update_mode_ui()
        self.refresh_disks()

    def _on_eject_err(self, message: str) -> None:
        self._set_busy(False, "Eject failed")
        self._log(f"Error: {message}")
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.Critical)
        box.setWindowTitle("Eject failed")
        box.setText(message)
        box.setInformativeText(
            "The volume may still be busy (Finder, Spotlight, or another app). "
            "Force Eject terminates holders and uses diskutil/hdiutil force flags."
        )
        force_btn = box.addButton("Force Eject", QMessageBox.ButtonRole.AcceptRole)
        box.addButton(QMessageBox.StandardButton.Cancel)
        box.exec()
        if box.clickedButton() == force_btn and self.session is not None:
            self.eject_mounted(force=True)

    def open_mounted(self) -> None:
        if not self.session:
            return
        try:
            open_folder(self.session.clear_mount)
        except Exception as exc:
            QMessageBox.warning(self, "Open failed", str(exc))

    def _restore_session(self) -> None:
        session = reconcile_session(
            self.deps,
            mock=self.mock,
            session_file=self._session_file,
            log=self._log,
        )
        if session is None:
            leftover = load_session(self._session_file)
            if leftover:
                self._log("Cleared stale session file.")
            return
        self.session = session
        self._log(f"Restored active session at {session.clear_mount}")
        self._update_mode_ui()
        self._rebuild_table()

    def _set_busy(self, busy: bool, status: str) -> None:
        self.statusBar().showMessage(status)
        if busy:
            self.progress.show()
        else:
            self.progress.hide()
            self._worker = None
        self.mount_btn.setEnabled(False if busy else self._can_mount_selection())
        self.eject_btn.setEnabled(False if busy else self.session is not None)
        self.open_btn.setEnabled(False if busy else self.session is not None)
        self.table.setEnabled(not busy)
        self.secret_edit.setEnabled(not busy)

    def _on_escape(self) -> None:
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
                        force=False,
                    )
                    self.session = None
                except Exception as exc:
                    retry = QMessageBox.question(
                        self,
                        "Eject failed",
                        f"{exc}\n\nTry Force Eject before quitting?",
                        QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                        QMessageBox.StandardButton.Yes,
                    )
                    if retry == QMessageBox.StandardButton.Yes:
                        try:
                            from dislocker_gui.runner import unmount_volume

                            unmount_volume(
                                self.deps,
                                log=self._log,
                                mock=self.mock or self.session.platform == "mock",
                                session_file=self._session_file,
                                elevated=self.mock,
                                force=True,
                            )
                            self.session = None
                        except Exception as exc2:
                            QMessageBox.critical(self, "Force eject failed", str(exc2))
                            event.ignore()
                            return
                    else:
                        event.ignore()
                        return
        event.accept()
