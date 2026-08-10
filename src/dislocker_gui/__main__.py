"""CLI entry point for dislocker-gui."""

from __future__ import annotations

import argparse
import sys


def main(argv: list[str] | None = None) -> int:
    """Parse args and launch the GUI."""
    parser = argparse.ArgumentParser(
        prog="dislocker-gui",
        description="Graphical wrapper for dislocker (BitLocker on Linux and macOS)",
    )
    parser.add_argument(
        "--mock",
        action="store_true",
        help="Use a mock backend (no real BitLocker hardware or dislocker required)",
    )
    parser.add_argument(
        "--version",
        action="store_true",
        help="Print version and exit",
    )
    args = parser.parse_args(argv)

    if args.version:
        from dislocker_gui import __version__

        print(__version__)
        return 0

    # Import Qt only when launching the UI.
    from PySide6.QtGui import QColor, QPalette
    from PySide6.QtWidgets import QApplication, QStyleFactory

    from dislocker_gui.gui.branding import make_app_icon
    from dislocker_gui.gui.main_window import MainWindow
    from dislocker_gui.gui.styles import APP_STYLE

    app = QApplication(sys.argv)
    app.setApplicationName("dislocker-gui")
    app.setOrganizationName("dislocker-gui")
    app.setWindowIcon(make_app_icon())
    # Fusion applies stylesheets consistently (avoids clipped text / invisible
    # radio indicators on macOS native style).
    fusion = QStyleFactory.create("Fusion")
    if fusion is not None:
        app.setStyle(fusion)
    # Force a light palette so QMessageBox/menus stay readable on dark macOS.
    palette = QPalette()
    palette.setColor(QPalette.ColorRole.Window, QColor("#ffffff"))
    palette.setColor(QPalette.ColorRole.WindowText, QColor("#0f172a"))
    palette.setColor(QPalette.ColorRole.Base, QColor("#ffffff"))
    palette.setColor(QPalette.ColorRole.Text, QColor("#0f172a"))
    palette.setColor(QPalette.ColorRole.Button, QColor("#ffffff"))
    palette.setColor(QPalette.ColorRole.ButtonText, QColor("#0f172a"))
    palette.setColor(QPalette.ColorRole.Highlight, QColor("#dbeafe"))
    palette.setColor(QPalette.ColorRole.HighlightedText, QColor("#0f172a"))
    app.setPalette(palette)
    app.setStyleSheet(APP_STYLE)
    window = MainWindow(mock=args.mock)
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
