"""Custom control panel — clean, single-decoder Apple/Linear Dark Mode UI."""

from __future__ import annotations

from ctypes import wintypes
from dataclasses import dataclass
from datetime import datetime
import os
import json
from pathlib import Path
import uuid

from PySide6.QtCore import QByteArray, QEasingCurve, QEvent, QPointF, QPropertyAnimation, QRect, QRectF, QSize, Qt, QThread, QTimer, QUrl, Signal
from PySide6.QtGui import (
    QAction,
    QCloseEvent,
    QColor,
    QDesktopServices,
    QIcon,
    QImage,
    QKeySequence,
    QLinearGradient,
    QPainter,
    QPen,
    QPixmap,
    QPolygonF,
    QShortcut,
)
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QColorDialog,
    QComboBox,
    QDialog,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QStackedWidget,
    QSystemTrayIcon,
    QVBoxLayout,
    QWidget,
)

from windowcon import __version__
from windowcon.core.config import (
    MAX_CUSTOM_WIDGETS,
    AppConfig,
    ConfigStore,
    CustomWidgetSpec,
    WidgetConfig,
    atomic_write_json,
    custom_widget_to_export_dict,
    custom_widgets_pack_dict,
    parse_imported_widgets,
)
from windowcon.core.power_policy import PowerSnapshot, evaluate_pause_state
from windowcon.core.validation import (
    ALLOWED_FIT_MODES,
    ALLOWED_TASKBAR_MODES,
    ALLOWED_WIDGET_POSITIONS,
    ValidationError,
    classify_media_kind,
    is_reparse_or_symlink,
    sanitize_note_text,
    validate_media_path,
    validate_profile_name,
)
from windowcon.taskbar.controller import TaskbarController
from windowcon.ui.icons import make_nav_tile_icon
from windowcon.ui.ios_widgets import (
    IOSSegmentedControl,
    IOSToggle,
    make_ios_icon_badge,
    make_ios_row,
)
from windowcon.ui.theme import QSS
from windowcon.ui.topbar import SmoothTopBar
from windowcon.wallpaper.host import HAS_MULTIMEDIA, SceneCanvas, WallpaperHostWindow
from windowcon.wallpaper.scenes import SCENE_LABELS, export_scene_png, render_scene_pixmap
from windowcon.widgets.overlay import WIDGET_META, WidgetManager
from windowcon.win32.desktop import (
    IS_WINDOWS,
    WM_ENDSESSION,
    get_idle_seconds,
    get_primary_monitor_physical_rect,
    get_windows_wallpaper,
    query_power_snapshot,
    query_taskbar_context,
    register_taskbar_created_message,
    set_windows_lock_screen,
    set_windows_wallpaper,
)

_WIDGET_OPACITY_STEPS = [("light", "Subtle", 0.55), ("medium", "Glass", 0.80), ("solid", "Solid", 0.96)]
_TASKBAR_ALPHA_STEPS = [("subtle", "Subtle", 90), ("medium", "Balanced", 160), ("strong", "Strong", 225)]
_TASKBAR_PALETTE = [
    "#0D1117",  # Obsidian
    "#1A2233",  # Deep Navy
    "#1E293B",  # Slate
    "#2563EB",  # Royal Blue
    "#0A84FF",  # Electric Blue
    "#334155",  # Graphite
]
_WIDGET_ACCENTS = {
    "clock": ("◷", "#1D2432", "#4DA3FF"),
    "system_monitor": ("◈", "#1D2432", "#4DA3FF"),
    "quick_note": ("✎", "#1D2432", "#4DA3FF"),
    "battery": ("⚡", "#1D2432", "#4DA3FF"),
    "network": ("⇅", "#1D2432", "#4DA3FF"),
    "storage": ("◫", "#1D2432", "#4DA3FF"),
    "uptime": ("◔", "#1D2432", "#4DA3FF"),
}
_MAX_CUSTOM_WIDGETS = 12


def _nearest_key(value: float, steps: list[tuple[str, str, float | int]]) -> str:
    return min(steps, key=lambda s: abs(float(s[2]) - value))[0]


