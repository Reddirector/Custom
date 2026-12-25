"""Clean-room Smooth-inspired floating glass-island Top Bar for Windows 11.

Inspired by the UX concepts of fursonek/smooth (floating glass islands, dynamic center pill,
smart auto-hide, safe non-destructive coexistence alongside the native Windows taskbar).
Zero code copied from any GPL repository. Zero process injection.
"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Callable

import psutil
from PySide6.QtCore import QEasingCurve, QPoint, QPropertyAnimation, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QCursor, QDragEnterEvent, QDropEvent, QGuiApplication, QPainter
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from windowcon.core.config import TopBarConfig
from windowcon.core.validation import ValidationError, validate_media_path


def _glass_style(alpha: int, border_alpha: int = 72) -> str:
    return (
        f"background-color: rgba(14, 18, 28, {alpha});"
        f"border: 1px solid rgba(148, 163, 184, {border_alpha});"
        "border-radius: 17px;"
    )


class _IslandFrame(QFrame):
    """Single floating dark-glass pill island."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("smoothIsland")
        self._layout = QHBoxLayout(self)
        self._layout.setContentsMargins(12, 0, 12, 0)
        self._layout.setSpacing(8)
        self.setFixedHeight(34)

    def add_widget(self, widget: QWidget) -> None:
        self._layout.addWidget(widget)


