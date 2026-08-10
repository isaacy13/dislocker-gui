"""Light stylesheet for a clean, readable UI."""

APP_STYLE = """
QMainWindow, QWidget {
    font-size: 13px;
}
QGroupBox {
    font-weight: 600;
    margin-top: 8px;
}
QGroupBox::title {
    subcontrol-origin: margin;
    left: 8px;
    padding: 0 4px;
}
QPushButton#primaryButton {
    background-color: #2563eb;
    color: white;
    border: none;
    border-radius: 6px;
    padding: 8px 16px;
    font-weight: 600;
}
QPushButton#primaryButton:disabled {
    background-color: #bfdbfe;
    color: #eff6ff;
}
QPushButton#dangerButton {
    background-color: #dc2626;
    color: white;
    border: none;
    border-radius: 6px;
    padding: 8px 16px;
    font-weight: 600;
}
QPushButton#dangerButton:disabled {
    background-color: #e5e7eb;
    color: #9ca3af;
}
QTextEdit#logView {
    font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
    font-size: 12px;
}
QLabel#depsOk {
    color: #166534;
    background: #dcfce7;
    border-radius: 6px;
    padding: 8px;
}
QLabel#depsWarn {
    color: #92400e;
    background: #fef3c7;
    border-radius: 6px;
    padding: 8px;
}
QLabel#depsBad {
    color: #991b1b;
    background: #fee2e2;
    border-radius: 6px;
    padding: 8px;
}
"""
