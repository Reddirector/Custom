"""Lightweight translucent desktop widgets (zero Chromium, throttled updates)."""

from __future__ import annotations

from datetime import datetime
import time
from typing import Callable

import psutil
from PySide6.QtCore import QEasingCurve, QPoint, QPropertyAnimation, Qt, QTimer
from PySide6.QtGui import QColor, QGuiApplication, QMouseEvent
from PySide6.QtWidgets import QApplication, QLabel, QProgressBar, QVBoxLayout, QWidget

from windowcon.core.config import CustomWidgetSpec, WidgetConfig

WIDGET_META = {
    "clock": ("Clock", "Digital clock"),
    "system_monitor": ("System Monitor", "CPU & RAM"),
    "quick_note": ("Quick Note", "Pinned note"),
    "battery": ("Battery", "Charge & power"),
    "network": ("Network", "Live speed"),
    "storage": ("Storage", "Disk free space"),
    "uptime": ("Uptime", "Session uptime"),
}

LIVE_TOKENS = ("{time}", "{date}", "{cpu}", "{ram}", "{battery}", "{uptime}")


def render_custom_template(text: str) -> str:
    """Safely expand live placeholder tokens in custom widget text (no eval)."""
    if not text or "{" not in text:
        return text
    out = text
    if "{time}" in out:
        out = out.replace("{time}", datetime.now().strftime("%H:%M"))
    if "{date}" in out:
        out = out.replace("{date}", datetime.now().strftime("%a, %d %b"))
    if "{cpu}" in out:
        out = out.replace("{cpu}", f"{psutil.cpu_percent(interval=None):.0f}%")
    if "{ram}" in out:
        out = out.replace("{ram}", f"{psutil.virtual_memory().percent:.0f}%")
    if "{battery}" in out:
        bat = psutil.sensors_battery()
        out = out.replace("{battery}", f"{bat.percent:.0f}%" if bat is not None else "AC")
    if "{uptime}" in out:
        secs = max(0, int(time.time() - psutil.boot_time()))
        hrs, rem = divmod(secs // 60, 60)
        days, hrs = divmod(hrs, 24)
        out = out.replace("{uptime}", f"{days}d {hrs}h {rem}m" if days else f"{hrs}h {rem}m")
    return out


_BUILTIN_ACCENTS = {
    "clock": "#60B2FF",
    "system_monitor": "#38BDF8",
    "quick_note": "#818CF8",
    "battery": "#2DD4BF",
    "network": "#38BDF8",
    "storage": "#A5B4FC",
    "uptime": "#94A3B8",
}


class DesktopWidgetCard(QWidget):
    """Frameless translucent desktop overlay widget with optional drag lock."""

    def __init__(
        self,
        widget_id: str,
        on_moved: Callable[[str, int, int], None] | None = None,
    ) -> None:
        super().__init__(None)
        self.widget_id = widget_id
        self._on_moved = on_moved
        self._drag_origin: QPoint | None = None
        self._locked = False
        self._cfg = WidgetConfig()
        self._last_primary = ""
        self._last_secondary = ""
        self._last_net: tuple[float, int, int] | None = None
        self._custom_title = ""
        self._custom_body = ""
        self._accent_hex = "#38BDF8"
        self._last_style_key: tuple[int, str] = (-1, "")

        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self._apply_flags(locked=False)
        self._last_alpha = -1

        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(16, 12, 16, 12)
        self._layout.setSpacing(4)

        self._primary = QLabel(self)
        self._primary.setTextFormat(Qt.TextFormat.PlainText)
        if widget_id == "quick_note":
            self._primary.setStyleSheet(
                "color: #F5F7FA; font-size: 13px; font-weight: 600; "
                "font-family: 'Segoe UI Variable', 'Segoe UI', sans-serif; "
                "background: transparent; border: none;"
            )
            self._primary.setWordWrap(True)
            self._primary.setMaximumWidth(280)
            self._primary.setMaximumHeight(160)
        elif widget_id.startswith("custom:"):
            self._primary.setStyleSheet(
                "color: #A5B4FC; font-size: 11px; font-weight: 700; letter-spacing: 0.5px; "
                "font-family: 'Segoe UI Variable', 'Segoe UI', sans-serif; "
                "background: transparent; border: none;"
            )
            self._primary.setWordWrap(True)
            self._primary.setMaximumWidth(280)
        elif widget_id == "clock":
            self._primary.setStyleSheet(
                "color: #F5F7FA; font-size: 32px; font-weight: 700; letter-spacing: -0.6px; "
                "font-family: 'Segoe UI Variable Display', 'Segoe UI', sans-serif; "
                "background: transparent; border: none;"
            )
        else:
            accent = _BUILTIN_ACCENTS.get(widget_id, "#F5F7FA")
            self._primary.setStyleSheet(
                f"color: {accent}; font-size: 22px; font-weight: 700; "
                "font-family: 'Segoe UI Variable Display', 'Segoe UI', sans-serif; "
                "background: transparent; border: none;"
            )

        self._secondary = QLabel(self)
        self._secondary.setTextFormat(Qt.TextFormat.PlainText)
        if widget_id.startswith("custom:"):
            self._secondary.setWordWrap(True)
            self._secondary.setMaximumWidth(280)
            self._secondary.setStyleSheet(
                "color: #F5F7FA; font-size: 15px; font-weight: 600; "
                "font-family: 'Segoe UI Variable', 'Segoe UI', sans-serif; "
                "background: transparent; border: none;"
            )
        else:
            self._secondary.setStyleSheet(
                "color: #94A3B8; font-size: 12px; font-weight: 500; "
                "font-family: 'Consolas', 'Segoe UI', monospace; "
                "background: transparent; border: none;"
            )
        self._layout.addWidget(self._primary)
        self._layout.addWidget(self._secondary)

        self._bar: QProgressBar | None = None
        if widget_id in ("system_monitor", "storage", "battery"):
            bar = QProgressBar(self)
            bar.setRange(0, 100)
            bar.setTextVisible(False)
            bar.setFixedHeight(5)
            bar.setMinimumWidth(168)
            bar_color = _BUILTIN_ACCENTS.get(widget_id, "#38BDF8")
            bar.setStyleSheet(
                "QProgressBar { background-color: rgba(255, 255, 255, 24); border: none; border-radius: 2px; }"
                f"QProgressBar::chunk {{ background-color: {bar_color}; border-radius: 2px; }}"
            )
            self._bar = bar
            self._layout.addWidget(bar)

        self._fade_anim = QPropertyAnimation(self, b"windowOpacity", self)
        self._fade_anim.setDuration(180)
        self._fade_anim.setEasingCurve(QEasingCurve.Type.OutCubic)

        self.setObjectName("desktopWidgetCard")
        self.refresh_content()

    def _apply_flags(self, locked: bool) -> None:
        self._locked = locked
        flags = (
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.Tool
            | Qt.WindowType.WindowStaysOnBottomHint
        )
        if locked:
            flags |= Qt.WindowType.WindowTransparentForInput
        self.setWindowFlags(flags)

    def apply_config(self, cfg: WidgetConfig, *, global_visible: bool = True) -> None:
        was_locked = self._locked
        self._cfg = cfg
        alpha = int(max(0.35, min(1.0, cfg.opacity)) * 230)
        style_key = (alpha, self._accent_hex)
        if style_key != self._last_style_key:
            self._last_style_key = style_key
            self._last_alpha = alpha
            left_color = (
                self._accent_hex
                if self.widget_id.startswith("custom:")
                else _BUILTIN_ACCENTS.get(self.widget_id, "#38BDF8")
            )
            if self.widget_id.startswith("custom:"):
                self._primary.setStyleSheet(
                    f"color: {left_color}; font-size: 11px; font-weight: 700; letter-spacing: 0.5px; "
                    "font-family: 'Segoe UI Variable', 'Segoe UI', sans-serif; "
                    "background: transparent; border: none;"
                )
            self.setStyleSheet(
                f"""
                QWidget#desktopWidgetCard {{
                    background-color: rgba(14, 18, 28, {alpha});
                    border: 1px solid rgba(148, 163, 184, 72);
                    border-left: 3px solid {left_color};
                    border-radius: 14px;
                }}
                """
            )
        if was_locked != cfg.locked:
            self._apply_flags(cfg.locked)
        self.refresh_content()
        self.adjustSize()
        self._place_on_screen(cfg.position, cfg.offset_x, cfg.offset_y)
        if cfg.enabled and global_visible:
            if not self.isVisible():
                self.setWindowOpacity(0.0)
                self.show()
                self._fade_anim.stop()
                self._fade_anim.setStartValue(0.0)
                self._fade_anim.setEndValue(1.0)
                self._fade_anim.start()
        else:
            self.hide()

    def _anchor_origin(self, preset: str) -> tuple[int, int]:
        screen = QApplication.primaryScreen()
        if screen is None:
            return (24, 24)
        geo = screen.availableGeometry()
        margin = 24
        w = max(160, self.width())
        h = max(64, self.height())
        if preset == "top_left":
            return (geo.left() + margin, geo.top() + margin)
        if preset == "bottom_left":
            return (geo.left() + margin, geo.bottom() - h - margin)
        if preset == "bottom_right":
            return (geo.right() - w - margin, geo.bottom() - h - margin)
        if preset == "center":
            return (geo.left() + (geo.width() - w) // 2, geo.top() + (geo.height() - h) // 2)
        return (geo.right() - w - margin, geo.top() + margin)

    def _clamp_to_virtual_screen(self, x: int, y: int) -> tuple[int, int]:
        screen = QGuiApplication.primaryScreen()
        if screen is None:
            return (x, y)
        vgeo = screen.virtualGeometry()
        max_x = max(vgeo.left(), vgeo.right() - max(80, self.width()))
        max_y = max(vgeo.top(), vgeo.bottom() - max(48, self.height()))
        return (max(vgeo.left(), min(max_x, x)), max(vgeo.top(), min(max_y, y)))

    def _place_on_screen(self, preset: str, offset_x: int, offset_y: int) -> None:
        ax, ay = self._anchor_origin(preset)
        cx, cy = self._clamp_to_virtual_screen(ax + offset_x, ay + offset_y)
        self.move(cx, cy)

    def refresh_content(self) -> None:
        primary = ""
        secondary = ""
        if self.widget_id == "clock":
            now = datetime.now()
            primary = now.strftime("%H:%M")
            secondary = now.strftime("%a, %d %b %Y")
        elif self.widget_id == "system_monitor":
            cpu = psutil.cpu_percent(interval=None)
            mem = psutil.virtual_memory()
            primary = f"CPU {cpu:.0f}%"
            secondary = (
                f"RAM {mem.percent:.0f}%  ({mem.used / (1024**3):.1f}/{mem.total / (1024**3):.1f} GB)"
            )
            if self._bar is not None:
                self._bar.setValue(int(max(0, min(100, cpu))))
        elif self.widget_id == "quick_note":
            primary = self._cfg.note_text or "Quick note..."
            secondary = "Custom Note"
        elif self.widget_id == "battery":
            bat = psutil.sensors_battery()
            if bat is None:
                primary = "AC Power"
                secondary = "Plugged in"
                if self._bar is not None:
                    self._bar.setValue(100)
            else:
                state = "Charging" if bat.power_plugged else "On Battery"
                primary = f"{bat.percent:.0f}%"
                secondary = state
                if self._bar is not None:
                    self._bar.setValue(int(max(0, min(100, bat.percent))))
        elif self.widget_id == "network":
            now_t = time.monotonic()
            io = psutil.net_io_counters()
            if self._last_net is None or now_t <= self._last_net[0]:
                primary = "0 KB/s"
                secondary = "↓ 0  ↑ 0"
            else:
                dt = now_t - self._last_net[0]
                down = max(0.0, (io.bytes_recv - self._last_net[1]) / dt / 1024.0)
                up = max(0.0, (io.bytes_sent - self._last_net[2]) / dt / 1024.0)
                fmt = lambda k: f"{k / 1024:.1f} MB/s" if k >= 1024 else f"{k:.0f} KB/s"
                primary = fmt(down)
                secondary = f"↓ {fmt(down)}  ↑ {fmt(up)}"
            self._last_net = (now_t, io.bytes_recv, io.bytes_sent)
        elif self.widget_id == "storage":
            disk = psutil.disk_usage("C:\\")
            primary = f"{disk.free / (1024**3):.0f} GB free"
            secondary = f"C: {disk.percent:.0f}% used"
            if self._bar is not None:
                self._bar.setValue(int(max(0, min(100, disk.percent))))
        elif self.widget_id == "uptime":
            secs = max(0, int(time.time() - psutil.boot_time()))
            hrs, rem = divmod(secs // 60, 60)
            days, hrs = divmod(hrs, 24)
            primary = f"{days}d {hrs}h {rem}m" if days else f"{hrs}h {rem}m"
            secondary = "System Uptime"
        elif self.widget_id.startswith("custom:"):
            primary = render_custom_template(self._custom_title or "Custom")
            secondary = render_custom_template(self._custom_body or "")

        if primary != self._last_primary or secondary != self._last_secondary:
            self._last_primary = primary
            self._last_secondary = secondary
            self._primary.setText(primary)
            self._secondary.setText(secondary)
            old_size = self.size()
            self.adjustSize()
            if self.size() != old_size and self._cfg.position != "top_left":
                self._place_on_screen(self._cfg.position, self._cfg.offset_x, self._cfg.offset_y)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if not self._locked and event.button() == Qt.MouseButton.LeftButton:
            self._drag_origin = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if self._drag_origin is not None and not self._locked:
            target = event.globalPosition().toPoint() - self._drag_origin
            cx, cy = self._clamp_to_virtual_screen(target.x(), target.y())
            self.move(cx, cy)
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if self._drag_origin is not None and event.button() == Qt.MouseButton.LeftButton:
            self._drag_origin = None
            if self._on_moved is not None:
                ax, ay = self._anchor_origin(self._cfg.position)
                dx = self.x() - ax
                dy = self.y() - ay
                self._cfg.offset_x = dx
                self._cfg.offset_y = dy
                self._on_moved(self.widget_id, dx, dy)
        super().mouseReleaseEvent(event)


class WidgetManager:
    """Owns all desktop widget cards and polls metrics on a single throttled timer."""

    def __init__(self, on_moved: Callable[[str, int, int], None] | None = None) -> None:
        self._on_moved = on_moved
        self._cards: dict[str, DesktopWidgetCard] = {
            wid: DesktopWidgetCard(wid, on_moved=on_moved) for wid in WIDGET_META
        }
        self._custom_cards: dict[str, DesktopWidgetCard] = {}
        self._global_visible = True
        self._paused = False
        self._base_poll_ms = 1500
        self._timer = QTimer()
        self._timer.setTimerType(Qt.TimerType.CoarseTimer)
        self._timer.setInterval(1500)
        self._timer.timeout.connect(self._tick)

    def apply_all(
        self,
        widgets: dict[str, WidgetConfig],
        custom_widgets: list[CustomWidgetSpec] | None = None,
        *,
        poll_ms: int = 1500,
        global_visible: bool = True,
    ) -> None:
        self._global_visible = global_visible
        self._base_poll_ms = max(1000, min(10000, poll_ms))
        visible_ids: list[str] = []
        for wid, card in self._cards.items():
            cfg = widgets.get(wid, WidgetConfig())
            card.apply_config(cfg, global_visible=global_visible)
            if cfg.enabled and global_visible:
                visible_ids.append(wid)

        # Sync user-created custom widgets
        wanted_ids: set[str] = set()
        for spec in custom_widgets or []:
            key = f"custom:{spec.id}"
            wanted_ids.add(key)
            card = self._custom_cards.get(key)
            if card is None:
                card = DesktopWidgetCard(key, on_moved=self._on_moved)
                self._custom_cards[key] = card
            card._custom_title = spec.title
            card._custom_body = spec.body
            card._accent_hex = spec.accent_hex
            card.apply_config(
                WidgetConfig(
                    enabled=spec.enabled,
                    position=spec.position,
                    opacity=spec.opacity,
                    locked=spec.locked,
                    offset_x=spec.offset_x,
                    offset_y=spec.offset_y,
                ),
                global_visible=global_visible,
            )
            if spec.enabled and global_visible:
                visible_ids.append(key)

        for stale in list(self._custom_cards):
            if stale not in wanted_ids:
                old = self._custom_cards.pop(stale)
                old.close()
                old.deleteLater()

        has_live_custom = any(
            cw.enabled and any(tok in (cw.title + cw.body) for tok in LIVE_TOKENS)
            for cw in (custom_widgets or [])
        )
        if any(wid in ("system_monitor", "battery", "network") for wid in visible_ids):
            self._timer.setInterval(self._base_poll_ms)
        elif "clock" in visible_ids or has_live_custom:
            self._timer.setInterval(1000)
        else:
            self._timer.setInterval(15000)

        if visible_ids and not self._paused:
            self._timer.start()
        else:
            self._timer.stop()

    def set_paused(self, paused: bool) -> None:
        if paused == self._paused:
            return
        self._paused = paused
        if paused:
            self._timer.stop()
        elif self._global_visible and any(
            c.isVisible() for c in (*self._cards.values(), *self._custom_cards.values())
        ):
            self._timer.start()

    def set_global_visible(
        self,
        visible: bool,
        widgets: dict[str, WidgetConfig],
        custom_widgets: list[CustomWidgetSpec] | None = None,
    ) -> None:
        self.apply_all(widgets, custom_widgets, poll_ms=self._base_poll_ms, global_visible=visible)

    def _tick(self) -> None:
        for card in (*self._cards.values(), *self._custom_cards.values()):
            if card.isVisible():
                card.refresh_content()

    def shutdown(self) -> None:
        self._timer.stop()
        for card in (*self._cards.values(), *self._custom_cards.values()):
            card.close()
            card.deleteLater()
        self._custom_cards.clear()