class SmoothTopBar(QWidget):
    """Floating 3-island top bar with dynamic expanding center pill & drag-to-set wallpaper."""

    open_panel_requested = Signal(int)     # tab index (0=Overview, 1=Wallpapers, 2=Widgets, 4=Settings)
    toggle_pause_requested = Signal()
    toggle_widgets_requested = Signal()
    media_dropped = Signal(str)            # validated local media path

    def __init__(
        self,
        *,
        on_wallpaper_label: Callable[[], str] | None = None,
        on_is_paused: Callable[[], bool] | None = None,
    ) -> None:
        super().__init__(None)
        self._on_wallpaper_label = on_wallpaper_label or (lambda: "Wallpaper")
        self._on_is_paused = on_is_paused or (lambda: False)
        self._cfg = TopBarConfig()
        self._hidden_slid = False
        self._expanded = False
        self._shown_y = 10
        self._hidden_y = -32
        self._hover_active = False

        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.Tool
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.WindowDoesNotAcceptFocus
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setAcceptDrops(True)

        outer = QHBoxLayout(self)
        outer.setContentsMargins(16, 0, 16, 0)
        outer.setSpacing(12)

        # ---- Left Island: Brand + Active Wallpaper quick jump ----
        self._left_island = _IslandFrame(self)
        self._dot = QLabel()
        self._dot.setFixedSize(8, 8)
        self._dot.setStyleSheet("background-color: #38BDF8; border-radius: 4px; border: none;")

        self._btn_brand = QPushButton("Custom")
        self._btn_brand.setCursor(Qt.CursorShape.PointingHandCursor)
        self._btn_brand.setStyleSheet(
            "QPushButton { background: transparent; border: none; color: #F5F7FA; "
            "font-size: 12px; font-weight: 700; padding: 0 4px; }"
            "QPushButton:hover { color: #60B2FF; }"
        )
        self._btn_brand.clicked.connect(lambda: self.open_panel_requested.emit(0))

        sep_l = QLabel("|")
        sep_l.setStyleSheet("color: rgba(148, 163, 184, 90); border: none; background: transparent;")

        self._btn_wp = QPushButton("Media")
        self._btn_wp.setCursor(Qt.CursorShape.PointingHandCursor)
        self._btn_wp.setStyleSheet(
            "QPushButton { background: transparent; border: none; color: #A5B4FC; "
            "font-size: 11px; font-weight: 600; padding: 0 4px; }"
            "QPushButton:hover { color: #C7D2FE; }"
        )
        self._btn_wp.clicked.connect(lambda: self.open_panel_requested.emit(1))

        self._left_island.add_widget(self._dot)
        self._left_island.add_widget(self._btn_brand)
        self._left_island.add_widget(sep_l)
        self._left_island.add_widget(self._btn_wp)

        # ---- Center Dynamic Pill: Clock + Expandable Controls / Drop Target ----
        self._center_island = _IslandFrame(self)
        self._lbl_clock = QLabel("00:00")
        self._lbl_clock.setStyleSheet(
            "color: #F5F7FA; font-size: 12px; font-weight: 700; "
            "font-family: 'Segoe UI Variable', 'Segoe UI', sans-serif; "
            "border: none; background: transparent;"
        )
        self._lbl_date = QLabel("Thu, 25 Dec")
        self._lbl_date.setStyleSheet(
            "color: #94A3B8; font-size: 11px; font-weight: 500; "
            "border: none; background: transparent;"
        )
        self._btn_pause = QPushButton("Pause")
        self._btn_pause.setCursor(Qt.CursorShape.PointingHandCursor)
        self._btn_pause.setStyleSheet(
            "QPushButton { background: rgba(10, 132, 255, 50); border: 1px solid rgba(96, 178, 255, 130); "
            "border-radius: 10px; color: #E2ECFF; font-size: 11px; font-weight: 600; padding: 2px 10px; }"
            "QPushButton:hover { background: rgba(10, 132, 255, 95); }"
        )
        self._btn_pause.clicked.connect(self.toggle_pause_requested.emit)
        self._btn_pause.hide()

        self._center_island.add_widget(self._lbl_clock)
        self._center_island.add_widget(self._lbl_date)
        self._center_island.add_widget(self._btn_pause)

        # ---- Right Island: Live CPU / RAM / Battery + Widgets & Settings ----
        self._right_island = _IslandFrame(self)
        self._lbl_cpu = QLabel("CPU --%")
        self._lbl_cpu.setStyleSheet(
            "color: #67E8F9; font-size: 11px; font-weight: 600; "
            "font-family: 'Consolas', monospace; border: none; background: transparent;"
        )
        self._lbl_ram = QLabel("RAM --%")
        self._lbl_ram.setStyleSheet(
            "color: #2DD4BF; font-size: 11px; font-weight: 600; "
            "font-family: 'Consolas', monospace; border: none; background: transparent;"
        )
        self._lbl_bat = QLabel("AC")
        self._lbl_bat.setStyleSheet(
            "color: #CBD5E1; font-size: 11px; font-weight: 600; "
            "font-family: 'Consolas', monospace; border: none; background: transparent;"
        )
        self._btn_widgets = QPushButton("Widgets")
        self._btn_widgets.setCursor(Qt.CursorShape.PointingHandCursor)
        self._btn_widgets.setStyleSheet(
            "QPushButton { background: transparent; border: none; color: #94A3B8; "
            "font-size: 11px; font-weight: 600; padding: 0 4px; }"
            "QPushButton:hover { color: #2DD4BF; }"
        )
        self._btn_widgets.clicked.connect(self.toggle_widgets_requested.emit)

        self._btn_settings = QPushButton("Settings")
        self._btn_settings.setCursor(Qt.CursorShape.PointingHandCursor)
        self._btn_settings.setStyleSheet(
            "QPushButton { background: transparent; border: none; color: #94A3B8; "
            "font-size: 11px; font-weight: 600; padding: 0 4px; }"
            "QPushButton:hover { color: #A5B4FC; }"
        )
        self._btn_settings.clicked.connect(lambda: self.open_panel_requested.emit(4))

        self._right_island.add_widget(self._lbl_cpu)
        self._right_island.add_widget(self._lbl_ram)
        self._right_island.add_widget(self._lbl_bat)
        self._right_island.add_widget(self._btn_widgets)
        self._right_island.add_widget(self._btn_settings)

        outer.addWidget(self._left_island)
        outer.addStretch(1)
        outer.addWidget(self._center_island)
        outer.addStretch(1)
        outer.addWidget(self._right_island)

        self._slide_anim = QPropertyAnimation(self, b"pos", self)
        self._slide_anim.setDuration(220)
        self._slide_anim.setEasingCurve(QEasingCurve.Type.OutCubic)

        self._timer = QTimer(self)
        self._timer.setTimerType(Qt.TimerType.CoarseTimer)
        self._timer.setInterval(1000)
        self._timer.timeout.connect(self._tick)

        self._edge_timer = QTimer(self)
        self._edge_timer.setTimerType(Qt.TimerType.CoarseTimer)
        self._edge_timer.setInterval(180)
        self._edge_timer.timeout.connect(self._check_visibility)

        self._last_metrics_tick = 0.0
        self._apply_island_styles()

    def _apply_island_styles(self) -> None:
        alpha = int(max(0.55, min(1.0, self._cfg.opacity)) * 235)
        self._left_island.setStyleSheet(f"QFrame#smoothIsland {{ {_glass_style(alpha, 78)} }}")
        self._center_island.setStyleSheet(
            f"QFrame#smoothIsland {{ {_glass_style(alpha, 118 if self._expanded else 82)} }}"
        )
        self._right_island.setStyleSheet(f"QFrame#smoothIsland {{ {_glass_style(alpha, 78)} }}")

    def _position_on_primary(self) -> None:
        screen = QGuiApplication.primaryScreen()
        if screen is None:
            return
        geo = screen.geometry()
        self.setFixedSize(geo.width(), 38)
        if self.layout() is not None:
            self.layout().activate()
        self._shown_y = geo.top() + 8
        self._hidden_y = geo.top() - 33
        target_y = self._hidden_y if self._hidden_slid else self._shown_y
        self.move(geo.left(), target_y)

    def apply_config(self, cfg: TopBarConfig, *, engine_active: bool = True) -> None:
        self._cfg = cfg
        self._lbl_cpu.setVisible(cfg.show_metrics)
        self._lbl_ram.setVisible(cfg.show_metrics)
        self._lbl_bat.setVisible(cfg.show_metrics)
        self._apply_island_styles()
        if cfg.enabled and engine_active:
            self._hidden_slid = cfg.mode == "auto_hide"
            self._position_on_primary()
            self._tick(force_metrics=True)
            self.show()
            self._timer.start()
            if cfg.mode in ("auto_hide", "overlap"):
                self._edge_timer.start()
            else:
                self._edge_timer.stop()
        else:
            self._timer.stop()
            self._edge_timer.stop()
            self.hide()

    def _slide_to(self, hidden: bool) -> None:
        if hidden == self._hidden_slid:
            return
        self._hidden_slid = hidden
        target = QPoint(self.x(), self._hidden_y if hidden else self._shown_y)
        self._slide_anim.stop()
        self._slide_anim.setStartValue(self.pos())
        self._slide_anim.setEndValue(target)
        self._slide_anim.start()

    def _check_visibility(self) -> None:
        if not self.isVisible():
            return
        cursor = QCursor.pos()
        screen = QGuiApplication.primaryScreen()
        if screen is None:
            return
        top_y = screen.geometry().top()
        near_top = cursor.y() <= top_y + (52 if not self._hidden_slid else 6)
        if self._cfg.mode == "auto_hide":
            self._slide_to(not (near_top or self._hover_active))
        elif self._cfg.mode == "overlap":
            if near_top or self._hover_active:
                self._slide_to(False)
            else:
                self._slide_to(self._is_top_strip_overlapped(top_y))

    @staticmethod
    def _is_top_strip_overlapped(top_y: int) -> bool:
        """Lightweight check: hide only if foreground non-self window covers top edge."""
        try:
            import ctypes
            from ctypes import wintypes
            import os

            user32 = ctypes.windll.user32
            hwnd = user32.GetForegroundWindow()
            if not hwnd:
                return False
            pid = wintypes.DWORD(0)
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            if pid.value == os.getpid():
                return False
            cls_buf = ctypes.create_unicode_buffer(64)
            user32.GetClassNameW(hwnd, cls_buf, 64)
            if cls_buf.value in ("Progman", "WorkerW", "Shell_TrayWnd"):
                return False
            if user32.IsZoomed(hwnd):
                return True
            rect = wintypes.RECT()
            if user32.GetWindowRect(hwnd, ctypes.byref(rect)):
                return rect.top <= top_y + 20 and (rect.right - rect.left) >= 600
        except Exception:
            return False
        return False

    def _tick(self, *, force_metrics: bool = False) -> None:
        now = datetime.now()
        self._lbl_clock.setText(now.strftime("%H:%M"))
        self._lbl_date.setText(now.strftime("%a, %d %b"))
        wp_text = self._on_wallpaper_label()
        if len(wp_text) > 18:
            wp_text = f"{wp_text[:15]}..."
        self._btn_wp.setText(wp_text)

        paused = self._on_is_paused()
        self._dot.setStyleSheet(
            f"background-color: {'#F5A524' if paused else '#2DD4BF'}; border-radius: 4px; border: none;"
        )
        self._btn_pause.setText("Resume" if paused else "Pause")

        import time as _t

        t = _t.monotonic()
        if self._cfg.show_metrics and (force_metrics or t - self._last_metrics_tick >= 2.0):
            self._last_metrics_tick = t
            cpu = psutil.cpu_percent(interval=None)
            ram = psutil.virtual_memory().percent
            self._lbl_cpu.setText(f"CPU {cpu:.0f}%")
            self._lbl_ram.setText(f"RAM {ram:.0f}%")
            bat = psutil.sensors_battery()
            if bat is None:
                self._lbl_bat.setText("AC")
            else:
                self._lbl_bat.setText(f"{bat.percent:.0f}%{'+' if bat.power_plugged else ''}")

    def enterEvent(self, event) -> None:  # type: ignore[override]
        self._hover_active = True
        self._expanded = True
        self._btn_pause.show()
        self._apply_island_styles()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:  # type: ignore[override]
        self._hover_active = False
        self._expanded = False
        self._btn_pause.hide()
        self._apply_island_styles()
        super().leaveEvent(event)

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:
        if event.mimeData().hasUrls():
            urls = event.mimeData().urls()
            if urls and urls[0].isLocalFile():
                self._center_island.setStyleSheet(
                    "QFrame#smoothIsland { background-color: rgba(10, 132, 255, 70); "
                    "border: 1px solid #38BDF8; border-radius: 17px; }"
                )
                event.acceptProposedAction()
                return
        event.ignore()

    def dragLeaveEvent(self, event) -> None:  # type: ignore[override]
        self._apply_island_styles()
        super().dragLeaveEvent(event)

    def dropEvent(self, event: QDropEvent) -> None:
        self._apply_island_styles()
        urls = event.mimeData().urls()
        if not urls or not urls[0].isLocalFile():
            return
        local_path = urls[0].toLocalFile()
        try:
            resolved = validate_media_path(local_path, require_exists=True)
        except ValidationError:
            return
        self.media_dropped.emit(str(resolved))

    def shutdown(self) -> None:
        self._timer.stop()
        self._edge_timer.stop()
        self._slide_anim.stop()
        self.close()
        self.deleteLater()
