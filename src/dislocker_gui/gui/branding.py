"""App branding assets (window icon + header mark)."""

from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QIcon, QLinearGradient, QPainter, QPainterPath, QPixmap


def make_app_pixmap(size: int = 128) -> QPixmap:
    """Draw a simple lock-over-disk mark used as the app logo."""
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.GlobalColor.transparent)

    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)

    # Soft slate disc (drive)
    gradient = QLinearGradient(0, 0, size, size)
    gradient.setColorAt(0.0, QColor("#1e293b"))
    gradient.setColorAt(1.0, QColor("#0f172a"))
    painter.setBrush(gradient)
    painter.setPen(Qt.PenStyle.NoPen)
    margin = size * 0.06
    painter.drawEllipse(QRectF(margin, margin, size - 2 * margin, size - 2 * margin))

    # Inner ring
    painter.setBrush(Qt.BrushStyle.NoBrush)
    pen_w = max(2.0, size * 0.045)
    from PySide6.QtGui import QPen

    ring = QPen(QColor("#38bdf8"), pen_w)
    painter.setPen(ring)
    inset = size * 0.18
    painter.drawEllipse(QRectF(inset, inset, size - 2 * inset, size - 2 * inset))

    # Lock body
    lock_color = QColor("#f8fafc")
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(lock_color)
    body_w = size * 0.28
    body_h = size * 0.22
    body_x = (size - body_w) / 2
    body_y = size * 0.48
    painter.drawRoundedRect(QRectF(body_x, body_y, body_w, body_h), size * 0.04, size * 0.04)

    # Lock shackle
    shackle = QPainterPath()
    cx = size / 2
    top = size * 0.30
    shackle_w = size * 0.16
    shackle.moveTo(QPointF(cx - shackle_w / 2, body_y + size * 0.02))
    shackle.arcTo(
        QRectF(cx - shackle_w / 2, top, shackle_w, size * 0.22),
        180,
        -180,
    )
    pen = QPen(lock_color, max(2.0, size * 0.055))
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    painter.strokePath(shackle, pen)

    # Keyhole
    painter.setBrush(QColor("#0f172a"))
    hole_r = size * 0.035
    painter.drawEllipse(QPointF(cx, body_y + body_h * 0.38), hole_r, hole_r)
    painter.drawRoundedRect(
        QRectF(cx - hole_r * 0.45, body_y + body_h * 0.38, hole_r * 0.9, body_h * 0.42),
        hole_r * 0.4,
        hole_r * 0.4,
    )

    painter.end()
    return pixmap


def make_app_icon() -> QIcon:
    """Multi-resolution application icon."""
    icon = QIcon()
    for size in (16, 32, 64, 128, 256):
        icon.addPixmap(make_app_pixmap(size))
    return icon


def brand_font(point_size: int = 22, *, bold: bool = True) -> QFont:
    """Display font for the product name."""
    font = QFont("Avenir Next")
    if not font.exactMatch():
        font = QFont("Helvetica Neue")
    font.setPointSize(point_size)
    font.setBold(bold)
    font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 0.4)
    return font
