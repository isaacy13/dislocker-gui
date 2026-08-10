"""Application stylesheet — clean, modern, readable."""

APP_STYLE = """
QMainWindow {
    background: #f4f6f9;
}
QWidget {
    font-size: 13px;
    font-family: "Segoe UI", "SF Pro Text", "Helvetica Neue", sans-serif;
    color: #0f172a;
}
QLabel#titleLabel {
    font-size: 20px;
    font-weight: 700;
    color: #0f172a;
}
QLabel#brandLabel {
    font-size: 22px;
    font-weight: 700;
    color: #0f172a;
}
QLabel#brandLogo {
    background: transparent;
}
QLabel#subtitleLabel {
    font-size: 12px;
    color: #64748b;
}
QFrame#card {
    background: #ffffff;
    border: 1px solid #e2e8f0;
    border-radius: 12px;
}
QLabel#sectionTitle {
    font-size: 13px;
    font-weight: 700;
    color: #334155;
}
QLabel#helperLabel {
    font-size: 12px;
    color: #64748b;
}
QTableWidget {
    background: #ffffff;
    border: 1px solid #e2e8f0;
    border-radius: 8px;
    gridline-color: #f1f5f9;
    selection-background-color: #dbeafe;
    selection-color: #0f172a;
    outline: none;
}
QTableWidget::item {
    padding: 8px;
}
QHeaderView::section {
    background: #f8fafc;
    color: #475569;
    padding: 8px;
    border: none;
    border-right: 1px solid #e2e8f0;
    border-bottom: 1px solid #e2e8f0;
    font-weight: 600;
}
QLineEdit, QTextEdit {
    background: #ffffff;
    color: #0f172a;
    border: 1px solid #cbd5e1;
    border-radius: 8px;
    padding: 6px 10px;
    min-height: 22px;
    selection-background-color: #bfdbfe;
}
QLineEdit:focus, QTextEdit:focus {
    border: 1px solid #3b82f6;
}
QCheckBox, QRadioButton {
    spacing: 8px;
    color: #0f172a;
}
QRadioButton::indicator {
    width: 18px;
    height: 18px;
    border-radius: 10px;
    border: 2px solid #334155;
    background: #ffffff;
}
QRadioButton::indicator:hover {
    border-color: #2563eb;
}
QRadioButton::indicator:checked {
    border: 5px solid #2563eb;
    background: #ffffff;
}
QRadioButton::indicator:unchecked {
    border: 2px solid #334155;
    background: #ffffff;
}
QCheckBox::indicator {
    width: 16px;
    height: 16px;
    border-radius: 4px;
    border: 2px solid #334155;
    background: #ffffff;
}
QCheckBox::indicator:checked {
    border: 2px solid #2563eb;
    background: #2563eb;
}
QPushButton {
    background: #ffffff;
    color: #0f172a;
    border: 1px solid #cbd5e1;
    border-radius: 8px;
    padding: 6px 14px;
    min-height: 22px;
    font-weight: 600;
}
QPushButton:hover {
    background: #f8fafc;
}
QPushButton:disabled {
    color: #94a3b8;
    background: #f1f5f9;
    border-color: #e2e8f0;
}
QPushButton#primaryButton {
    background-color: #2563eb;
    color: white;
    border: none;
    border-radius: 8px;
    padding: 8px 18px;
    min-height: 26px;
    font-weight: 700;
}
QPushButton#primaryButton:hover {
    background-color: #1d4ed8;
}
QPushButton#primaryButton:disabled {
    background-color: #93c5fd;
    color: #eff6ff;
}
QPushButton#dangerButton {
    background-color: #dc2626;
    color: white;
    border: none;
    border-radius: 8px;
    padding: 8px 18px;
    min-height: 26px;
    font-weight: 700;
}
QPushButton#dangerButton:hover {
    background-color: #b91c1c;
}
QPushButton#dangerButton:disabled {
    background-color: #e5e7eb;
    color: #9ca3af;
}
QPushButton#ghostButton {
    background: transparent;
    color: #0f172a;
    border: 1px solid #cbd5e1;
}
QSplitter::handle {
    background: #e2e8f0;
    margin: 2px 40%;
    border-radius: 2px;
}
QSplitter::handle:vertical {
    height: 6px;
}
QSplitter::handle:hover {
    background: #94a3b8;
}
QFrame#mountedCard {
    background: #ecfdf5;
    border: 1px solid #a7f3d0;
    border-radius: 12px;
}
QLabel#mountedTitle {
    font-weight: 700;
    color: #065f46;
    font-size: 14px;
}
QLabel#mountedPath {
    color: #047857;
    font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
    font-size: 12px;
}
QLabel#emptyState {
    color: #64748b;
    padding: 24px;
}
QTextEdit#logView {
    font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
    font-size: 12px;
    background: #0b1220;
    color: #e2e8f0;
    border-radius: 8px;
    border: 1px solid #1e293b;
}
QLabel#depsOk {
    color: #166534;
    background: #dcfce7;
    border: 1px solid #bbf7d0;
    border-radius: 10px;
    padding: 10px 12px;
}
QLabel#depsWarn {
    color: #92400e;
    background: #fef3c7;
    border: 1px solid #fde68a;
    border-radius: 10px;
    padding: 10px 12px;
}
QLabel#depsBad {
    color: #991b1b;
    background: #fee2e2;
    border: 1px solid #fecaca;
    border-radius: 10px;
    padding: 10px 12px;
}
QProgressBar {
    border: none;
    background: #e2e8f0;
    border-radius: 4px;
    height: 6px;
}
QProgressBar::chunk {
    background: #3b82f6;
    border-radius: 4px;
}
QStatusBar {
    background: #ffffff;
    border-top: 1px solid #e2e8f0;
    color: #64748b;
}
QMessageBox {
    background-color: #ffffff;
    color: #0f172a;
}
QMessageBox QLabel {
    color: #0f172a;
    background-color: transparent;
    min-width: 280px;
}
QMessageBox QPushButton {
    background-color: #ffffff;
    color: #0f172a;
    border: 1px solid #cbd5e1;
    border-radius: 8px;
    padding: 6px 16px;
    min-height: 22px;
    min-width: 72px;
}
QMessageBox QPushButton:hover {
    background-color: #f8fafc;
}
QMessageBox QPushButton:default {
    background-color: #2563eb;
    color: #ffffff;
    border: none;
}
QDialog {
    background-color: #ffffff;
    color: #0f172a;
}
QMenu {
    background-color: #ffffff;
    color: #0f172a;
    border: 1px solid #cbd5e1;
    padding: 4px;
}
QMenu::item {
    background-color: transparent;
    color: #0f172a;
    padding: 6px 24px 6px 12px;
}
QMenu::item:selected {
    background-color: #dbeafe;
    color: #0f172a;
}
QMenu::separator {
    height: 1px;
    background: #e2e8f0;
    margin: 4px 8px;
}
"""