def _color_swatch_icon(hex_color: str) -> QIcon:
    pix = QPixmap(16, 16)
    pix.fill(Qt.GlobalColor.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    p.setBrush(QColor(hex_color))
    p.setPen(QColor("#3D475B"))
    p.drawRoundedRect(1, 1, 14, 14, 4, 4)
    p.end()
    return QIcon(pix)


def _nav_badge_icon(glyph: str) -> QIcon:
    pix = QPixmap(64, 64)
    pix.fill(Qt.GlobalColor.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    grad = QLinearGradient(0, 0, 64, 64)
    grad.setColorAt(0.0, QColor("#1E283B"))
    grad.setColorAt(1.0, QColor("#151C2B"))
    p.setBrush(grad)
    p.setPen(QColor("#2F3D57"))
    p.drawRoundedRect(2, 2, 60, 60, 16, 16)
    p.setPen(QColor("#5CAEFF"))
    font = p.font()
    font.setPixelSize(34)
    font.setBold(True)
    p.setFont(font)
    p.drawText(pix.rect(), Qt.AlignmentFlag.AlignCenter, glyph)
    p.end()
    return QIcon(pix)


def _build_app_logo_pixmap(size: int = 128) -> QPixmap:
    pix = QPixmap(size, size)
    pix.fill(Qt.GlobalColor.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    grad = QLinearGradient(0, 0, size, size)
    grad.setColorAt(0.0, QColor("#0A84FF"))
    grad.setColorAt(1.0, QColor("#1D4ED8"))
    p.setBrush(grad)
    p.setPen(Qt.PenStyle.NoPen)
    r = size * 0.24
    p.drawRoundedRect(int(size * 0.04), int(size * 0.04), int(size * 0.92), int(size * 0.92), r, r)
    p.setBrush(QColor(255, 255, 255, 95))
    p.drawRoundedRect(int(size * 0.22), int(size * 0.22), int(size * 0.44), int(size * 0.34), size * 0.07, size * 0.07)
    p.setBrush(QColor("#FFFFFF"))
    p.drawRoundedRect(int(size * 0.34), int(size * 0.36), int(size * 0.44), int(size * 0.34), size * 0.07, size * 0.07)
    p.setBrush(QColor(255, 255, 255, 215))
    p.drawRoundedRect(int(size * 0.24), int(size * 0.77), int(size * 0.52), int(size * 0.08), size * 0.04, size * 0.04)
    p.end()
    return pix


def _build_tray_icon() -> QIcon:
    return QIcon(_build_app_logo_pixmap(64))


class _ClickableFrame(QFrame):
    clicked = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def mouseReleaseEvent(self, event) -> None:  # type: ignore[override]
        if event.button() == Qt.MouseButton.LeftButton and self.rect().contains(event.pos()):
            self.clicked.emit()
        super().mouseReleaseEvent(event)


_WIDGET_ACCENT_SWATCHES = [
    "#0A84FF",  # Blue
    "#818CF8",  # Indigo
    "#38BDF8",  # Cyan
    "#2DD4BF",  # Teal
    "#FBBF24",  # Amber
    "#FB7185",  # Rose
]
_MAX_WIDGET_IMPORT_BYTES = 256 * 1024


class _CustomWidgetDialog(QDialog):
    """Create or edit a custom desktop widget with position, style, accent & live tokens."""

    def __init__(self, parent: QWidget, spec: CustomWidgetSpec | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Edit Custom Widget" if spec else "Create Custom Widget")
        self.setMinimumWidth(440)
        self.setStyleSheet(
            "QDialog { background-color: #0E121B; border: 1px solid rgba(148, 163, 184, 90); }"
        )
        self._accent = spec.accent_hex if spec else "#2DD4BF"
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(12)

        layout.addWidget(_muted("Title"))
        self._title = QLineEdit(spec.title if spec else "")
        self._title.setPlaceholderText("e.g. Focus Timer, Status, Greeting")
        self._title.setMaxLength(60)
        layout.addWidget(self._title)

        layout.addWidget(_muted("Body  (live tokens: {time}  {date}  {cpu}  {ram}  {battery}  {uptime})"))
        self._body = QPlainTextEdit(spec.body if spec else "")
        self._body.setPlaceholderText("e.g. {time} · CPU {cpu} · RAM {ram}")
        self._body.setMaximumHeight(88)
        layout.addWidget(self._body)

        pos_row = QHBoxLayout()
        pos_row.addWidget(_muted("Position"))
        self._pos = QComboBox()
        for pos in sorted(ALLOWED_WIDGET_POSITIONS):
            self._pos.addItem(pos.replace("_", " ").title(), pos)
        if spec:
            idx = self._pos.findData(spec.position)
            if idx >= 0:
                self._pos.setCurrentIndex(idx)
        else:
            idx = self._pos.findData("top_left")
            if idx >= 0:
                self._pos.setCurrentIndex(idx)
        pos_row.addWidget(self._pos, 1)
        layout.addLayout(pos_row)

        style_row = QHBoxLayout()
        style_row.addWidget(_muted("Style"))
        self._style_seg = IOSSegmentedControl(
            [(k, lbl) for k, lbl, _v in _WIDGET_OPACITY_STEPS],
            selected=_nearest_key(spec.opacity if spec else 0.85, _WIDGET_OPACITY_STEPS),
        )
        style_row.addWidget(self._style_seg, 1)
        layout.addLayout(style_row)

        acc_row = QHBoxLayout()
        acc_row.addWidget(_muted("Accent"))
        self._swatch_btns: dict[str, QPushButton] = {}
        for hex_c in _WIDGET_ACCENT_SWATCHES:
            b = QPushButton("")
            b.setFixedSize(26, 26)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(lambda _c, h=hex_c: self._select_accent(h))
            self._swatch_btns[hex_c.upper()] = b
            acc_row.addWidget(b)
        acc_row.addStretch()
        layout.addLayout(acc_row)
        self._select_accent(self._accent)

        lock_row = QHBoxLayout()
        lock_row.addWidget(_muted("Lock on desktop (click-through)"))
        lock_row.addStretch()
        self._locked = IOSToggle(bool(spec.locked) if spec else False, on_color="#14B8A6")
        lock_row.addWidget(self._locked)
        layout.addLayout(lock_row)

        btn_row = QHBoxLayout()
        btn_row.addStretch()
        btn_cancel = QPushButton("Cancel")
        btn_cancel.clicked.connect(self.reject)
        btn_save = QPushButton("Save Changes" if spec else "Create Widget")
        btn_save.setObjectName("primaryBtn")
        btn_save.clicked.connect(self._on_accept)
        btn_row.addWidget(btn_cancel)
        btn_row.addWidget(btn_save)
        layout.addLayout(btn_row)

    def _select_accent(self, hex_c: str) -> None:
        self._accent = hex_c.upper()
        for h, btn in self._swatch_btns.items():
            border = "2px solid #FFFFFF" if h == self._accent else "2px solid rgba(255,255,255,40)"
            btn.setStyleSheet(f"background-color: {h}; border: {border}; border-radius: 13px;")

    def _on_accept(self) -> None:
        if not self._title.text().strip():
            self._title.setFocus()
            return
        self.accept()

    def build_spec(self, existing: CustomWidgetSpec | None = None, *, offset_y: int = 0) -> CustomWidgetSpec:
        opacity_map = dict((k, v) for k, _lbl, v in _WIDGET_OPACITY_STEPS)
        opacity = float(opacity_map.get(self._style_seg.current_key(), 0.85))
        return CustomWidgetSpec(
            id=existing.id if existing else uuid.uuid4().hex[:8],
            title=sanitize_note_text(self._title.text().strip(), 60),
            body=sanitize_note_text(self._body.toPlainText().strip(), 400),
            enabled=existing.enabled if existing else True,
            position=str(self._pos.currentData() or "top_left"),
            opacity=opacity,
            locked=self._locked.isChecked(),
            offset_x=existing.offset_x if existing else 0,
            offset_y=existing.offset_y if existing else offset_y,
            accent_hex=self._accent,
        )


def _ios_card(*, hero: bool = False) -> tuple[QFrame, QVBoxLayout]:
    frame = QFrame()
    frame.setObjectName("iosHeroCard" if hero else "iosCard")
    layout = QVBoxLayout(frame)
    layout.setContentsMargins(20, 14, 20, 14)
    layout.setSpacing(6)
    return frame, layout


def _group_header(text: str) -> QLabel:
    lbl = QLabel(text.upper())
    lbl.setObjectName("groupHeader")
    return lbl


def _muted(text: str) -> QLabel:
    lbl = QLabel(text)
    lbl.setObjectName("mutedLabel")
    lbl.setWordWrap(True)
    return lbl


class _LockScreenWorker(QThread):
    """Applies Windows Lock Screen image off the UI thread so the app never freezes."""

    finished_result = Signal(bool, str)

    def __init__(self, image_path: str) -> None:
        super().__init__()
        self._image_path = image_path

    def run(self) -> None:
        ok, msg = set_windows_lock_screen(self._image_path)
        self.finished_result.emit(ok, msg)


class _LockPreviewWindow(QWidget):
    """Full-screen live preview mirroring the user's real wallpaper (scene or media)."""

    def __init__(self, wallpaper: WallpaperHostWindow, mode: str, scene: str, fps: int) -> None:
        super().__init__(None)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, True)
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint)
        self._wallpaper = wallpaper
        self._mode = mode
        self._image: QImage | None = wallpaper.current_frame_image()

        screen = QApplication.primaryScreen()
        if screen is not None:
            self.setGeometry(screen.geometry())

        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self._canvas: SceneCanvas | None = None
        self._img_label: QLabel | None = None
        if mode == "scene":
            self._canvas = SceneCanvas(self)
            self._canvas.set_scene(scene)
            lay.addWidget(self._canvas)
        else:
            self._img_label = QLabel(self)
            self._img_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self._img_label.setStyleSheet("background-color: #05060A;")
            lay.addWidget(self._img_label)
            if self._image is not None:
                self._show_image(self._image)
            self._had_preview = wallpaper._preview_enabled
            wallpaper.frame_updated.connect(self._show_image)
            wallpaper.set_preview_active(True)

        # Subtle Lock Screen clock & exit hint overlay
        self._clock = QLabel(self)
        self._clock.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        self._clock.setStyleSheet(
            "color: #FFFFFF; font-size: 72px; font-weight: 600; background: transparent;"
        )
        self._hint = QLabel("Esc or click to exit", self)
        self._hint.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        self._hint.setStyleSheet(
            "color: rgba(255,255,255,190); font-size: 13px; background: transparent;"
        )
        self._update_clock()

        self._timer = QTimer(self)
        self._timer.setInterval(max(16, int(1000 / max(10, min(60, fps)))))
        self._timer.timeout.connect(self._tick)
        self._timer.start()

    def _show_image(self, img: QImage) -> None:
        if self._img_label is None or img.isNull():
            return
        scaled = img.scaled(
            self.size(),
            Qt.AspectRatioMode.KeepAspectRatioByExpanding,
            Qt.TransformationMode.SmoothTransformation,
        )
        self._img_label.setPixmap(QPixmap.fromImage(scaled))

    def _update_clock(self) -> None:
        self._clock.setText(datetime.now().strftime("%H:%M"))
        self._clock.setGeometry(0, int(self.height() * 0.14), self.width(), 96)
        self._hint.setGeometry(0, self.height() - 56, self.width(), 28)

    def _tick(self) -> None:
        if self._canvas is not None:
            self._canvas.tick()
        self._update_clock()

    def resizeEvent(self, event: object) -> None:
        super().resizeEvent(event)  # type: ignore[arg-type]
        self._update_clock()

    def keyPressEvent(self, _event: object) -> None:
        self.close()

    def mousePressEvent(self, _event: object) -> None:
        self.close()

    def closeEvent(self, event: QCloseEvent) -> None:
        self._timer.stop()
        if self._img_label is not None:
            try:
                self._wallpaper.frame_updated.disconnect(self._show_image)
            except Exception:
                pass
            self._wallpaper.set_preview_active(getattr(self, "_had_preview", False))
        super().closeEvent(event)


@dataclass
class _WidgetControls:
    enabled: IOSToggle
    locked: IOSToggle
    position: QComboBox
    style_seg: IOSSegmentedControl
    note: QPlainTextEdit | None = None


class MainWindow(QMainWindow):
    """Custom desktop customizer control panel (single-decoder preview)."""

    NAV_ITEMS = [
        ("Overview", "overview"),
        ("Wallpapers", "wallpapers"),
        ("Widgets", "widgets"),
        ("Taskbar", "taskbar"),
        ("Settings", "settings"),
    ]
    VIEW_TITLES = [item[0] for item in NAV_ITEMS]

    def __init__(self, store: ConfigStore | None = None, *, enable_desktop: bool = True) -> None:
        super().__init__()
        self.setWindowTitle("Custom")
        self.resize(1080, 720)
        self.setMinimumSize(960, 640)
        self.setWindowIcon(_build_tray_icon())

        self.store = store or ConfigStore()
        self.cfg: AppConfig = self.store.load()
        self._enable_desktop = enable_desktop
        self._manual_paused = False
        self._widgets_visible = True
        self._quitting = False
        self._tray_hint_shown = False
        self._syncing = False
        self._last_badge_state: tuple[str, str] = ("", "")
        self._last_power_visual: tuple[bool, bool, str] | None = None
        self._lock_preview: _LockPreviewWindow | None = None
        self._lock_worker: _LockScreenWorker | None = None
        self._wm_taskbar_created = register_taskbar_created_message() if enable_desktop else 0

        self.wallpaper = WallpaperHostWindow(on_error=self._on_wallpaper_error)
        self.wallpaper.frame_updated.connect(self._on_host_frame_for_preview)
        self.taskbar = TaskbarController()
        self.widget_mgr = WidgetManager(on_moved=self._on_widget_moved)
        self.topbar = SmoothTopBar(
            on_wallpaper_label=lambda: (
                SCENE_LABELS.get(self.cfg.wallpaper.scene, "Custom")
                if self.cfg.wallpaper.mode == "scene"
                else (Path(self.cfg.wallpaper.media_path).name if self.cfg.wallpaper.media_path else "Media")
            ),
            on_is_paused=lambda: self._manual_paused or not self.cfg.engine_active,
        )
        self.topbar.open_panel_requested.connect(self._open_from_topbar)
        self.topbar.toggle_pause_requested.connect(self.toggle_pause)
        self.topbar.toggle_widgets_requested.connect(
            lambda: self._toggle_widgets_from_tray(not self._widgets_visible)
        )
        self.topbar.media_dropped.connect(self._apply_media_path_direct)

        self._note_save_timer = QTimer(self)
        self._note_save_timer.setSingleShot(True)
        self._note_save_timer.setInterval(300)
        self._note_save_timer.timeout.connect(self._commit_quick_note)

        self._build_ui()
        self._build_tray()
        self._register_shortcuts()
        self._sync_ui_from_config()

        self._banner_timer = QTimer(self)
        self._banner_timer.setSingleShot(True)
        self._banner_timer.timeout.connect(self._banner.hide)

        self._power_timer = QTimer(self)
        self._power_timer.setTimerType(Qt.TimerType.CoarseTimer)
        self._power_timer.setInterval(1500)
        self._power_timer.timeout.connect(self._poll_power_state)

        self._tb_dynamic_timer = QTimer(self)
        self._tb_dynamic_timer.setTimerType(Qt.TimerType.CoarseTimer)
        self._tb_dynamic_timer.setInterval(350)
        self._tb_dynamic_timer.timeout.connect(self._poll_taskbar_dynamic)
        self._sync_taskbar_dynamic_timer()

        if self._enable_desktop:
            self._apply_all_runtime()
            if self.cfg.engine_active:
                self._power_timer.start()

        if self.store.last_warning:
            self._show_banner(self.store.last_warning, level="warning")

    # ---------------- UI Construction ----------------

    def _build_ui(self) -> None:
        root = QWidget()
        root.setObjectName("rootPane")
        root_layout = QHBoxLayout(root)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        sidebar = QFrame()
        sidebar.setObjectName("sidebar")
        sidebar.setFixedWidth(264)
        sb_layout = QVBoxLayout(sidebar)
        sb_layout.setContentsMargins(16, 24, 16, 20)
        sb_layout.setSpacing(10)

        brand_row = QHBoxLayout()
        brand_row.setSpacing(12)
        brand_icon = QLabel()
        brand_icon.setFixedSize(48, 48)
        brand_icon.setPixmap(
            _build_app_logo_pixmap(96).scaled(
                48, 48, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation
            )
        )
        brand = QLabel("Custom")
        brand.setObjectName("brandTitle")
        brand.setStyleSheet("font-size: 24px; font-weight: 700; color: #F2F4F8;")
        brand_row.addWidget(brand_icon)
        brand_row.addWidget(brand)
        brand_row.addStretch()
        sb_layout.addLayout(brand_row)
        sb_layout.addSpacing(22)

        # Floating sliding active pill behind the selected sidebar button
        self._nav_pill = QFrame(sidebar)
        self._nav_pill.setObjectName("navActivePill")
        self._nav_pill.lower()
        self._nav_pill_anim = QPropertyAnimation(self._nav_pill, b"geometry", self)
        self._nav_pill_anim.setDuration(200)
        self._nav_pill_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._nav_pill_initialized = False

        self._nav_group = QButtonGroup(self)
        self._nav_group.setExclusive(True)
        for idx, (title, icon_key) in enumerate(self.NAV_ITEMS):
            btn = QPushButton(f"  {title}")
            btn.setObjectName("navBtn")
            btn.setIcon(make_nav_tile_icon(icon_key, active=(idx == 0), size=36))
            btn.setIconSize(QSize(36, 36))
            btn.setCheckable(True)
            btn.setToolTip(f"{title} (Ctrl+{idx + 1})")
            btn.setAccessibleName(f"{title} navigation")
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(lambda _checked, i=idx: self._switch_view(i))
            self._nav_group.addButton(btn, idx)
            sb_layout.addWidget(btn)

        sb_layout.addStretch()
        root_layout.addWidget(sidebar)

        pane = QWidget()
        pane_layout = QVBoxLayout(pane)
        pane_layout.setContentsMargins(28, 24, 28, 22)
        pane_layout.setSpacing(14)

        self._page_title = QLabel("Overview")
        self._page_title.setObjectName("pageTitle")
        pane_layout.addWidget(self._page_title)

        self._banner = QFrame()
        self._banner.setObjectName("banner")
        banner_layout = QHBoxLayout(self._banner)
        banner_layout.setContentsMargins(14, 10, 14, 10)
        self._banner_label = QLabel("")
        self._banner_label.setTextFormat(Qt.TextFormat.PlainText)
        self._banner_label.setWordWrap(True)
        banner_close = QPushButton("Dismiss")
        banner_close.clicked.connect(self._banner.hide)
        banner_layout.addWidget(self._banner_label, 1)
        banner_layout.addWidget(banner_close)
        self._banner.hide()
        pane_layout.addWidget(self._banner)

        self._stack = QStackedWidget()
        self._stack.addWidget(self._wrap_scroll(self._build_overview_page()))
        self._stack.addWidget(self._wrap_scroll(self._build_wallpapers_page()))
        self._stack.addWidget(self._wrap_scroll(self._build_widgets_page()))
        self._stack.addWidget(self._wrap_scroll(self._build_taskbar_page()))
        self._stack.addWidget(self._wrap_scroll(self._build_settings_page()))
        pane_layout.addWidget(self._stack, 1)

        root_layout.addWidget(pane, 1)
        self.setCentralWidget(root)
        self._switch_view(0)

    def _wrap_scroll(self, content: QWidget) -> QScrollArea:
        content.setObjectName("pageContainer")
        content.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, False)
        area = QScrollArea()
        area.setWidgetResizable(True)
        area.viewport().setAutoFillBackground(False)
        area.setWidget(content)
        return area

    def _build_overview_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 8, 0)
        layout.setSpacing(16)

        hero, hl = _ios_card(hero=True)
        hl.setContentsMargins(20, 18, 22, 18)
        hero_row = QHBoxLayout()
        hero_row.setSpacing(20)

        self._ov_thumb_frame = _ClickableFrame()
        self._ov_thumb_frame.setFixedSize(208, 117)
        self._ov_thumb_frame.setStyleSheet(
            "background-color: #090D18; border: 1px solid rgba(129, 140, 248, 115); border-radius: 10px;"
        )
        self._ov_thumb_frame.setToolTip("Open Wallpapers")
        self._ov_thumb_frame.clicked.connect(lambda: self._switch_view(1))
        thumb_l = QVBoxLayout(self._ov_thumb_frame)
        thumb_l.setContentsMargins(2, 2, 2, 2)
        self._ov_thumb_label = QLabel()
        self._ov_thumb_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._ov_thumb_label.setStyleSheet("border: none; border-radius: 8px;")
        self._ov_thumb_label.setPixmap(render_scene_pixmap(self.cfg.wallpaper.scene, 204, 113))
        thumb_l.addWidget(self._ov_thumb_label)
        hero_row.addWidget(self._ov_thumb_frame)

        hero_right = QVBoxLayout()
        hero_right.setSpacing(8)
        hero_right.addStretch(1)
        h_title = QLabel("Custom")
        h_title.setStyleSheet("font-size: 24px; font-weight: 700; color: #F5F7FA; letter-spacing: -0.4px;")
        self._hero_subtitle = QLabel("")
        self._hero_subtitle.setObjectName("rowSubtitle")
        self._hero_subtitle.hide()
        hero_right.addWidget(h_title)
        hero_right.addWidget(self._hero_subtitle)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(10)
        self._btn_pause = QPushButton("Pause")
        self._btn_pause.setCursor(Qt.CursorShape.PointingHandCursor)
        self._btn_pause.clicked.connect(self.toggle_pause)
        self._btn_universal = QPushButton("Deactivate")
        self._btn_universal.setObjectName("powerOffBtn")
        self._btn_universal.setCursor(Qt.CursorShape.PointingHandCursor)
        self._btn_universal.clicked.connect(lambda: self.set_engine_active(not self.cfg.engine_active))
        btn_row.addWidget(self._btn_pause)
        btn_row.addWidget(self._btn_universal)
        btn_row.addStretch()
        hero_right.addLayout(btn_row)
        hero_right.addStretch(1)
        hero_row.addLayout(hero_right, 1)
        hl.addLayout(hero_row)
        layout.addWidget(hero)

        # Equal-width 3-column interactive bento metric tiles
        metrics_row = QHBoxLayout()
        metrics_row.setSpacing(14)

        self._lbl_wp_state = QLabel("—")
        self._lbl_wp_state.setStyleSheet("font-size: 19px; font-weight: 700; color: #A5B4FC;")
        self._lbl_fps_state = QLabel("—")
        self._lbl_fps_state.setStyleSheet("font-size: 19px; font-weight: 700; color: #67E8F9;")
        self._lbl_power_state = QLabel("—")
        self._lbl_power_state.setStyleSheet("font-size: 19px; font-weight: 700; color: #6EE7B7;")

        def _make_metric_tile(
            caption: str,
            value_label: QLabel,
            accent: str,
            icon_bg: str,
            icon_fg: str,
            vector_name: str,
            target_tab: int,
        ) -> _ClickableFrame:
            tile = _ClickableFrame()
            tile.setObjectName("metricTile")
            tile.setProperty("accent", accent)
            tile.setMinimumHeight(92)
            tile.clicked.connect(lambda: self._switch_view(target_tab))
            tl = QVBoxLayout(tile)
            tl.setContentsMargins(16, 14, 16, 14)
            tl.setSpacing(8)
            top = QHBoxLayout()
            top.setSpacing(8)
            cap = QLabel(caption)
            cap.setObjectName("groupHeader")
            top.addWidget(cap)
            top.addStretch()
            top.addWidget(make_ios_icon_badge("", icon_bg, size=26, fg_hex=icon_fg, vector_name=vector_name))
            tl.addLayout(top)
            tl.addWidget(value_label)
            return tile

        self._tile_wp = _make_metric_tile(
            "WALLPAPER", self._lbl_wp_state, "indigo", "#1E2448", "#818CF8", "wallpapers", 1
        )
        self._tile_fps = _make_metric_tile(
            "FRAME RATE", self._lbl_fps_state, "cyan", "#0E2836", "#38BDF8", "fps", 4
        )
        self._tile_power = _make_metric_tile(
            "POWER", self._lbl_power_state, "emerald", "#102C2E", "#2DD4BF", "power", 4
        )
        metrics_row.addWidget(self._tile_wp, 1)
        metrics_row.addWidget(self._tile_fps, 1)
        metrics_row.addWidget(self._tile_power, 1)
        layout.addLayout(metrics_row)

        layout.addWidget(_group_header("Modules"))
        mcard, ml = _ios_card()
        ml.setContentsMargins(0, 4, 0, 4)
        ml.setSpacing(0)
        self._ov_wp_toggle = IOSToggle(self.cfg.wallpaper.enabled, on_color="#0A84FF")
        self._ov_wp_toggle.toggled.connect(self._on_quick_toggle)
        self._ov_wg_toggle = IOSToggle(False, on_color="#14B8A6")
        self._ov_wg_toggle.toggled.connect(self._on_quick_toggle)
        self._ov_tb_toggle = IOSToggle(self.cfg.taskbar.enabled, on_color="#06B6D4")
        self._ov_tb_toggle.toggled.connect(self._on_quick_toggle)
        self._ov_topbar_toggle = IOSToggle(self.cfg.topbar.enabled, on_color="#6366F1")
        self._ov_topbar_toggle.toggled.connect(self._on_quick_toggle)

        ml.addWidget(
            make_ios_row(
                "Wallpaper",
                "",
                self._ov_wp_toggle,
                icon_badge=make_ios_icon_badge("", "#1E2448", size=34, fg_hex="#818CF8", vector_name="wallpapers"),
            )
        )
        ml.addWidget(
            make_ios_row(
                "Widgets",
                "",
                self._ov_wg_toggle,
                icon_badge=make_ios_icon_badge("", "#102C2E", size=34, fg_hex="#2DD4BF", vector_name="widgets"),
            )
        )
        ml.addWidget(
            make_ios_row(
                "Taskbar",
                "",
                self._ov_tb_toggle,
                icon_badge=make_ios_icon_badge("", "#0E2836", size=34, fg_hex="#38BDF8", vector_name="taskbar"),
            )
        )
        ml.addWidget(
            make_ios_row(
                "Top Bar",
                "",
                self._ov_topbar_toggle,
                show_separator=False,
                icon_badge=make_ios_icon_badge("", "#1A223D", size=34, fg_hex="#A5B4FC", vector_name="topbar"),
            )
        )
        layout.addWidget(mcard)

        layout.addWidget(_group_header("Profiles"))
        pcard, pl = _ios_card()
        prow = QHBoxLayout()
        self._profile_combo = QComboBox()
        self._profile_combo.setMinimumWidth(140)
        self._btn_apply_profile = QPushButton("Apply")
        self._btn_apply_profile.setObjectName("primaryBtn")
        self._btn_apply_profile.setCursor(Qt.CursorShape.PointingHandCursor)
        self._btn_apply_profile.clicked.connect(self._apply_selected_profile)
        btn_save_p = QPushButton("Save As...")
        btn_save_p.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_save_p.clicked.connect(self._save_profile_as)
        self._btn_del_profile = QPushButton("Delete")
        self._btn_del_profile.setObjectName("dangerBtn")
        self._btn_del_profile.setCursor(Qt.CursorShape.PointingHandCursor)
        self._btn_del_profile.clicked.connect(self._delete_selected_profile)
        prow.addWidget(self._profile_combo, 1)
        prow.addWidget(self._btn_apply_profile)
        prow.addWidget(btn_save_p)
        prow.addWidget(self._btn_del_profile)
        pl.addLayout(prow)
        layout.addWidget(pcard)
        layout.addStretch()
        return page

    def _build_wallpapers_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 8, 0)
        layout.setSpacing(16)

        layout.addWidget(_group_header("Preview & Select"))
        pcard_top, tpl = _ios_card()
        tpl.setContentsMargins(18, 18, 18, 18)
        split = QHBoxLayout()
        split.setSpacing(18)

        self._wp_preview_label = QLabel()
        self._wp_preview_label.setFixedSize(368, 207)
        self._wp_preview_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._wp_preview_label.setStyleSheet(
            "background-color: #090D16; border: 1px solid #303E58; border-radius: 14px;"
        )
        self._wp_preview_label.setPixmap(render_scene_pixmap(self.cfg.wallpaper.scene, 364, 203))
        split.addWidget(self._wp_preview_label)

        right_col = QVBoxLayout()
        right_col.setSpacing(10)
        right_col.addWidget(_muted("Wallpaper"))
        self._wp_scene_combo = QComboBox()
        for key, label in SCENE_LABELS.items():
            self._wp_scene_combo.addItem(label, key)
        self._wp_scene_combo.addItem("Custom (Image / GIF / Video)...", "__custom__")
        self._wp_scene_combo.currentIndexChanged.connect(self._on_scene_dropdown_changed)
        right_col.addWidget(self._wp_scene_combo)

        btn_browse = QPushButton("Browse File...")
        btn_browse.clicked.connect(self._pick_media_file)

        btn_apply_desk = QPushButton("Set Wallpaper")
        btn_apply_desk.setObjectName("primaryBtn")
        btn_apply_desk.clicked.connect(self._prompt_set_wallpaper_target)

        btn_preview = QPushButton("Live Lock Preview")
        btn_preview.setToolTip("Full-screen live preview (Esc or click to exit)")
        btn_preview.clicked.connect(self._launch_lock_preview)

        right_col.addWidget(btn_browse)
        right_col.addWidget(btn_apply_desk)
        right_col.addWidget(btn_preview)
        right_col.addStretch()
        split.addLayout(right_col, 1)
        tpl.addLayout(split)

        self._wp_media_label = _muted("")
        self._wp_media_label.setTextFormat(Qt.TextFormat.PlainText)
        self._wp_media_label.hide()
        tpl.addWidget(self._wp_media_label)
        layout.addWidget(pcard_top)

        layout.addWidget(_group_header("Options"))
        pcard, pl = _ios_card()
        pl.setSpacing(0)
        self._wp_enabled = IOSToggle(self.cfg.wallpaper.enabled, on_color="#0A84FF")
        self._wp_enabled.toggled.connect(self._on_wallpaper_changed)
        pl.addWidget(make_ios_row("Live Animation", "", self._wp_enabled))

        self._wp_fit_combo = QComboBox()
        for fm in sorted(ALLOWED_FIT_MODES):
            self._wp_fit_combo.addItem(fm.title(), fm)
        self._wp_fit_combo.currentIndexChanged.connect(self._on_wallpaper_changed)
        pl.addWidget(make_ios_row("Fit", "", self._wp_fit_combo))

        self._wp_fps_spin = QSpinBox()
        self._wp_fps_spin.setRange(10, 60)
        self._wp_fps_spin.setSuffix(" FPS")
        self._wp_fps_spin.valueChanged.connect(self._on_wallpaper_changed)
        pl.addWidget(make_ios_row("FPS Cap", "", self._wp_fps_spin))

        self._wp_muted = IOSToggle(self.cfg.wallpaper.muted, on_color="#0A84FF")
        self._wp_muted.toggled.connect(self._on_wallpaper_changed)
        pl.addWidget(make_ios_row("Mute Audio", "", self._wp_muted, show_separator=False))
        layout.addWidget(pcard)
        layout.addStretch()
        return page

    def _build_widgets_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 8, 0)
        layout.setSpacing(14)

        layout.addWidget(_group_header("Custom Widgets"))
        ccard, ccl = _ios_card()
        ccl.setContentsMargins(0, 8, 0, 4)
        ccl.setSpacing(0)
        crow_wrap = QFrame()
        crow_wrap.setObjectName("iosRow")
        crow = QHBoxLayout(crow_wrap)
        crow.setContentsMargins(16, 6, 16, 12)
        crow.setSpacing(10)
        btn_add_cw = QPushButton("+ Create Widget")
        btn_add_cw.setObjectName("primaryBtn")
        btn_add_cw.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_add_cw.clicked.connect(self._add_custom_widget)
        btn_import_cw = QPushButton("Import...")
        btn_import_cw.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_import_cw.setToolTip("Import a custom widget or widget pack (.json)")
        btn_import_cw.clicked.connect(self._import_custom_widgets)
        self._btn_export_all_cw = QPushButton("Export All...")
        self._btn_export_all_cw.setCursor(Qt.CursorShape.PointingHandCursor)
        self._btn_export_all_cw.setToolTip("Export all custom widgets to a shareable .json file")
        self._btn_export_all_cw.clicked.connect(self._export_all_custom_widgets)
        crow.addWidget(btn_add_cw)
        crow.addWidget(btn_import_cw)
        crow.addWidget(self._btn_export_all_cw)
        crow.addStretch()
        ccl.addWidget(crow_wrap)
        self._custom_widgets_container = QVBoxLayout()
        self._custom_widgets_container.setContentsMargins(0, 0, 0, 0)
        self._custom_widgets_container.setSpacing(0)
        ccl.addLayout(self._custom_widgets_container)
        layout.addWidget(ccard)

        layout.addWidget(_group_header("Configure Widget"))
        picker_row = QHBoxLayout()
        self._widget_picker = QComboBox()
        self._widget_stack = QStackedWidget()
        self._widget_controls: dict[str, _WidgetControls] = {}

        for wid, (title, _desc) in WIDGET_META.items():
            self._widget_picker.addItem(title, wid)
            card, cl = _ios_card()
            cl.setSpacing(0)

            toggle = IOSToggle(on_color="#14B8A6")
            toggle.setAccessibleName(f"Enable {title} widget")
            toggle.toggled.connect(lambda _c, k=wid: self._on_widget_changed(k))
            cl.addWidget(
                make_ios_row(
                    title,
                    "",
                    toggle,
                    icon_badge=make_ios_icon_badge("", "#102C2E", size=34, fg_hex="#2DD4BF", vector_name=wid),
                )
            )

            lock_toggle = IOSToggle(on_color="#14B8A6")
            lock_toggle.setAccessibleName(f"Lock {title}")
            lock_toggle.toggled.connect(lambda _c, k=wid: self._on_widget_changed(k))
            cl.addWidget(make_ios_row("Lock", "", lock_toggle))

            pos_combo = QComboBox()
            for pos in sorted(ALLOWED_WIDGET_POSITIONS):
                pos_combo.addItem(pos.replace("_", " ").title(), pos)
            pos_combo.currentIndexChanged.connect(lambda _i, k=wid: self._on_widget_changed(k, reset_offset=True))
            cl.addWidget(make_ios_row("Position", "", pos_combo))

            style_seg = IOSSegmentedControl([(k, lbl) for k, lbl, _v in _WIDGET_OPACITY_STEPS])
            style_seg.changed.connect(lambda _k, key=wid: self._on_widget_changed(key))
            cl.addWidget(make_ios_row("Style", "", style_seg, show_separator=False))

            note_edit: QPlainTextEdit | None = None
            if wid == "quick_note":
                note_edit = QPlainTextEdit()
                note_edit.setMaximumHeight(68)
                note_edit.setPlaceholderText("Write a note...")
                note_edit.setAccessibleName("Quick Note text")
                note_edit.textChanged.connect(self._schedule_quick_note_save)
                cl.addWidget(note_edit)

            self._widget_controls[wid] = _WidgetControls(
                enabled=toggle,
                locked=lock_toggle,
                position=pos_combo,
                style_seg=style_seg,
                note=note_edit,
            )
            self._widget_stack.addWidget(card)

        self._widget_picker.currentIndexChanged.connect(self._widget_stack.setCurrentIndex)
        picker_row.addWidget(self._widget_picker, 1)
        layout.addLayout(picker_row)
        layout.addWidget(self._widget_stack)
        layout.addStretch()
        return page

    def _build_taskbar_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 8, 0)
        layout.setSpacing(16)

        layout.addWidget(_group_header("Taskbar"))
        card, cl = _ios_card()
        cl.setSpacing(10)

        self._tb_enabled = IOSToggle(self.cfg.taskbar.enabled, on_color="#0A84FF")
        self._tb_enabled.setAccessibleName("Enable taskbar styling")
        self._tb_enabled.toggled.connect(self._on_taskbar_changed)
        cl.setSpacing(0)
        cl.addWidget(
            make_ios_row(
                "Enabled",
                "",
                self._tb_enabled,
                icon_badge=make_ios_icon_badge("", "#0E2836", size=34, fg_hex="#38BDF8", vector_name="taskbar"),
            )
        )

        self._tb_seg = IOSSegmentedControl(
            [(m, m.title()) for m in ["default", "transparent", "clear", "blur", "acrylic", "tint"]],
            selected=self.cfg.taskbar.mode,
        )
        self._tb_seg.changed.connect(self._on_taskbar_mode_clicked)
        seg_row = QFrame()
        seg_row.setObjectName("iosRow")
        seg_rl = QVBoxLayout(seg_row)
        seg_rl.setContentsMargins(16, 12, 16, 12)
        seg_rl.addWidget(self._tb_seg)
        cl.addWidget(seg_row)

        swatch_holder = QWidget()
        swatch_row = QHBoxLayout(swatch_holder)
        swatch_row.setContentsMargins(0, 0, 0, 0)
        swatch_row.setSpacing(8)
        self._swatch_buttons: dict[str, QPushButton] = {}
        for hex_c in _TASKBAR_PALETTE:
            sw = QPushButton("")
            sw.setFixedSize(28, 28)
            sw.setCursor(Qt.CursorShape.PointingHandCursor)
            sw.setToolTip(hex_c)
            sw.clicked.connect(lambda _c, h=hex_c: self._set_taskbar_swatch(h))
            self._swatch_buttons[hex_c.upper()] = sw
            swatch_row.addWidget(sw)
        cl.addWidget(make_ios_row("Swatches", "", swatch_holder))

        self._tb_strength_seg = IOSSegmentedControl([(k, lbl) for k, lbl, _v in _TASKBAR_ALPHA_STEPS])
        self._tb_strength_seg.changed.connect(self._on_taskbar_strength_changed)
        cl.addWidget(make_ios_row("Strength", "", self._tb_strength_seg))

        self._tb_color_btn = QPushButton("Tint Color")
        self._tb_color_btn.clicked.connect(self._pick_taskbar_color)
        cl.addWidget(make_ios_row("Color", "", self._tb_color_btn, show_separator=True))

        act_frame = QFrame()
        act_frame.setObjectName("iosRowLast")
        act_row = QHBoxLayout(act_frame)
        act_row.setContentsMargins(16, 12, 16, 12)
        btn_restore = QPushButton("Restore Default")
        btn_restore.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_restore.clicked.connect(self._restore_taskbar_now)
        act_row.addWidget(btn_restore)
        act_row.addStretch()
        cl.addWidget(act_frame)

        self._tb_status_label = _muted("")
        self._tb_status_label.hide()
        cl.addWidget(self._tb_status_label)
        layout.addWidget(card)

        # ---- Dynamic Rules (TranslucentTB) ----
        layout.addWidget(_group_header("Dynamic Rules (TranslucentTB)"))
        dcard, dl = _ios_card()
        dl.setSpacing(0)

        self._tb_dyn_toggle = IOSToggle(self.cfg.taskbar.dynamic_enabled, on_color="#06B6D4")
        self._tb_dyn_toggle.setAccessibleName("Enable dynamic taskbar rules")
        self._tb_dyn_toggle.toggled.connect(self._on_taskbar_dynamic_changed)
        self._tb_dyn_badge = QLabel("Desktop")
        self._tb_dyn_badge.setStyleSheet(
            "background-color: rgba(6, 182, 212, 34); color: #67E8F9; "
            "border: 1px solid rgba(56, 189, 248, 95); border-radius: 9px; "
            "padding: 2px 10px; font-size: 11px; font-weight: 600;"
        )
        dyn_wrap = QWidget()
        dyn_ctrl_l = QHBoxLayout(dyn_wrap)
        dyn_ctrl_l.setContentsMargins(0, 0, 0, 0)
        dyn_ctrl_l.setSpacing(10)
        dyn_ctrl_l.addWidget(self._tb_dyn_badge)
        dyn_ctrl_l.addWidget(self._tb_dyn_toggle)
        dl.addWidget(make_ios_row("Dynamic Mode", "", dyn_wrap))

        def _tb_mode_combo(items: list[tuple[str, str]], current: str) -> QComboBox:
            cb = QComboBox()
            for key, label in items:
                cb.addItem(label, key)
            idx = cb.findData(current)
            if idx >= 0:
                cb.setCurrentIndex(idx)
            cb.currentIndexChanged.connect(lambda _i: self._on_taskbar_dynamic_changed())
            return cb

        _style_choices = [
            ("transparent", "Transparent"),
            ("clear", "Clear"),
            ("blur", "Blur"),
            ("acrylic", "Acrylic"),
            ("tint", "Tint (Solid)"),
            ("default", "Default"),
        ]
        self._tb_rule_desktop = _tb_mode_combo(_style_choices, self.cfg.taskbar.desktop_mode)
        self._tb_rule_window = _tb_mode_combo(_style_choices, self.cfg.taskbar.window_mode)
        self._tb_rule_maximized = _tb_mode_combo(_style_choices, self.cfg.taskbar.maximized_mode)
        self._tb_rule_fullscreen = _tb_mode_combo(
            [
                ("hide", "Vanish (Hide)"),
                ("transparent", "Transparent"),
                ("clear", "Clear"),
                ("blur", "Blur"),
                ("default", "Default"),
            ],
            self.cfg.taskbar.fullscreen_action,
        )
        dl.addWidget(make_ios_row("On Desktop", "", self._tb_rule_desktop))
        dl.addWidget(make_ios_row("Window Open", "", self._tb_rule_window))
        dl.addWidget(make_ios_row("Maximized", "", self._tb_rule_maximized))
        dl.addWidget(make_ios_row("Fullscreen / Video", "", self._tb_rule_fullscreen))

        self._tb_hover_toggle = IOSToggle(self.cfg.taskbar.show_on_hover, on_color="#06B6D4")
        self._tb_hover_toggle.toggled.connect(self._on_taskbar_dynamic_changed)
        dl.addWidget(
            make_ios_row("Reveal on Bottom Edge", "", self._tb_hover_toggle, show_separator=False)
        )
        layout.addWidget(dcard)

        # ---- Smooth Floating Top Bar ----
        layout.addWidget(_group_header("Smooth Floating Top Bar"))
        smcard, sml = _ios_card()
        sml.setSpacing(0)
        self._tb_smooth_toggle = IOSToggle(self.cfg.topbar.enabled, on_color="#6366F1")
        self._tb_smooth_toggle.toggled.connect(self._on_topbar_from_taskbar_changed)
        sml.addWidget(
            make_ios_row(
                "Floating Top Bar",
                "",
                self._tb_smooth_toggle,
                icon_badge=make_ios_icon_badge("", "#1A223D", size=34, fg_hex="#A5B4FC", vector_name="topbar"),
            )
        )
        self._tb_smooth_mode = IOSSegmentedControl(
            [("always", "Always"), ("auto_hide", "Auto-Hide"), ("overlap", "Overlap")],
            selected=self.cfg.topbar.mode,
        )
        self._tb_smooth_mode.changed.connect(lambda _k: self._on_topbar_from_taskbar_changed())
        sml.addWidget(make_ios_row("Visibility", "", self._tb_smooth_mode))
        self._tb_smooth_metrics = IOSToggle(self.cfg.topbar.show_metrics, on_color="#6366F1")
        self._tb_smooth_metrics.toggled.connect(self._on_topbar_from_taskbar_changed)
        sml.addWidget(
            make_ios_row("Show CPU / RAM", "", self._tb_smooth_metrics, show_separator=False)
        )
        layout.addWidget(smcard)

        layout.addStretch()
        return page

    def _build_settings_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 8, 0)
        layout.setSpacing(16)

        layout.addWidget(_group_header("Performance"))
        pcard, pl = _ios_card()
        pl.setSpacing(0)
        self._st_fullscreen = IOSToggle(self.cfg.settings.pause_on_fullscreen, on_color="#0A84FF")
        self._st_battery = IOSToggle(self.cfg.settings.pause_on_battery, on_color="#0A84FF")
        self._st_saver = IOSToggle(self.cfg.settings.pause_on_battery_saver, on_color="#0A84FF")
        self._st_restore = IOSToggle(self.cfg.settings.restore_taskbar_on_exit, on_color="#0A84FF")
        for t in (self._st_fullscreen, self._st_battery, self._st_saver, self._st_restore):
            t.toggled.connect(self._on_settings_changed)

        pl.addWidget(make_ios_row("Pause on Fullscreen", "", self._st_fullscreen))
        pl.addWidget(make_ios_row("Pause on Battery", "", self._st_battery))
        pl.addWidget(make_ios_row("Pause on Battery Saver", "", self._st_saver))
        pl.addWidget(make_ios_row("Restore Taskbar on Exit", "", self._st_restore))

        self._st_fps_spin = QSpinBox()
        self._st_fps_spin.setRange(10, 60)
        self._st_fps_spin.setSuffix(" FPS")
        self._st_fps_spin.valueChanged.connect(self._on_settings_changed)
        pl.addWidget(make_ios_row("Global FPS Cap", "", self._st_fps_spin))

        self._st_idle_toggle = IOSToggle(self.cfg.settings.idle_screensaver, on_color="#0A84FF")
        self._st_idle_toggle.toggled.connect(self._on_settings_changed)
        pl.addWidget(make_ios_row("Idle Live Screensaver", "", self._st_idle_toggle))

        self._st_idle_spin = QSpinBox()
        self._st_idle_spin.setRange(1, 60)
        self._st_idle_spin.setSuffix(" min")
        self._st_idle_spin.valueChanged.connect(self._on_settings_changed)
        pl.addWidget(make_ios_row("Idle Delay", "", self._st_idle_spin, show_separator=False))
        layout.addWidget(pcard)

        layout.addWidget(_group_header("Floating Top Bar"))
        tcard, tl = _ios_card()
        tl.setSpacing(0)
        self._st_topbar_enabled = IOSToggle(self.cfg.topbar.enabled, on_color="#6366F1")
        self._st_topbar_enabled.toggled.connect(self._on_topbar_settings_changed)
        tl.addWidget(make_ios_row("Floating Top Bar", "", self._st_topbar_enabled))

        self._st_topbar_mode = IOSSegmentedControl(
            [("always", "Always"), ("auto_hide", "Auto-Hide"), ("overlap", "Overlap")],
            selected=self.cfg.topbar.mode,
        )
        self._st_topbar_mode.changed.connect(lambda _k: self._on_topbar_settings_changed())
        tl.addWidget(make_ios_row("Visibility", "", self._st_topbar_mode))

        self._st_topbar_metrics = IOSToggle(self.cfg.topbar.show_metrics, on_color="#6366F1")
        self._st_topbar_metrics.toggled.connect(self._on_topbar_settings_changed)
        tl.addWidget(make_ios_row("Show CPU / RAM", "", self._st_topbar_metrics, show_separator=False))
        layout.addWidget(tcard)

        layout.addWidget(_group_header("Data"))
        dcard, dl = _ios_card()
        drow = QHBoxLayout()
        btn_open_dir = QPushButton("Open Data Folder")
        btn_open_dir.clicked.connect(self._open_data_dir)
        btn_reattach = QPushButton("Refresh Desktop")
        btn_reattach.clicked.connect(self._reattach_desktop)
        drow.addWidget(btn_open_dir)
        drow.addWidget(btn_reattach)
        drow.addStretch()
        dl.addLayout(drow)
        layout.addWidget(dcard)
        layout.addStretch()
        return page

    def _build_tray(self) -> None:
        self._tray = QSystemTrayIcon(_build_tray_icon(), self)
        self._tray.setToolTip("Custom")
        menu = QMenu()

        self._act_universal = QAction("Deactivate Custom", self)
        self._act_universal.triggered.connect(lambda: self.set_engine_active(not self.cfg.engine_active))
        menu.addAction(self._act_universal)

        self._act_pause = QAction("Pause", self)
        self._act_pause.triggered.connect(self.toggle_pause)
        menu.addAction(self._act_pause)

        self._tray_profiles_menu = menu.addMenu("Profiles")
        self._act_widgets = QAction("Show Widgets", self)
        self._act_widgets.setCheckable(True)
        self._act_widgets.setChecked(True)
        self._act_widgets.triggered.connect(self._toggle_widgets_from_tray)
        menu.addAction(self._act_widgets)

        act_restore = QAction("Restore Taskbar", self)
        act_restore.triggered.connect(self._restore_taskbar_now)
        menu.addAction(act_restore)
        menu.addSeparator()

        act_open = QAction("Open Custom", self)
        act_open.triggered.connect(self._show_window)
        menu.addAction(act_open)

        act_quit = QAction("Quit", self)
        act_quit.triggered.connect(self.safe_quit)
        menu.addAction(act_quit)

        self._tray.setContextMenu(menu)
        self._tray.activated.connect(self._on_tray_activated)
        if self._enable_desktop and QSystemTrayIcon.isSystemTrayAvailable():
            self._tray.show()

    def _register_shortcuts(self) -> None:
        for i in range(5):
            QShortcut(QKeySequence(f"Ctrl+{i + 1}"), self).activated.connect(
                lambda idx=i: self._switch_view(idx)
            )
        QShortcut(QKeySequence("Ctrl+P"), self).activated.connect(self.toggle_pause)
        QShortcut(QKeySequence("Ctrl+Q"), self).activated.connect(self.safe_quit)

    # ---------------- Single-Decoder Preview ----------------

    def _sync_preview_mirror_state(self) -> None:
        visible_wp = (
            self.isVisible()
            and not self.isMinimized()
            and self._stack.currentIndex() in (0, 1)
        )
        self.wallpaper.set_preview_active(visible_wp)
        if visible_wp:
            self._update_static_preview_if_scene()

    def _on_host_frame_for_preview(self, img: QImage) -> None:
        if (
            self._stack.currentIndex() not in (0, 1)
            or not self.isVisible()
            or self.isMinimized()
            or img.isNull()
        ):
            return
        if self._stack.currentIndex() == 1:
            scaled = img.scaled(
                364,
                203,
                Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                Qt.TransformationMode.FastTransformation,
            )
            self._wp_preview_label.setPixmap(QPixmap.fromImage(scaled))
        if hasattr(self, "_ov_thumb_label"):
            thumb = img.scaled(
                204,
                113,
                Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                Qt.TransformationMode.FastTransformation,
            )
            self._ov_thumb_label.setPixmap(QPixmap.fromImage(thumb))

    def _update_static_preview_if_scene(self) -> None:
        if self.cfg.wallpaper.mode == "media" and self.cfg.wallpaper.media_path:
            img = self.wallpaper.current_frame_image()
            if img is not None:
                self._on_host_frame_for_preview(img)
                return
            name = Path(self.cfg.wallpaper.media_path).name
            self._wp_preview_label.setPixmap(self._render_media_placeholder(name, 364, 203))
            if hasattr(self, "_ov_thumb_label"):
                self._ov_thumb_label.setPixmap(self._render_media_placeholder(name, 204, 113))
            return
        self._wp_preview_label.setPixmap(
            render_scene_pixmap(self.cfg.wallpaper.scene, 364, 203)
        )
        if hasattr(self, "_ov_thumb_label"):
            self._ov_thumb_label.setPixmap(
                render_scene_pixmap(self.cfg.wallpaper.scene, 204, 113)
            )

    @staticmethod
    def _render_media_placeholder(name: str, width: int, height: int) -> QPixmap:
        pm = QPixmap(width, height)
        grad = QLinearGradient(0, 0, width, height)
        grad.setColorAt(0.0, QColor("#0B132B"))
        grad.setColorAt(0.55, QColor("#0F1D3A"))
        grad.setColorAt(1.0, QColor("#1A1740"))
        p = QPainter(pm)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.fillRect(0, 0, width, height, grad)
        compact = width <= 220
        cx, cy = width // 2, (height // 2 - 4) if compact else (height // 2 - 10)
        rad = 19 if compact else 26
        p.setPen(QPen(QColor(129, 140, 248, 165), 1.6))
        p.setBrush(QColor(10, 132, 255, 58))
        p.drawEllipse(cx - rad, cy - rad, rad * 2, rad * 2)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#F0F6FF"))
        tri_s = 6 if compact else 8
        tri = QPolygonF([
            QPointF(cx - tri_s * 0.65, cy - tri_s),
            QPointF(cx - tri_s * 0.65, cy + tri_s),
            QPointF(cx + tri_s * 1.05, cy),
        ])
        p.drawPolygon(tri)
        if not compact:
            p.setPen(QColor("#CBD5E1"))
            f = p.font()
            f.setPointSize(9)
            p.setFont(f)
            short = name if len(name) <= 34 else f"{name[:31]}..."
            p.drawText(QRectF(16, cy + rad + 10, width - 32, 22), Qt.AlignmentFlag.AlignCenter, short)
        p.end()
        return pm

    def _on_wallpaper_error(self, msg: str) -> None:
        self._show_banner(msg, level="error")

    # ---------------- Wallpaper & Lock Screen Actions ----------------

    def _move_nav_pill(self, index: int, *, animate: bool = True) -> None:
        btn = self._nav_group.button(index)
        if btn is None or not hasattr(self, "_nav_pill"):
            return
        target = btn.geometry()
        if target.isEmpty():
            return
        self._nav_pill.lower()
        self._nav_pill_anim.stop()
        if animate and self._nav_pill_initialized and self.isVisible():
            self._nav_pill_anim.setStartValue(self._nav_pill.geometry())
            self._nav_pill_anim.setEndValue(target)
            self._nav_pill_anim.start()
        else:
            self._nav_pill.setGeometry(target)
            self._nav_pill_initialized = True

    def _switch_view(self, index: int, *, animate_pill: bool = True) -> None:
        self._stack.setCurrentIndex(index)
        self._page_title.setText(self.VIEW_TITLES[index])
        for i, (_title, icon_key) in enumerate(self.NAV_ITEMS):
            btn = self._nav_group.button(i)
            if btn is not None:
                btn.setChecked(i == index)
                btn.setIcon(make_nav_tile_icon(icon_key, active=(i == index), size=36))
        self._move_nav_pill(index, animate=animate_pill and self._nav_pill_initialized)
        self._sync_preview_mirror_state()

    def showEvent(self, event: object) -> None:
        super().showEvent(event)  # type: ignore[arg-type]
        QTimer.singleShot(0, lambda: self._move_nav_pill(self._stack.currentIndex(), animate=False))

    def resizeEvent(self, event: object) -> None:
        super().resizeEvent(event)  # type: ignore[arg-type]
        self._move_nav_pill(self._stack.currentIndex(), animate=False)

    def _remember_original_wallpaper(self) -> None:
        if not IS_WINDOWS or self.cfg.original_wallpaper:
            return
        current = get_windows_wallpaper()
        if current and str(self.store.data_dir).lower() not in current.lower():
            self.cfg.original_wallpaper = current
            self.store.save(self.cfg)

    def _restore_original_wallpaper(self) -> None:
        if IS_WINDOWS and self.cfg.original_wallpaper and Path(self.cfg.original_wallpaper).exists():
            set_windows_wallpaper(self.cfg.original_wallpaper)

    def _on_scene_dropdown_changed(self) -> None:
        if self._syncing:
            return
        scene_key = str(self._wp_scene_combo.currentData())
        if scene_key == "__custom__":
            self._pick_media_file()
            return
        self._select_scene_and_apply(scene_key)

    def _select_scene_and_apply(self, scene_key: str) -> None:
        self.cfg.wallpaper.mode = "scene"
        self.cfg.wallpaper.scene = scene_key
        self.cfg.wallpaper.enabled = True
        self.store.save(self.cfg)
        self._sync_ui_from_config()
        if not self.cfg.engine_active:
            self._show_banner("Custom is off — click Activate to apply.", level="info")
            return
        if self._enable_desktop:
            self._apply_to_windows_desktop(silent_banner=True)

    def _prompt_set_wallpaper_target(self) -> None:
        dlg = QDialog(self)
        dlg.setWindowTitle("Set Wallpaper")
        dlg.setModal(True)
        dlg.setFixedWidth(360)
        dlg.setStyleSheet("QDialog { background-color: #111318; border: 1px solid #253248; }")
        lay = QVBoxLayout(dlg)
        lay.setContentsMargins(20, 20, 20, 18)
        lay.setSpacing(10)

        title = QLabel("Where should this wallpaper apply?")
        title.setStyleSheet("font-size: 15px; font-weight: 600; color: #F2F4F8;")
        lay.addWidget(title)

        choice: dict[str, str | None] = {"target": None}

        def _pick(target: str) -> None:
            choice["target"] = target
            dlg.accept()

        b_desk = QPushButton("Desktop Only")
        b_desk.setObjectName("primaryBtn")
        b_desk.clicked.connect(lambda: _pick("desktop"))
        b_lock = QPushButton("Lock Screen Only")
        b_lock.clicked.connect(lambda: _pick("lock"))
        b_both = QPushButton("Both (Desktop & Lock Screen)")
        b_both.clicked.connect(lambda: _pick("both"))
        b_cancel = QPushButton("Cancel")
        b_cancel.clicked.connect(dlg.reject)

        lay.addWidget(b_desk)
        lay.addWidget(b_lock)
        lay.addWidget(b_both)
        lay.addWidget(b_cancel)

        if dlg.exec() == QDialog.DialogCode.Accepted and choice["target"]:
            self._apply_wallpaper_target(choice["target"])

    def _apply_wallpaper_target(self, target: str) -> None:
        desk_ok = True
        if target in ("desktop", "both"):
            desk_ok = self._apply_to_windows_desktop(silent_banner=True)
        if target in ("lock", "both"):
            self._export_lock_screen_only()
        elif target == "desktop" and desk_ok:
            self._show_banner("Desktop wallpaper set.", level="success")

    def _capture_lock_screen_image(self) -> Path:
        lock_dir = self.store.data_dir / "lockscreen"
        lock_dir.mkdir(parents=True, exist_ok=True)
        if self.cfg.wallpaper.mode == "media" and self.cfg.wallpaper.media_path:
            path = validate_media_path(self.cfg.wallpaper.media_path, require_exists=True)
            kind = classify_media_kind(path)
            if kind == "image":
                return path
            img = self.wallpaper.current_frame_image()
            if img is not None and not img.isNull():
                out_path = lock_dir / f"{kind}_frame.png"
                if img.save(str(out_path), "PNG"):
                    return out_path
            raise ValidationError(
                "No video/GIF frame decoded yet. Let the wallpaper play for a second and try again."
            )
        out_path = lock_dir / f"{self.cfg.wallpaper.scene}.png"
        _px, _py, pw, ph = get_primary_monitor_physical_rect()
        export_scene_png(self.cfg.wallpaper.scene, out_path, width=pw, height=ph)
        return out_path

    def _export_lock_screen_only(self) -> None:
        if self._lock_worker is not None and self._lock_worker.isRunning():
            return
        try:
            img_path = self._capture_lock_screen_image()
        except Exception as exc:
            self._show_banner(str(exc), level="error")
            return
        self._show_banner("Updating Lock Screen...", level="info")
        worker = _LockScreenWorker(str(img_path))
        worker.finished_result.connect(self._on_lock_screen_done)
        worker.finished.connect(worker.deleteLater)
        self._lock_worker = worker
        worker.start()

    def _on_lock_screen_done(self, ok: bool, msg: str) -> None:
        self._lock_worker = None
        self._show_banner(msg, level="success" if ok else "error")

    def _apply_to_windows_desktop(self, *, silent_banner: bool = False) -> bool:
        if not self.cfg.engine_active:
            self.set_engine_active(True)

        self.cfg.wallpaper.enabled = True
        self.store.save(self.cfg)
        self._remember_original_wallpaper()

        if self.cfg.wallpaper.mode == "media" and self.cfg.wallpaper.media_path:
            try:
                path = validate_media_path(self.cfg.wallpaper.media_path, require_exists=True)
                kind = classify_media_kind(path)
                if kind in ("image", "gif"):
                    set_windows_wallpaper(str(path))
                if self._enable_desktop:
                    err = self.wallpaper.apply_config(
                        self.cfg.wallpaper, self.cfg.settings.global_fps_cap
                    )
                    if err:
                        self._show_banner(err, level="error")
                        return False
                self._sync_ui_from_config()
                if not silent_banner:
                    self._show_banner("Desktop wallpaper set.", level="success")
                return True
            except ValidationError as exc:
                self._show_banner(str(exc), level="error")
                return False

        out_path = self.store.data_dir / "wallpapers" / f"{self.cfg.wallpaper.scene}.png"
        try:
            _px, _py, pw, ph = get_primary_monitor_physical_rect()
            export_scene_png(self.cfg.wallpaper.scene, out_path, width=pw, height=ph)
            set_windows_wallpaper(str(out_path))
            if self._enable_desktop:
                self.wallpaper.apply_config(self.cfg.wallpaper, self.cfg.settings.global_fps_cap)
            self._sync_ui_from_config()
            if not silent_banner:
                self._show_banner("Desktop wallpaper set.", level="success")
            return True
        except Exception as exc:
            self._show_banner(f"Wallpaper error: {exc}", level="error")
            return False

    def _launch_lock_preview(self) -> None:
        if self._lock_preview is not None:
            self._lock_preview.close()
        eff_fps = min(self.cfg.wallpaper.fps_cap, self.cfg.settings.global_fps_cap)
        prev = _LockPreviewWindow(
            self.wallpaper, self.cfg.wallpaper.mode, self.cfg.wallpaper.scene, eff_fps
        )
        prev.destroyed.connect(lambda: setattr(self, "_lock_preview", None))
        prev.showFullScreen()
        self._lock_preview = prev

    # ---------------- Custom Widgets ----------------

    def _rebuild_custom_widget_rows(self) -> None:
        while self._custom_widgets_container.count():
            item = self._custom_widgets_container.takeAt(0)
            w = item.widget()
            if w is not None:
                w.hide()
                w.setParent(None)
                w.deleteLater()
        if hasattr(self, "_btn_export_all_cw"):
            self._btn_export_all_cw.setEnabled(bool(self.cfg.custom_widgets))
        if not self.cfg.custom_widgets:
            empty_frame = QFrame()
            empty_frame.setObjectName("iosRowLast")
            empty_l = QHBoxLayout(empty_frame)
            empty_l.setContentsMargins(16, 10, 16, 12)
            hint = QLabel("No custom widgets yet — create one or import a .json widget file.")
            hint.setObjectName("mutedLabel")
            empty_l.addWidget(hint)
            empty_l.addStretch()
            self._custom_widgets_container.addWidget(empty_frame)
            return

        total = len(self.cfg.custom_widgets)
        for idx, spec in enumerate(self.cfg.custom_widgets):
            row_frame = QFrame()
            row_frame.setObjectName("iosRowLast" if idx == total - 1 else "iosRow")
            rl = QHBoxLayout(row_frame)
            rl.setContentsMargins(16, 10, 16, 10)
            rl.setSpacing(10)

            dot = QLabel()
            dot.setFixedSize(10, 10)
            dot.setStyleSheet(
                f"background-color: {spec.accent_hex}; border-radius: 5px; border: none;"
            )
            toggle = IOSToggle(spec.enabled, on_color=spec.accent_hex)
            toggle.setAccessibleName(f"Enable {spec.title}")
            toggle.toggled.connect(lambda c, sid=spec.id: self._toggle_custom_widget(sid, c))

            preview = spec.body.replace("\n", " ").strip()
            if len(preview) > 42:
                preview = f"{preview[:39]}..."
            lbl = QLabel(f"{spec.title} — {preview}" if preview else spec.title)
            lbl.setTextFormat(Qt.TextFormat.PlainText)
            lbl.setObjectName("rowTitle")

            btn_edit = QPushButton("Edit")
            btn_edit.setCursor(Qt.CursorShape.PointingHandCursor)
            btn_edit.clicked.connect(lambda _c, sid=spec.id: self._edit_custom_widget(sid))
            btn_exp = QPushButton("Export")
            btn_exp.setCursor(Qt.CursorShape.PointingHandCursor)
            btn_exp.clicked.connect(lambda _c, sid=spec.id: self._export_single_custom_widget(sid))
            btn_del = QPushButton("Delete")
            btn_del.setObjectName("dangerBtn")
            btn_del.setCursor(Qt.CursorShape.PointingHandCursor)
            btn_del.clicked.connect(lambda _c, sid=spec.id: self._delete_custom_widget(sid))

            rl.addWidget(dot)
            rl.addWidget(toggle)
            rl.addWidget(lbl, 1)
            rl.addWidget(btn_edit)
            rl.addWidget(btn_exp)
            rl.addWidget(btn_del)
            self._custom_widgets_container.addWidget(row_frame)

    def _add_custom_widget(self) -> None:
        if len(self.cfg.custom_widgets) >= MAX_CUSTOM_WIDGETS:
            self._show_banner(f"Maximum of {MAX_CUSTOM_WIDGETS} custom widgets reached.", level="warning")
            return
        dlg = _CustomWidgetDialog(self)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        spec = dlg.build_spec(offset_y=len(self.cfg.custom_widgets) * 28)
        self.cfg.custom_widgets.append(spec)
        self._widgets_visible = True
        self.store.save(self.cfg)
        self._sync_ui_from_config()
        if self._enable_desktop and self.cfg.engine_active:
            self.widget_mgr.apply_all(
                self.cfg.widgets,
                self.cfg.custom_widgets,
                poll_ms=self.cfg.settings.metrics_poll_ms,
                global_visible=True,
            )
            self._show_banner(f"Created widget '{spec.title}'.", level="success")
        elif not self.cfg.engine_active:
            self._show_banner("Saved — click Activate to show on desktop.", level="info")

    def _edit_custom_widget(self, sid: str) -> None:
        idx = next((i for i, cw in enumerate(self.cfg.custom_widgets) if cw.id == sid), -1)
        if idx < 0:
            return
        target = self.cfg.custom_widgets[idx]
        dlg = _CustomWidgetDialog(self, spec=target)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        self.cfg.custom_widgets[idx] = dlg.build_spec(existing=target)
        self.store.save(self.cfg)
        self._sync_ui_from_config()
        if self._enable_desktop and self.cfg.engine_active:
            self.widget_mgr.apply_all(
                self.cfg.widgets,
                self.cfg.custom_widgets,
                poll_ms=self.cfg.settings.metrics_poll_ms,
                global_visible=self._widgets_visible,
            )
            self._show_banner(f"Updated widget '{self.cfg.custom_widgets[idx].title}'.", level="success")

    def _export_single_custom_widget(self, sid: str) -> None:
        target = next((cw for cw in self.cfg.custom_widgets if cw.id == sid), None)
        if target is None:
            return
        safe_stem = "".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in target.title).strip("_") or "widget"
        path_str, _ = QFileDialog.getSaveFileName(
            self, "Export Widget", str(Path.home() / f"{safe_stem}.json"), "JSON Widget (*.json)"
        )
        if not path_str:
            return
        target_path = Path(path_str)
        if is_reparse_or_symlink(target_path):
            self._show_banner("Refusing to write to a symlink.", level="error")
            return
        try:
            atomic_write_json(target_path, custom_widget_to_export_dict(target))
            self._show_banner(f"Exported '{target.title}' to {target_path.name}.", level="success")
        except OSError as exc:
            self._show_banner(f"Export failed: {exc}", level="error")

    def _export_all_custom_widgets(self) -> None:
        if not self.cfg.custom_widgets:
            self._show_banner("No custom widgets to export.", level="info")
            return
        path_str, _ = QFileDialog.getSaveFileName(
            self, "Export All Widgets", str(Path.home() / "custom-widgets.json"), "JSON Widget Pack (*.json)"
        )
        if not path_str:
            return
        target_path = Path(path_str)
        if is_reparse_or_symlink(target_path):
            self._show_banner("Refusing to write to a symlink.", level="error")
            return
        try:
            atomic_write_json(target_path, custom_widgets_pack_dict(self.cfg.custom_widgets))
            self._show_banner(
                f"Exported {len(self.cfg.custom_widgets)} widget(s) to {target_path.name}.",
                level="success",
            )
        except OSError as exc:
            self._show_banner(f"Export failed: {exc}", level="error")

    def _import_custom_widgets(self) -> None:
        remaining = MAX_CUSTOM_WIDGETS - len(self.cfg.custom_widgets)
        if remaining <= 0:
            self._show_banner(f"Maximum of {MAX_CUSTOM_WIDGETS} custom widgets reached.", level="warning")
            return
        path_str, _ = QFileDialog.getOpenFileName(
            self, "Import Widget or Pack", str(Path.home()), "JSON Widget (*.json)"
        )
        if not path_str:
            return
        src = Path(path_str)
        if is_reparse_or_symlink(src):
            self._show_banner("Blocked unsafe linked widget file.", level="error")
            return
        try:
            if src.stat().st_size > _MAX_WIDGET_IMPORT_BYTES:
                self._show_banner("Widget file exceeds 256 KB safety limit.", level="error")
                return
            data = json.loads(src.read_text(encoding="utf-8"))
            imported = parse_imported_widgets(data, new_id_fn=lambda: uuid.uuid4().hex[:8])
        except (OSError, json.JSONDecodeError, ValidationError) as exc:
            self._show_banner(f"Import failed: {exc}", level="error")
            return

        to_add = imported[:remaining]
        for i, spec in enumerate(to_add):
            spec.offset_y = (len(self.cfg.custom_widgets) + i) * 28
        self.cfg.custom_widgets.extend(to_add)
        self._widgets_visible = True
        self.store.save(self.cfg)
        self._sync_ui_from_config()
        if self._enable_desktop and self.cfg.engine_active:
            self.widget_mgr.apply_all(
                self.cfg.widgets,
                self.cfg.custom_widgets,
                poll_ms=self.cfg.settings.metrics_poll_ms,
                global_visible=True,
            )
        suffix = f" ({len(imported) - len(to_add)} skipped at limit)" if len(imported) > len(to_add) else ""
        self._show_banner(f"Imported {len(to_add)} widget(s){suffix}.", level="success")

    def _toggle_custom_widget(self, sid: str, enabled: bool) -> None:
        for spec in self.cfg.custom_widgets:
            if spec.id == sid:
                spec.enabled = enabled
                break
        if enabled:
            self._widgets_visible = True
        self.store.save(self.cfg)
        self._sync_ui_from_config()
        if self._enable_desktop and self.cfg.engine_active:
            self.widget_mgr.apply_all(
                self.cfg.widgets,
                self.cfg.custom_widgets,
                poll_ms=self.cfg.settings.metrics_poll_ms,
                global_visible=self._widgets_visible,
            )

    def _delete_custom_widget(self, sid: str) -> None:
        self.cfg.custom_widgets = [cw for cw in self.cfg.custom_widgets if cw.id != sid]
        self.store.save(self.cfg)
        self._sync_ui_from_config()
        if self._enable_desktop and self.cfg.engine_active:
            self.widget_mgr.apply_all(
                self.cfg.widgets,
                self.cfg.custom_widgets,
                poll_ms=self.cfg.settings.metrics_poll_ms,
                global_visible=self._widgets_visible,
            )

    # ---------------- Power & State Sync ----------------

    def _any_widget_enabled(self) -> bool:
        return any(w.enabled for w in self.cfg.widgets.values()) or any(
            cw.enabled for cw in self.cfg.custom_widgets
        )

    def set_engine_active(self, active: bool) -> None:
        if self._syncing:
            return
        self.cfg.engine_active = bool(active)
        if active:
            self._manual_paused = False
        self.store.save(self.cfg)
        self._sync_ui_from_config()

        if self._enable_desktop:
            if active:
                self._apply_all_runtime()
                self._power_timer.start()
            else:
                self._power_timer.stop()
                self.wallpaper.set_paused(True)
                self.wallpaper.hide()
                self.widget_mgr.set_paused(True)
                self.widget_mgr.set_global_visible(False, self.cfg.widgets, self.cfg.custom_widgets)
                self.taskbar.restore()
                self._restore_original_wallpaper()
                self._tb_status_label.setText("Default")

        self._update_engine_visuals(snapshot=PowerSnapshot(manual_paused=self._manual_paused))
        if not active:
            self._show_banner("Off — desktop restored.", level="info")
        elif self._banner.isVisible() and "off" in self._banner_label.text().lower():
            self._banner.hide()

    def _update_engine_visuals(self, *, snapshot: PowerSnapshot | None = None) -> None:
        if not self.cfg.engine_active:
            visual_key = (False, False, "off")
            if visual_key != self._last_power_visual:
                self._last_power_visual = visual_key
                self._btn_universal.setText("Activate")
                self._btn_universal.setObjectName("powerOnBtn")
                self._btn_universal.style().unpolish(self._btn_universal)
                self._btn_universal.style().polish(self._btn_universal)
                self._btn_pause.setText("Pause")
                self._btn_pause.setEnabled(False)
                self._act_universal.setText("Activate Custom")
                self._hero_subtitle.setText("Off")
                self._hero_subtitle.setStyleSheet("color: #6B768A; font-size: 12px; font-weight: 600;")
                self._hero_subtitle.show()
                self._lbl_wp_state.setText("Off")
                self._lbl_fps_state.setText("—")
                self._lbl_power_state.setText("—")
                self._update_status_badges("Off", "off")
            return

        snap = snapshot or query_power_snapshot(manual_paused=self._manual_paused)
        decision = evaluate_pause_state(snap, self.cfg.settings)
        visual_key = (True, decision.paused, decision.label)
        if visual_key != self._last_power_visual:
            self._last_power_visual = visual_key
            self._btn_universal.setText("Deactivate")
            self._btn_universal.setObjectName("powerOffBtn")
            self._btn_universal.style().unpolish(self._btn_universal)
            self._btn_universal.style().polish(self._btn_universal)
            self._btn_pause.setEnabled(True)
            self._act_universal.setText("Deactivate Custom")
            if decision.paused:
                self._hero_subtitle.setText(decision.label)
                self._hero_subtitle.setStyleSheet("color: #F5A524; font-size: 12px; font-weight: 600;")
                self._hero_subtitle.show()
            else:
                self._hero_subtitle.setText("")
                self._hero_subtitle.hide()
            self._update_status_badges(
                decision.label if decision.paused else "Active",
                "paused" if decision.paused else "active",
            )

        self._lbl_wp_state.setText(
            SCENE_LABELS.get(self.cfg.wallpaper.scene, "Custom")
            if self.cfg.wallpaper.mode == "scene"
            else "Media"
        )
        self._lbl_fps_state.setText(
            f"{min(self.cfg.wallpaper.fps_cap, self.cfg.settings.global_fps_cap)} FPS"
        )
        self._lbl_power_state.setText(
            "Saver" if snap.battery_saver else ("Battery" if snap.on_battery else "Plugged In")
        )
        if hasattr(self, "_tile_power"):
            low_or_paused = snap.battery_saver or snap.on_battery or decision.paused
            new_accent = "amber" if low_or_paused else "emerald"
            if self._tile_power.property("accent") != new_accent:
                self._tile_power.setProperty("accent", new_accent)
                self._tile_power.style().unpolish(self._tile_power)
                self._tile_power.style().polish(self._tile_power)
                self._lbl_power_state.setStyleSheet(
                    f"font-size: 19px; font-weight: 700; color: {'#FCD34D' if low_or_paused else '#6EE7B7'};"
                )

    def _update_swatch_borders(self) -> None:
        selected = self.cfg.taskbar.color_hex.upper()
        for hex_c, btn in self._swatch_buttons.items():
            border = "2px solid #FFFFFF" if hex_c == selected else "2px solid #3A3A44"
            btn.setStyleSheet(
                f"background-color: {hex_c}; border: {border}; border-radius: 14px;"
            )

    def _sync_ui_from_config(self) -> None:
        self._syncing = True
        try:
            any_w = self._any_widget_enabled()
            self._ov_wp_toggle.setChecked(self.cfg.wallpaper.enabled)
            self._ov_wg_toggle.setChecked(self._widgets_visible and any_w)
            self._act_widgets.setChecked(self._widgets_visible and any_w)
            self._ov_tb_toggle.setChecked(self.cfg.taskbar.enabled)
            if hasattr(self, "_ov_topbar_toggle"):
                self._ov_topbar_toggle.setChecked(self.cfg.topbar.enabled)
            if hasattr(self, "_st_topbar_enabled"):
                self._st_topbar_enabled.setChecked(self.cfg.topbar.enabled)
                self._st_topbar_mode.set_current(self.cfg.topbar.mode)
                self._st_topbar_metrics.setChecked(self.cfg.topbar.show_metrics)
            if hasattr(self, "_tb_smooth_toggle"):
                self._tb_smooth_toggle.setChecked(self.cfg.topbar.enabled)
                self._tb_smooth_mode.set_current(self.cfg.topbar.mode)
                self._tb_smooth_metrics.setChecked(self.cfg.topbar.show_metrics)
            if hasattr(self, "_tb_dyn_toggle"):
                self._tb_dyn_toggle.setChecked(self.cfg.taskbar.dynamic_enabled)
                self._tb_hover_toggle.setChecked(self.cfg.taskbar.show_on_hover)
                for combo, val in (
                    (self._tb_rule_desktop, self.cfg.taskbar.desktop_mode),
                    (self._tb_rule_window, self.cfg.taskbar.window_mode),
                    (self._tb_rule_maximized, self.cfg.taskbar.maximized_mode),
                    (self._tb_rule_fullscreen, self.cfg.taskbar.fullscreen_action),
                ):
                    idx = combo.findData(val)
                    if idx >= 0:
                        combo.setCurrentIndex(idx)
            self._sync_taskbar_dynamic_timer()

            self._refresh_profile_lists()

            self._wp_enabled.setChecked(self.cfg.wallpaper.enabled)
            if self.cfg.wallpaper.mode == "media" and self.cfg.wallpaper.media_path:
                c_idx = self._wp_scene_combo.findData("__custom__")
                self._wp_scene_combo.setCurrentIndex(max(0, c_idx))
                self._wp_media_label.setText(Path(self.cfg.wallpaper.media_path).name)
                self._wp_media_label.show()
            else:
                s_idx = self._wp_scene_combo.findData(self.cfg.wallpaper.scene)
                self._wp_scene_combo.setCurrentIndex(max(0, s_idx))
                self._wp_media_label.hide()
            self._update_static_preview_if_scene()

            f_idx = self._wp_fit_combo.findData(self.cfg.wallpaper.fit)
            self._wp_fit_combo.setCurrentIndex(max(0, f_idx))
            self._wp_fps_spin.setValue(self.cfg.wallpaper.fps_cap)
            self._wp_muted.setChecked(self.cfg.wallpaper.muted)

            for i, (wid, (title, _desc)) in enumerate(WIDGET_META.items()):
                wc = self.cfg.widgets.get(wid, WidgetConfig())
                self._widget_picker.setItemText(i, f"● {title}" if wc.enabled else title)
                ctrls = self._widget_controls[wid]
                ctrls.enabled.setChecked(wc.enabled)
                ctrls.locked.setChecked(wc.locked)
                ctrls.position.setCurrentIndex(max(0, ctrls.position.findData(wc.position)))
                ctrls.style_seg.set_current(_nearest_key(wc.opacity, _WIDGET_OPACITY_STEPS))
                if ctrls.note is not None:
                    ctrls.note.blockSignals(True)
                    ctrls.note.setPlainText(wc.note_text)
                    ctrls.note.blockSignals(False)

            self._tb_enabled.setChecked(self.cfg.taskbar.enabled)
            self._tb_seg.set_current(self.cfg.taskbar.mode)
            self._tb_strength_seg.set_current(_nearest_key(self.cfg.taskbar.alpha, _TASKBAR_ALPHA_STEPS))
            self._tb_color_btn.setText(self.cfg.taskbar.color_hex)
            self._tb_color_btn.setIcon(_color_swatch_icon(self.cfg.taskbar.color_hex))
            self._update_swatch_borders()
            color_enabled = self.cfg.taskbar.enabled and self.cfg.taskbar.mode not in ("default", "transparent")
            self._tb_strength_seg.setEnabled(color_enabled)
            self._tb_color_btn.setEnabled(color_enabled)

            self._st_fullscreen.setChecked(self.cfg.settings.pause_on_fullscreen)
            self._st_battery.setChecked(self.cfg.settings.pause_on_battery)
            self._st_saver.setChecked(self.cfg.settings.pause_on_battery_saver)
            self._st_restore.setChecked(self.cfg.settings.restore_taskbar_on_exit)
            self._st_fps_spin.setValue(self.cfg.settings.global_fps_cap)
            self._st_idle_toggle.setChecked(self.cfg.settings.idle_screensaver)
            self._st_idle_spin.setValue(self.cfg.settings.idle_minutes)
            self._rebuild_custom_widget_rows()
            self._update_engine_visuals()
        finally:
            self._syncing = False

    def _refresh_profile_lists(self) -> None:
        profiles = self.store.list_profiles()
        self._profile_combo.blockSignals(True)
        self._profile_combo.clear()
        self._profile_combo.addItems(profiles)
        if self.cfg.active_profile in profiles:
            self._profile_combo.setCurrentText(self.cfg.active_profile)
        self._profile_combo.blockSignals(False)

        has_profiles = bool(profiles)
        self._btn_apply_profile.setEnabled(has_profiles)
        self._btn_del_profile.setEnabled(has_profiles)

        self._tray_profiles_menu.clear()
        if not profiles:
            empty_act = QAction("(Empty)", self)
            empty_act.setEnabled(False)
            self._tray_profiles_menu.addAction(empty_act)
        else:
            for name in profiles:
                act = QAction(name, self)
                act.triggered.connect(lambda _c, n=name: self._apply_profile_by_name(n))
                self._tray_profiles_menu.addAction(act)

    def _apply_all_runtime(self, *, force_reattach: bool = False) -> None:
        if not self.cfg.engine_active:
            self.wallpaper.set_paused(True)
            self.wallpaper.hide()
            self.widget_mgr.set_paused(True)
            self.widget_mgr.set_global_visible(False, self.cfg.widgets, self.cfg.custom_widgets)
            self.topbar.apply_config(self.cfg.topbar, engine_active=False)
            self.taskbar.restore()
            self._update_engine_visuals()
            return

        if force_reattach and self.cfg.wallpaper.enabled and self.cfg.wallpaper.use_workerw:
            self.wallpaper.reattach_desktop(force=True, show=True)
        err = self.wallpaper.apply_config(self.cfg.wallpaper, self.cfg.settings.global_fps_cap)
        if err:
            self._show_banner(err, level="error")
        self.widget_mgr.apply_all(
            self.cfg.widgets,
            self.cfg.custom_widgets,
            poll_ms=self.cfg.settings.metrics_poll_ms,
            global_visible=self._widgets_visible,
        )
        self.topbar.apply_config(self.cfg.topbar, engine_active=self.cfg.engine_active)
        tb_res = self.taskbar.apply(self.cfg.taskbar)
        is_default = not self.cfg.taskbar.enabled or self.cfg.taskbar.mode == "default"
        self._tb_status_label.setText("Default" if is_default else tb_res.message)
        self._poll_power_state()

    def _on_explorer_restarted(self) -> None:
        if self._quitting or not self._enable_desktop or not self.cfg.engine_active:
            return
        self._apply_all_runtime(force_reattach=True)

    def _update_status_badges(self, text: str, state: str) -> None:
        if (text, state) == self._last_badge_state:
            return
        self._last_badge_state = (text, state)
        self._tray.setToolTip(f"Custom — {text}")

    def _show_banner(self, message: str, *, level: str = "warning") -> None:
        self._banner_label.setText(message)
        self._banner.setProperty("level", level)
        self._banner.style().unpolish(self._banner)
        self._banner.style().polish(self._banner)
        self._banner.show()
        self._banner_timer.start(4500 if level == "error" else 2500)

    def _poll_power_state(self) -> None:
        if not self.cfg.engine_active:
            self._update_engine_visuals(snapshot=PowerSnapshot(manual_paused=self._manual_paused))
            return
        snap = query_power_snapshot(manual_paused=self._manual_paused)
        decision = evaluate_pause_state(snap, self.cfg.settings)
        self.wallpaper.set_paused(decision.paused)
        self.widget_mgr.set_paused(decision.paused)
        btn_text = "Resume" if self._manual_paused else "Pause"
        if self._btn_pause.text() != btn_text:
            self._btn_pause.setText(btn_text)
            self._act_pause.setText(btn_text)
        if self.isVisible():
            self._update_engine_visuals(snapshot=snap)
        if (
            self.cfg.settings.idle_screensaver
            and not decision.paused
            and self._lock_preview is None
            and get_idle_seconds() >= self.cfg.settings.idle_minutes * 60
        ):
            self._launch_lock_preview()

    def toggle_pause(self) -> None:
        if not self.cfg.engine_active:
            self.set_engine_active(True)
            return
        self._manual_paused = not self._manual_paused
        self._poll_power_state()
        if not self._manual_paused:
            snap = query_power_snapshot(manual_paused=False)
            dec = evaluate_pause_state(snap, self.cfg.settings)
            if dec.paused:
                self._show_banner(f"Still paused: {dec.label}", level="info")

    def _on_quick_toggle(self) -> None:
        if self._syncing:
            return
        self.cfg.wallpaper.enabled = self._ov_wp_toggle.isChecked()
        want_widgets = self._ov_wg_toggle.isChecked()
        self._widgets_visible = want_widgets
        if want_widgets and not self._any_widget_enabled():
            self.cfg.widgets.setdefault("clock", WidgetConfig()).enabled = True
        want_tb = self._ov_tb_toggle.isChecked()
        self.cfg.taskbar.enabled = want_tb
        if want_tb and self.cfg.taskbar.mode == "default":
            self.cfg.taskbar.mode = "acrylic"
        if hasattr(self, "_ov_topbar_toggle"):
            self.cfg.topbar.enabled = self._ov_topbar_toggle.isChecked()
        self.store.save(self.cfg)
        self._sync_ui_from_config()
        if not self.cfg.engine_active:
            self._show_banner("Custom is off — click Activate to apply.", level="info")
            return
        if self._enable_desktop:
            self._apply_all_runtime()

    def _on_topbar_settings_changed(self) -> None:
        if self._syncing:
            return
        self.cfg.topbar.enabled = self._st_topbar_enabled.isChecked()
        self.cfg.topbar.mode = self._st_topbar_mode.current_key()
        self.cfg.topbar.show_metrics = self._st_topbar_metrics.isChecked()
        self.store.save(self.cfg)
        self._sync_ui_from_config()
        if self._enable_desktop:
            self.topbar.apply_config(self.cfg.topbar, engine_active=self.cfg.engine_active)

    def _open_from_topbar(self, tab_index: int) -> None:
        self._switch_view(tab_index)
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def _apply_media_path_direct(self, path_str: str) -> None:
        self.cfg.wallpaper.media_path = path_str
        self.cfg.wallpaper.mode = "media"
        self.cfg.wallpaper.enabled = True
        self.store.save(self.cfg)
        self._sync_ui_from_config()
        if self._enable_desktop and self.cfg.engine_active:
            err = self.wallpaper.apply_config(self.cfg.wallpaper, self.cfg.settings.global_fps_cap)
            if err:
                self._show_banner(err, level="error")
            else:
                self._show_banner(f"Set wallpaper: {Path(path_str).name}", level="success")

    def _on_wallpaper_changed(self) -> None:
        if self._syncing:
            return
        self.cfg.wallpaper.enabled = self._wp_enabled.isChecked()
        self.cfg.wallpaper.fit = str(self._wp_fit_combo.currentData())
        self.cfg.wallpaper.fps_cap = self._wp_fps_spin.value()
        self.cfg.wallpaper.muted = self._wp_muted.isChecked()
        self.store.save(self.cfg)
        self._sync_ui_from_config()
        if self._enable_desktop and self.cfg.engine_active:
            err = self.wallpaper.apply_config(self.cfg.wallpaper, self.cfg.settings.global_fps_cap)
            if err:
                self._show_banner(err, level="error")

    def _pick_media_file(self) -> None:
        if HAS_MULTIMEDIA:
            file_filter = "Media Files (*.mp4 *.webm *.wmv *.mkv *.mov *.avi *.gif *.png *.jpg *.jpeg *.bmp *.webp)"
        else:
            file_filter = "Images & GIFs (*.gif *.png *.jpg *.jpeg *.bmp *.webp)"
        file_path, _ = QFileDialog.getOpenFileName(
            self, "Choose Wallpaper", str(Path.home()), file_filter
        )
        if not file_path:
            self._sync_ui_from_config()
            return
        try:
            resolved = validate_media_path(file_path, require_exists=True)
        except ValidationError as exc:
            self._sync_ui_from_config()
            self._show_banner(str(exc), level="error")
            return

        prev_mode, prev_path = self.cfg.wallpaper.mode, self.cfg.wallpaper.media_path
        self.cfg.wallpaper.media_path = str(resolved)
        self.cfg.wallpaper.mode = "media"
        self.cfg.wallpaper.enabled = True
        if not self.cfg.engine_active:
            self.store.save(self.cfg)
            self._sync_ui_from_config()
            self._show_banner("Custom is off — click Activate to play.", level="info")
            return
        if self._enable_desktop:
            err = self.wallpaper.apply_config(self.cfg.wallpaper, self.cfg.settings.global_fps_cap)
            if err:
                self.cfg.wallpaper.mode, self.cfg.wallpaper.media_path = prev_mode, prev_path
                self._sync_ui_from_config()
                self._show_banner(err, level="error")
                return
            if classify_media_kind(resolved) in ("image", "gif"):
                self._remember_original_wallpaper()
                set_windows_wallpaper(str(resolved))
        self.store.save(self.cfg)
        self._sync_ui_from_config()

    def _schedule_quick_note_save(self) -> None:
        if self._syncing:
            return
        self._note_save_timer.start()

    def _commit_quick_note(self) -> None:
        self._on_widget_changed("quick_note")

    def _on_widget_changed(self, widget_id: str, *, reset_offset: bool = False) -> None:
        if self._syncing:
            return
        ctrls = self._widget_controls[widget_id]
        wc = self.cfg.widgets.setdefault(widget_id, WidgetConfig())
        wc.enabled = ctrls.enabled.isChecked()
        if wc.enabled:
            self._widgets_visible = True
        wc.locked = ctrls.locked.isChecked()
        wc.position = str(ctrls.position.currentData())
        if reset_offset:
            wc.offset_x = 0
            wc.offset_y = 0
        style_key = ctrls.style_seg.current_key()
        wc.opacity = next((v for k, _l, v in _WIDGET_OPACITY_STEPS if k == style_key), 0.85)
        if ctrls.note is not None:
            wc.note_text = sanitize_note_text(ctrls.note.toPlainText())
        self.store.save(self.cfg)
        self._syncing = True
        try:
            any_w = self._any_widget_enabled()
            self._ov_wg_toggle.setChecked(self._widgets_visible and any_w)
            self._act_widgets.setChecked(self._widgets_visible and any_w)
            for i, (wid, (title, _desc)) in enumerate(WIDGET_META.items()):
                w_cfg = self.cfg.widgets.get(wid, WidgetConfig())
                self._widget_picker.setItemText(i, f"● {title}" if w_cfg.enabled else title)
        finally:
            self._syncing = False
        if self._enable_desktop and self.cfg.engine_active:
            self.widget_mgr.apply_all(
                self.cfg.widgets,
                self.cfg.custom_widgets,
                poll_ms=self.cfg.settings.metrics_poll_ms,
                global_visible=self._widgets_visible,
            )

    def _on_widget_moved(self, widget_id: str, dx: int, dy: int) -> None:
        if widget_id.startswith("custom:"):
            cid = widget_id.split(":", 1)[1]
            for spec in self.cfg.custom_widgets:
                if spec.id == cid:
                    spec.offset_x = dx
                    spec.offset_y = dy
                    break
        else:
            wc = self.cfg.widgets.setdefault(widget_id, WidgetConfig())
            wc.offset_x = dx
            wc.offset_y = dy
        self.store.save(self.cfg)

    def _on_topbar_from_taskbar_changed(self) -> None:
        if self._syncing:
            return
        self.cfg.topbar.enabled = self._tb_smooth_toggle.isChecked()
        self.cfg.topbar.mode = self._tb_smooth_mode.current_key()
        self.cfg.topbar.show_metrics = self._tb_smooth_metrics.isChecked()
        self.store.save(self.cfg)
        self._sync_ui_from_config()
        if self._enable_desktop:
            self.topbar.apply_config(self.cfg.topbar, engine_active=self.cfg.engine_active)

    def _sync_taskbar_dynamic_timer(self) -> None:
        if not hasattr(self, "_tb_dynamic_timer"):
            return
        want = self.cfg.engine_active and self.cfg.taskbar.enabled and self.cfg.taskbar.dynamic_enabled
        if want and not self._quitting:
            if not self._tb_dynamic_timer.isActive():
                self._tb_dynamic_timer.start()
        else:
            self._tb_dynamic_timer.stop()

    def _on_taskbar_dynamic_changed(self) -> None:
        if self._syncing:
            return
        self.cfg.taskbar.dynamic_enabled = self._tb_dyn_toggle.isChecked()
        if self.cfg.taskbar.dynamic_enabled and not self.cfg.taskbar.enabled:
            self.cfg.taskbar.enabled = True
        self.cfg.taskbar.desktop_mode = str(self._tb_rule_desktop.currentData() or "transparent")
        self.cfg.taskbar.window_mode = str(self._tb_rule_window.currentData() or "tint")
        self.cfg.taskbar.maximized_mode = str(self._tb_rule_maximized.currentData() or "acrylic")
        self.cfg.taskbar.fullscreen_action = str(self._tb_rule_fullscreen.currentData() or "hide")
        self.cfg.taskbar.show_on_hover = self._tb_hover_toggle.isChecked()
        self.store.save(self.cfg)
        self._sync_ui_from_config()
        if self._enable_desktop and self.cfg.engine_active:
            ctx = query_taskbar_context()
            self.taskbar.apply_context(self.cfg.taskbar, ctx, force=True)
            if hasattr(self, "_tb_dyn_badge"):
                self._tb_dyn_badge.setText(ctx.title())

    def _poll_taskbar_dynamic(self) -> None:
        if not self._enable_desktop or not self.cfg.engine_active or not self.cfg.taskbar.dynamic_enabled:
            return
        ctx = query_taskbar_context()
        cursor_bottom = False
        if ctx == "fullscreen" and self.cfg.taskbar.fullscreen_action == "hide" and self.cfg.taskbar.show_on_hover:
            screen = QApplication.primaryScreen()
            if screen is not None:
                from PySide6.QtGui import QCursor

                cursor_bottom = QCursor.pos().y() >= screen.geometry().bottom() - 4
        res = self.taskbar.apply_context(self.cfg.taskbar, ctx, cursor_at_bottom=cursor_bottom)
        if hasattr(self, "_tb_dyn_badge") and self.isVisible():
            label = {"desktop": "Desktop", "window": "Window Open", "maximized": "Maximized", "fullscreen": "Fullscreen"}.get(ctx, ctx.title())
            self._tb_dyn_badge.setText(label)
        self._tb_status_label.setText(res.message)

    def _on_taskbar_mode_clicked(self, mode: str) -> None:
        if mode in ALLOWED_TASKBAR_MODES:
            self.cfg.taskbar.mode = mode
            self.cfg.taskbar.enabled = mode != "default"
            self.store.save(self.cfg)
            self._sync_ui_from_config()
            if self._enable_desktop and self.cfg.engine_active:
                self._apply_taskbar_now()

    def _on_taskbar_strength_changed(self, key: str) -> None:
        if self._syncing:
            return
        self.cfg.taskbar.alpha = next((v for k, _l, v in _TASKBAR_ALPHA_STEPS if k == key), 160)
        self.store.save(self.cfg)
        if self._enable_desktop and self.cfg.engine_active and self.cfg.taskbar.enabled:
            self._apply_taskbar_now()

    def _on_taskbar_changed(self) -> None:
        if self._syncing:
            return
        enabled = self._tb_enabled.isChecked()
        self.cfg.taskbar.enabled = enabled
        if enabled and self.cfg.taskbar.mode == "default":
            self.cfg.taskbar.mode = "acrylic"
        self.store.save(self.cfg)
        self._sync_ui_from_config()
        if self._enable_desktop and self.cfg.engine_active:
            self._apply_taskbar_now()

    def _set_taskbar_swatch(self, hex_color: str) -> None:
        self.cfg.taskbar.color_hex = hex_color.upper()
        self.cfg.taskbar.enabled = True
        if self.cfg.taskbar.mode in ("default", "transparent"):
            self.cfg.taskbar.mode = "acrylic"
        self.store.save(self.cfg)
        self._sync_ui_from_config()
        if self._enable_desktop and self.cfg.engine_active:
            self._apply_taskbar_now()

    def _pick_taskbar_color(self) -> None:
        color = QColorDialog.getColor(QColor(self.cfg.taskbar.color_hex), self, "Taskbar Color")
        if color.isValid():
            self._set_taskbar_swatch(color.name().upper())

    def _apply_taskbar_now(self) -> None:
        if not self.cfg.engine_active:
            self._show_banner("Custom is off — click Activate to apply.", level="info")
            return
        res = self.taskbar.apply(self.cfg.taskbar)
        is_default = not self.cfg.taskbar.enabled or self.cfg.taskbar.mode == "default"
        self._tb_status_label.setText("Default" if is_default else res.message)
        if not res.ok and IS_WINDOWS:
            self._show_banner(res.message, level="warning")

    def _restore_taskbar_now(self) -> None:
        self.taskbar.restore()
        self.cfg.taskbar.enabled = False
        self.cfg.taskbar.mode = "default"
        self.store.save(self.cfg)
        self._sync_ui_from_config()
        self._tb_status_label.setText("Default")

    def _on_settings_changed(self) -> None:
        if self._syncing:
            return
        self.cfg.settings.pause_on_fullscreen = self._st_fullscreen.isChecked()
        self.cfg.settings.pause_on_battery = self._st_battery.isChecked()
        self.cfg.settings.pause_on_battery_saver = self._st_saver.isChecked()
        self.cfg.settings.restore_taskbar_on_exit = self._st_restore.isChecked()
        self.cfg.settings.global_fps_cap = self._st_fps_spin.value()
        self.cfg.settings.idle_screensaver = self._st_idle_toggle.isChecked()
        self.cfg.settings.idle_minutes = self._st_idle_spin.value()
        self.store.save(self.cfg)
        self._lbl_fps_state.setText(
            f"{min(self.cfg.wallpaper.fps_cap, self.cfg.settings.global_fps_cap)} FPS"
        )
        if self._enable_desktop and self.cfg.engine_active:
            self.wallpaper.apply_config(self.cfg.wallpaper, self.cfg.settings.global_fps_cap)
            self._poll_power_state()

    def _apply_selected_profile(self) -> None:
        name = self._profile_combo.currentText()
        if name:
            self._apply_profile_by_name(name)

    def _apply_profile_by_name(self, name: str) -> None:
        try:
            loaded = self.store.load_profile(name)
        except ValidationError as exc:
            self._show_banner(str(exc), level="error")
            return
        prev_orig = self.cfg.original_wallpaper
        self.cfg = loaded
        if prev_orig and not self.cfg.original_wallpaper:
            self.cfg.original_wallpaper = prev_orig
        self._widgets_visible = True
        self.store.save(self.cfg)
        self._sync_ui_from_config()
        if self._enable_desktop:
            self._apply_all_runtime()
            if self.cfg.engine_active:
                self._power_timer.start()
            else:
                self._power_timer.stop()

    def _save_profile_as(self) -> None:
        raw, ok = QInputDialog.getText(self, "Save Profile", "Name:")
        if not ok or not raw.strip():
            return
        try:
            name = validate_profile_name(raw)
            self.store.save_profile(name, self.cfg)
            self.cfg.active_profile = name
            self.store.save(self.cfg)
            self._refresh_profile_lists()
        except ValidationError as exc:
            self._show_banner(str(exc), level="error")

    def _delete_selected_profile(self) -> None:
        name = self._profile_combo.currentText()
        if not name:
            return
        reply = QMessageBox.question(
            self,
            "Delete Profile",
            f"Delete '{name}'?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if reply != QMessageBox.StandardButton.Yes:
            return
        try:
            self.store.delete_profile(name)
            if self.cfg.active_profile == name:
                remaining = self.store.list_profiles()
                self.cfg.active_profile = remaining[0] if remaining else ""
                self.store.save(self.cfg)
            self._refresh_profile_lists()
        except ValidationError as exc:
            self._show_banner(str(exc), level="error")

    def _open_data_dir(self) -> None:
        self.store.data_dir.mkdir(parents=True, exist_ok=True)
        if not self.store.data_dir.is_dir() or is_reparse_or_symlink(self.store.data_dir):
            self._show_banner("Cannot open data folder.", level="error")
            return
        if IS_WINDOWS:
            os.startfile(str(self.store.data_dir), "explore")  # noqa: S606
        else:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.store.data_dir)))

    def _reattach_desktop(self) -> None:
        if not self.cfg.engine_active or not self.cfg.wallpaper.enabled:
            self._show_banner("Custom or wallpaper is currently off.", level="info")
            return
        self._apply_all_runtime(force_reattach=True)
        self._show_banner("Desktop refreshed.", level="success")

    def _toggle_widgets_from_tray(self, checked: bool) -> None:
        self._widgets_visible = checked
        if checked and not self._any_widget_enabled():
            self.cfg.widgets.setdefault("clock", WidgetConfig()).enabled = True
            self.store.save(self.cfg)
        self._sync_ui_from_config()
        if self._enable_desktop and self.cfg.engine_active:
            self.widget_mgr.set_global_visible(checked, self.cfg.widgets, self.cfg.custom_widgets)

    def _on_tray_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason == QSystemTrayIcon.ActivationReason.Trigger:
            if self.isVisible() and not self.isMinimized() and self.isActiveWindow():
                self.hide()
            else:
                self._show_window()

    def _show_window(self) -> None:
        self.showNormal()
        self.raise_()
        self.activateWindow()
        self._sync_preview_mirror_state()

    def changeEvent(self, event: QEvent) -> None:
        super().changeEvent(event)
        if event.type() == QEvent.Type.WindowStateChange:
            self._sync_preview_mirror_state()

    def hideEvent(self, event: object) -> None:
        super().hideEvent(event)  # type: ignore[arg-type]
        self.wallpaper.set_preview_active(False)

    def nativeEvent(self, eventType: QByteArray | bytes, message: int) -> tuple[bool, int]:
        if (
            self._enable_desktop
            and not self._quitting
            and IS_WINDOWS
            and eventType in (b"windows_generic_MSG", "windows_generic_MSG")
        ):
            try:
                msg = wintypes.MSG.from_address(int(message))
                if self._wm_taskbar_created and msg.message == self._wm_taskbar_created:
                    QTimer.singleShot(500, self._on_explorer_restarted)
                elif msg.message == WM_ENDSESSION and msg.wParam:
                    self.taskbar.restore()
                    QTimer.singleShot(0, lambda: self.safe_quit(from_close=True))
            except Exception:
                pass
        return super().nativeEvent(eventType, message)  # type: ignore[return-value]

    def closeEvent(self, event: QCloseEvent) -> None:
        if self._enable_desktop and not self._quitting and self._tray.isVisible():
            self.wallpaper.set_preview_active(False)
            self.hide()
            if not self._tray_hint_shown:
                self._tray_hint_shown = True
                self._tray.showMessage(
                    "Custom",
                    "Still running in tray. Right-click tray icon to quit.",
                    QSystemTrayIcon.MessageIcon.Information,
                    2500,
                )
            event.ignore()
            return
        self.safe_quit(from_close=True)
        event.accept()

    def safe_quit(self, *, from_close: bool = False) -> None:
        if self._quitting:
            return
        self._quitting = True
        self._banner_timer.stop()
        self._power_timer.stop()
        self._tb_dynamic_timer.stop()
        self._note_save_timer.stop()
        if self._lock_preview is not None:
            self._lock_preview.close()
        if self._enable_desktop:
            if self.cfg.settings.restore_taskbar_on_exit:
                self.taskbar.restore()
            self._restore_original_wallpaper()
        self.topbar.shutdown()
        self.widget_mgr.shutdown()
        self.wallpaper.shutdown()
        self._tray.hide()
        if not from_close:
            app = QApplication.instance()
            if app is not None:
                app.quit()


def build_app() -> QApplication:
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    app.setApplicationName("Custom")
    app.setApplicationVersion(__version__)
    app.setStyleSheet(QSS)
    return app  # type: ignore[return-value]
