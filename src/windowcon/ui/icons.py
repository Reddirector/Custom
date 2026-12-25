"""Crisp Lucide/SF-Symbols-inspired geometric vector icons (QPainter, zero Unicode slop)."""

from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap


def render_vector_icon(name: str, color: str = "#E2E8F0", size: int = 24, stroke: float = 1.8) -> QPixmap:
    """Render a crisp antialiased vector icon at any DPI."""
    scale = 2  # Supersample for razor-sharp edges
    px = size * scale
    pix = QPixmap(px, px)
    pix.fill(Qt.GlobalColor.transparent)

    p = QPainter(pix)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    p.scale(px / 24.0, px / 24.0)

    pen = QPen(QColor(color), stroke, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
    p.setPen(pen)
    p.setBrush(Qt.BrushStyle.NoBrush)

    if name == "overview":
        p.drawRoundedRect(QRectF(3.5, 3.5, 7, 7), 1.8, 1.8)
        p.drawRoundedRect(QRectF(13.5, 3.5, 7, 7), 1.8, 1.8)
        p.drawRoundedRect(QRectF(3.5, 13.5, 7, 7), 1.8, 1.8)
        p.drawRoundedRect(QRectF(13.5, 13.5, 7, 7), 1.8, 1.8)
    elif name == "wallpapers":
        p.drawRoundedRect(QRectF(3, 4.5, 18, 15), 2.5, 2.5)
        p.drawEllipse(QPointF(8.5, 9.5), 1.8, 1.8)
        path = QPainterPath()
        path.moveTo(4.2, 18.0)
        path.lineTo(10.0, 12.6)
        path.lineTo(13.6, 15.8)
        path.lineTo(16.6, 13.0)
        path.lineTo(19.8, 18.0)
        p.drawPath(path)
    elif name == "widgets":
        p.drawRoundedRect(QRectF(3.5, 3.5, 17, 7), 2.0, 2.0)
        p.drawRoundedRect(QRectF(3.5, 13.5, 7, 7), 2.0, 2.0)
        p.drawRoundedRect(QRectF(13.5, 13.5, 7, 7), 2.0, 2.0)
    elif name == "taskbar":
        p.drawRoundedRect(QRectF(3, 4.5, 18, 15), 2.5, 2.5)
        p.drawLine(QPointF(3.5, 15.5), QPointF(20.5, 15.5))
        p.drawLine(QPointF(8.0, 17.6), QPointF(16.0, 17.6))
    elif name == "topbar":
        # Monitor with top floating bar (clean mirror of taskbar icon)
        p.drawRoundedRect(QRectF(3, 4.5, 18, 15), 2.5, 2.5)
        p.drawLine(QPointF(3.5, 9.0), QPointF(20.5, 9.0))
        p.drawLine(QPointF(8.0, 6.8), QPointF(16.0, 6.8))
    elif name == "fps":
        # Clean speedometer / gauge icon
        p.drawArc(QRectF(3.5, 5.5, 17, 17), 210 * 16, -240 * 16)
        p.drawLine(QPointF(12, 14.5), QPointF(16.2, 9.8))
        p.drawEllipse(QPointF(12, 14.5), 1.3, 1.3)
    elif name == "power":
        # Crisp lightning bolt icon
        path = QPainterPath()
        path.moveTo(13.2, 3.0)
        path.lineTo(5.8, 13.0)
        path.lineTo(11.6, 13.0)
        path.lineTo(10.8, 21.0)
        path.lineTo(18.2, 11.0)
        path.lineTo(12.4, 11.0)
        path.closeSubpath()
        p.drawPath(path)
    elif name == "settings":
        # Clean horizontal sliders icon (Raycast/macOS style)
        p.drawLine(QPointF(4, 7), QPointF(9, 7))
        p.drawLine(QPointF(13, 7), QPointF(20, 7))
        p.drawEllipse(QPointF(11, 7), 2.0, 2.0)
        p.drawLine(QPointF(4, 12), QPointF(15, 12))
        p.drawLine(QPointF(19, 12), QPointF(20, 12))
        p.drawEllipse(QPointF(17, 12), 2.0, 2.0)
        p.drawLine(QPointF(4, 17), QPointF(6, 17))
        p.drawLine(QPointF(10, 17), QPointF(20, 17))
        p.drawEllipse(QPointF(8, 17), 2.0, 2.0)
    elif name == "clock":
        p.drawEllipse(QPointF(12, 12), 8.5, 8.5)
        p.drawLine(QPointF(12, 7.5), QPointF(12, 12))
        p.drawLine(QPointF(12, 12), QPointF(15.2, 13.8))
    elif name == "system_monitor":
        path = QPainterPath()
        path.moveTo(3, 12.5)
        path.lineTo(7, 12.5)
        path.lineTo(9.8, 6.5)
        path.lineTo(13.5, 17.5)
        path.lineTo(16.5, 10.5)
        path.lineTo(18.5, 12.5)
        path.lineTo(21, 12.5)
        p.drawPath(path)
    elif name == "quick_note":
        p.drawRoundedRect(QRectF(4.5, 3.5, 15, 17), 2.2, 2.2)
        p.drawLine(QPointF(8, 8.5), QPointF(16, 8.5))
        p.drawLine(QPointF(8, 12.5), QPointF(16, 12.5))
        p.drawLine(QPointF(8, 16.5), QPointF(12.5, 16.5))
    elif name == "battery":
        p.drawRoundedRect(QRectF(3, 7.5, 16, 9), 2.0, 2.0)
        p.drawLine(QPointF(21, 10.5), QPointF(21, 13.5))
        p.drawLine(QPointF(6.5, 10.5), QPointF(6.5, 13.5))
        p.drawLine(QPointF(10, 10.5), QPointF(10, 13.5))
    elif name == "network":
        p.drawLine(QPointF(7.5, 5), QPointF(7.5, 18))
        p.drawLine(QPointF(4.5, 8), QPointF(7.5, 5))
        p.drawLine(QPointF(10.5, 8), QPointF(7.5, 5))
        p.drawLine(QPointF(16.5, 19), QPointF(16.5, 6))
        p.drawLine(QPointF(13.5, 16), QPointF(16.5, 19))
        p.drawLine(QPointF(19.5, 16), QPointF(16.5, 19))
    elif name == "storage":
        p.drawRoundedRect(QRectF(3.5, 6.5, 17, 11), 2.2, 2.2)
        p.drawLine(QPointF(3.5, 13), QPointF(20.5, 13))
        p.drawEllipse(QPointF(17, 15.2), 0.7, 0.7)
    elif name == "uptime":
        p.drawEllipse(QPointF(12, 12), 8.5, 8.5)
        p.drawArc(QRectF(6.5, 6.5, 11, 11), 90 * 16, -210 * 16)
    elif name == "play":
        path = QPainterPath()
        path.moveTo(8, 5.5)
        path.lineTo(18.5, 12)
        path.lineTo(8, 18.5)
        path.closeSubpath()
        p.drawPath(path)
    else:
        p.drawEllipse(QPointF(12, 12), 7.5, 7.5)

    p.end()
    pix.setDevicePixelRatio(scale)
    return pix


def make_nav_tile_icon(name: str, active: bool = False, size: int = 38) -> QIcon:
    """Crisp rounded tile housing a geometric vector icon (never Unicode)."""
    scale = 2
    px = size * scale
    pix = QPixmap(px, px)
    pix.fill(Qt.GlobalColor.transparent)

    p = QPainter(pix)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    rect = QRectF(2, 2, px - 4, px - 4)
    radius = px * 0.24

    if active:
        p.setBrush(QColor(10, 132, 255, 42))
        p.setPen(QPen(QColor(10, 132, 255, 140), 2.0))
        fg = "#60B2FF"
    else:
        p.setBrush(QColor(255, 255, 255, 12))
        p.setPen(QPen(QColor(255, 255, 255, 24), 1.8))
        fg = "#94A3B8"

    p.drawRoundedRect(rect, radius, radius)

    inner = render_vector_icon(name, color=fg, size=int(size * 0.56), stroke=1.9)
    iw = inner.width() / inner.devicePixelRatio() * scale
    ih = inner.height() / inner.devicePixelRatio() * scale
    p.drawPixmap(QRectF((px - iw) / 2.0, (px - ih) / 2.0, iw, ih), inner, QRectF(inner.rect()))
    p.end()
    pix.setDevicePixelRatio(scale)
    return QIcon(pix)
