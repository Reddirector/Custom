"""Lightweight procedural live wallpaper scenes (zero Chromium, tiny CPU/GPU)."""

from __future__ import annotations

import math
from pathlib import Path
import random

from PySide6.QtCore import QPointF, QRectF
from PySide6.QtGui import QColor, QImage, QLinearGradient, QPainter, QPen, QPixmap, QRadialGradient

SCENE_LABELS = {
    "aurora": "Aurora Mesh",
    "starfield": "Starfield Drift",
    "grid_wave": "Grid Wave",
    "gradient_pulse": "Gradient Pulse",
    "ocean_mist": "Ocean Mist",
    "solar_horizon": "Solar Horizon",
}


class ProceduralSceneRenderer:
    """Draws smooth, battery-friendly animated backgrounds with QPainter."""

    def __init__(self) -> None:
        rng = random.Random(42)
        self._stars = [
            (rng.random(), rng.random(), 0.4 + rng.random() * 1.4, 0.008 + rng.random() * 0.025)
            for _ in range(90)
        ]

    def paint(self, painter: QPainter, rect: QRectF, scene: str, t: float) -> None:
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        if scene == "starfield":
            self._paint_starfield(painter, rect, t)
        elif scene == "grid_wave":
            self._paint_grid_wave(painter, rect, t)
        elif scene == "gradient_pulse":
            self._paint_gradient_pulse(painter, rect, t)
        elif scene == "ocean_mist":
            self._paint_ocean_mist(painter, rect, t)
        elif scene == "solar_horizon":
            self._paint_solar_horizon(painter, rect, t)
        else:
            self._paint_aurora(painter, rect, t)

    def _paint_aurora(self, painter: QPainter, rect: QRectF, t: float) -> None:
        w, h = rect.width(), rect.height()
        bg = QLinearGradient(0, 0, w, h)
        bg.setColorAt(0.0, QColor("#090D16"))
        bg.setColorAt(1.0, QColor("#111827"))
        painter.fillRect(rect, bg)

        orbs = [
            (0.28 + 0.14 * math.sin(t * 0.40), 0.35 + 0.10 * math.cos(t * 0.32), 0.48, "#1D4ED8", 115),
            (0.72 + 0.12 * math.cos(t * 0.35), 0.30 + 0.12 * math.sin(t * 0.28), 0.45, "#0D9488", 95),
            (0.50 + 0.16 * math.sin(t * 0.25 + 1.4), 0.72 + 0.08 * math.cos(t * 0.38), 0.50, "#4F46E5", 85),
        ]
        for cx, cy, r_factor, hex_c, alpha in orbs:
            radius = max(w, h) * r_factor
            grad = QRadialGradient(QPointF(w * cx, h * cy), radius)
            col = QColor(hex_c)
            col.setAlpha(alpha)
            grad.setColorAt(0.0, col)
            grad.setColorAt(1.0, QColor(0, 0, 0, 0))
            painter.fillRect(rect, grad)

    def _paint_starfield(self, painter: QPainter, rect: QRectF, t: float) -> None:
        w, h = rect.width(), rect.height()
        bg = QLinearGradient(0, 0, 0, h)
        bg.setColorAt(0.0, QColor("#05070D"))
        bg.setColorAt(1.0, QColor("#0F172A"))
        painter.fillRect(rect, bg)

        painter.setPen(QPen(QColor(0, 0, 0, 0)))
        for sx, sy, size, speed in self._stars:
            x = ((sx + t * speed) % 1.0) * w
            y = sy * h
            twinkle = 140 + int(90 * math.sin(t * 1.8 + sx * 12.0))
            painter.setBrush(QColor(226, 232, 240, max(50, min(255, twinkle))))
            painter.drawEllipse(QPointF(x, y), size, size)

    def _paint_grid_wave(self, painter: QPainter, rect: QRectF, t: float) -> None:
        w, h = rect.width(), rect.height()
        bg = QLinearGradient(0, 0, 0, h)
        bg.setColorAt(0.0, QColor("#0A0F1D"))
        bg.setColorAt(1.0, QColor("#111B33"))
        painter.fillRect(rect, bg)

        horizon = h * 0.44
        glow = QRadialGradient(QPointF(w * 0.5, horizon), w * 0.45)
        glow.setColorAt(0.0, QColor(56, 189, 248, 80))
        glow.setColorAt(1.0, QColor(0, 0, 0, 0))
        painter.fillRect(rect, glow)

        pen = QPen(QColor(96, 165, 250, 70), 1.0)
        painter.setPen(pen)

        # Horizontal moving perspective lines
        rows = 12
        phase = (t * 0.45) % 1.0
        for i in range(rows):
            frac = ((i + phase) / rows) ** 1.8
            y = horizon + frac * (h - horizon)
            painter.drawLine(QPointF(0, y), QPointF(w, y))

        # Perspective vertical lines
        cols = 14
        vanish_x = w * 0.5
        for c in range(-cols // 2, cols // 2 + 1):
            bx = vanish_x + c * (w / cols) * 2.2
            painter.drawLine(QPointF(vanish_x, horizon), QPointF(bx, h))

    def _paint_gradient_pulse(self, painter: QPainter, rect: QRectF, t: float) -> None:
        w, h = rect.width(), rect.height()
        shift = 0.5 + 0.5 * math.sin(t * 0.35)
        c1 = QColor(int(14 + 10 * shift), int(17 + 16 * shift), int(26 + 24 * shift))
        c2 = QColor(int(19 + 18 * (1 - shift)), int(28 + 20 * shift), int(48 + 30 * shift))
        grad = QLinearGradient(0, 0, w, h)
        grad.setColorAt(0.0, c1)
        grad.setColorAt(1.0, c2)
        painter.fillRect(rect, grad)

    def _paint_ocean_mist(self, painter: QPainter, rect: QRectF, t: float) -> None:
        w, h = rect.width(), rect.height()
        bg = QLinearGradient(0, 0, 0, h)
        bg.setColorAt(0.0, QColor("#040B14"))
        bg.setColorAt(0.55, QColor("#081D31"))
        bg.setColorAt(1.0, QColor("#0D324D"))
        painter.fillRect(rect, bg)
        for i, alpha in enumerate((48, 36, 26)):
            cy = h * (0.62 + i * 0.11) + math.sin(t * (0.45 + i * 0.12) + i) * (h * 0.035)
            grad = QRadialGradient(QPointF(w * (0.3 + 0.22 * i + 0.06 * math.sin(t * 0.3)), cy), w * 0.55)
            grad.setColorAt(0.0, QColor(77, 163, 255, alpha))
            grad.setColorAt(1.0, QColor(0, 0, 0, 0))
            painter.fillRect(rect, grad)

    def _paint_solar_horizon(self, painter: QPainter, rect: QRectF, t: float) -> None:
        w, h = rect.width(), rect.height()
        bg = QLinearGradient(0, 0, 0, h)
        bg.setColorAt(0.0, QColor("#07080F"))
        bg.setColorAt(0.55, QColor("#181A33"))
        bg.setColorAt(1.0, QColor("#0B0C14"))
        painter.fillRect(rect, bg)
        pulse = 0.42 + 0.06 * math.sin(t * 0.35)
        sun = QRadialGradient(QPointF(w * 0.5, h * 0.56), w * pulse)
        sun.setColorAt(0.0, QColor(10, 132, 255, 115))
        sun.setColorAt(0.45, QColor(37, 99, 235, 52))
        sun.setColorAt(1.0, QColor(0, 0, 0, 0))
        painter.fillRect(rect, sun)


def render_scene_pixmap(scene: str, width: int, height: int, t: float = 2.0) -> QPixmap:
    """Render a crisp preview thumbnail for a built-in scene."""
    img = QImage(max(1, width), max(1, height), QImage.Format.Format_ARGB32_Premultiplied)
    painter = QPainter(img)
    ProceduralSceneRenderer().paint(painter, QRectF(0, 0, width, height), scene, t)
    painter.end()
    return QPixmap.fromImage(img)


def export_scene_png(scene: str, out_path: Path, width: int = 1920, height: int = 1080) -> Path:
    """Render a scene to a PNG file suitable for SystemParametersInfoW desktop wallpaper."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    img = QImage(max(1, width), max(1, height), QImage.Format.Format_ARGB32_Premultiplied)
    painter = QPainter(img)
    ProceduralSceneRenderer().paint(painter, QRectF(0, 0, width, height), scene, 2.0)
    painter.end()
    if not img.save(str(out_path), "PNG"):
        raise OSError(f"Failed to save wallpaper image to {out_path}")
    return out_path
