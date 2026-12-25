"""Unified raster wallpaper host using QVideoSink + QPainter.

Why NOT QVideoWidget?
On Windows 11 24H2 / 25H2 (builds 26100–26300), Progman carries
WS_EX_NOREDIRECTIONBITMAP. QVideoWidget creates a nested Direct3DSurface child
QWindow with WS_EX_LAYERED, which DWM drops or freezes behind desktop icons.
QMediaPlayer -> QVideoSink -> raster QWidget.paintEvent eliminates that deadlock,
enforces fps_cap for MP4 videos, fixes DPI/fit modes, and feeds the control-panel
preview + Lock Screen frame grabber from a SINGLE decoder.
"""

from __future__ import annotations

from pathlib import Path
import time
from typing import Callable

from PySide6.QtCore import QRectF, QSize, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import (
    QColor,
    QImage,
    QImageReader,
    QMovie,
    QPainter,
    QPaintEvent,
    QPixmap,
    QResizeEvent,
)
from PySide6.QtWidgets import QApplication, QWidget

from windowcon.core.config import WallpaperConfig
from windowcon.core.validation import (
    MAX_IMAGE_FILE_BYTES,
    ValidationError,
    classify_media_kind,
    validate_media_path,
)
from windowcon.wallpaper.scenes import ProceduralSceneRenderer
from windowcon.win32.desktop import (
    EmbedResult,
    detach_from_desktop,
    embed_into_desktop,
    get_primary_monitor_physical_rect,
    is_window_valid,
    position_child_physical,
)

try:
    from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer, QVideoFrame, QVideoSink

    HAS_MULTIMEDIA = True
except ImportError:
    QAudioOutput = None  # type: ignore[assignment]
    QMediaPlayer = None  # type: ignore[assignment]
    QVideoFrame = None  # type: ignore[assignment]
    QVideoSink = None  # type: ignore[assignment]
    HAS_MULTIMEDIA = False

QImageReader.setAllocationLimit(256)  # Guard against decompression bombs


def _paint_image_with_fit(painter: QPainter, target: QRectF, img: QImage, fit: str) -> None:
    if img.isNull() or target.isEmpty():
        return
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
    iw, ih = float(img.width()), float(img.height())
    tw, th = target.width(), target.height()
    if iw <= 0 or ih <= 0:
        return

    if fit == "stretch":
        painter.drawImage(target, img)
        return

    if fit == "center":
        x = (tw - iw) * 0.5
        y = (th - ih) * 0.5
        painter.drawImage(QRectF(x, y, iw, ih), img)
        return

    # "fill" (cover) or "fit" (contain)
    scale = max(tw / iw, th / ih) if fit == "fill" else min(tw / iw, th / ih)
    dw, dh = iw * scale, ih * scale
    x = (tw - dw) * 0.5
    y = (th - dh) * 0.5
    painter.drawImage(QRectF(x, y, dw, dh), img)


class SceneCanvas(QWidget):
    """Reusable QPainter canvas for built-in low-overhead procedural live scenes."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._renderer = ProceduralSceneRenderer()
        self._scene = "aurora"
        self._start = time.monotonic()
        self._paused_elapsed = 0.0
        self._paused = False
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent, True)

    def set_scene(self, scene: str) -> None:
        self._scene = scene
        self.update()

    def set_paused(self, paused: bool) -> None:
        if paused and not self._paused:
            self._paused_elapsed = time.monotonic() - self._start
        elif not paused and self._paused:
            self._start = time.monotonic() - self._paused_elapsed
        self._paused = paused

    def tick(self) -> None:
        if not self._paused:
            self.update()

    def paintEvent(self, _event: QPaintEvent) -> None:
        painter = QPainter(self)
        t = self._paused_elapsed if self._paused else (time.monotonic() - self._start)
        self._renderer.paint(painter, QRectF(self.rect()), self._scene, t)
        painter.end()


class WallpaperHostWindow(QWidget):
    """Single-HWND raster desktop host for scenes, MP4/WebM/MKV video, GIF, and images."""

    frame_updated = Signal(QImage)

    def __init__(self, on_error: Callable[[str], None] | None = None) -> None:
        super().__init__(None)
        self._on_error = on_error
        self.setWindowTitle("Custom Wallpaper Host")
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)

        self._scene_renderer = ProceduralSceneRenderer()
        self._scene_start = time.monotonic()
        self._paused_elapsed = 0.0

        self._current_image: QImage | None = None
        self._movie: QMovie | None = None
        self._mode = "scene"  # "scene" | "video" | "gif" | "image"
        self._cfg = WallpaperConfig()
        self._paused = False
        self._attached = False
        self._parent_hwnd = 0
        self._cached_hwnd = 0
        self._loaded_key: tuple[str, str] | None = None
        self._min_frame_interval = 1.0 / 30.0
        self._last_frame_ts = 0.0
        self._last_preview_ts = 0.0
        self._preview_enabled = False
        self.decoded_frames = 0
        self.last_embed = EmbedResult(False, "fallback", "Not attached yet.")
        self.last_error: str | None = None

        if HAS_MULTIMEDIA:
            self._audio = QAudioOutput(self)
            self._audio.setMuted(True)
            self._sink = QVideoSink(self)
            self._sink.videoFrameChanged.connect(self._on_video_frame)
            self._player = QMediaPlayer(self)
            self._player.setAudioOutput(self._audio)
            self._player.setVideoSink(self._sink)
            self._player.setLoops(QMediaPlayer.Loops.Infinite)
            self._player.errorOccurred.connect(self._handle_media_error)
        else:
            self._audio = None
            self._sink = None
            self._player = None

        self._timer = QTimer(self)
        self._timer.setTimerType(Qt.TimerType.CoarseTimer)
        self._timer.timeout.connect(self._tick_scene)

    def set_preview_active(self, active: bool) -> None:
        self._preview_enabled = active
        if active and self._current_image is not None and not self._current_image.isNull():
            self.frame_updated.emit(self._current_image)

    def current_frame_image(self) -> QImage | None:
        if self._current_image is not None and not self._current_image.isNull():
            return self._current_image.copy()
        return None

    def _emit_preview(self, img: QImage) -> None:
        if not self._preview_enabled:
            return
        now = time.monotonic()
        if now - self._last_preview_ts < 0.05:  # Cap preview mirror at 20 FPS
            return
        self._last_preview_ts = now
        self.frame_updated.emit(img)

    def _on_video_frame(self, frame: object) -> None:
        if self._mode != "video" or self._paused:
            return
        now = time.monotonic()
        # Throttle BEFORE expensive frame.toImage() readback
        if self.decoded_frames > 0 and (now - self._last_frame_ts) < self._min_frame_interval:
            return
        if not frame.isValid():  # type: ignore[attr-defined]
            return
        img = frame.toImage()  # type: ignore[attr-defined]
        if img.isNull():
            return
        self._last_frame_ts = now
        self.decoded_frames += 1
        self._current_image = img
        self.update()
        self._emit_preview(img)

    def _tick_scene(self) -> None:
        if self._mode == "scene" and not self._paused:
            self.update()

    def _handle_media_error(self, _error: object, error_string: str) -> None:
        msg = f"Video playback error: {error_string or 'unsupported codec'}"
        self.last_error = msg
        self._activate_scene(self._cfg.scene)
        if self._on_error is not None:
            self._on_error(msg)

    def apply_config(self, cfg: WallpaperConfig, global_fps_cap: int = 30) -> str | None:
        self._cfg = cfg
        self.last_error = None
        eff_fps = max(10, min(60, min(cfg.fps_cap, global_fps_cap)))
        self._min_frame_interval = 1.0 / eff_fps
        self._timer.setInterval(int(1000 / eff_fps))
        if self._audio is not None:
            self._audio.setMuted(cfg.muted)

        if not cfg.enabled:
            self.stop_media()
            self._timer.stop()
            self._detach_if_attached()
            self.hide()
            return None

        if self._attached and not is_window_valid(self._parent_hwnd):
            self._attached = False
            self._parent_hwnd = 0

        if not cfg.use_workerw and self._attached:
            self._detach_if_attached()

        # Attach to Progman/WorkerW BEFORE showing to eliminate top-level window flash
        if cfg.use_workerw and not self._attached:
            self.reattach_desktop(show=True)

        self._position_to_primary()
        if not self.isVisible():
            self.show()

        desired_key = (cfg.mode, cfg.media_path if cfg.mode == "media" else cfg.scene)
        if cfg.mode == "media" and cfg.media_path:
            if desired_key == self._loaded_key and self._mode in ("video", "gif", "image"):
                self.update()
            else:
                try:
                    path = validate_media_path(cfg.media_path, require_exists=True)
                    self._load_media(path)
                    self._loaded_key = desired_key
                except ValidationError as exc:
                    self.last_error = str(exc)
                    self._activate_scene(cfg.scene)
        else:
            self._activate_scene(cfg.scene)
            self._loaded_key = ("scene", cfg.scene)

        self._sync_playback_state()
        return self.last_error

    def _position_to_primary(self) -> None:
        px, py, pw, ph = get_primary_monitor_physical_rect()
        if self._attached:
            hwnd = self._cached_hwnd or int(self.winId())
            position_child_physical(hwnd, px, py, pw, ph, parent_hwnd=self._parent_hwnd, show=True)
            return
        screen = QApplication.primaryScreen()
        if screen is not None:
            self.setGeometry(screen.geometry())

    def reattach_desktop(self, *, force: bool = False, show: bool = True) -> EmbedResult:
        if force and self._attached:
            self._detach_if_attached()
        self._cached_hwnd = int(self.winId())
        px, py, pw, ph = get_primary_monitor_physical_rect()
        result = embed_into_desktop(self._cached_hwnd, px, py, pw, ph, show=show)
        self._attached = result.ok
        self._parent_hwnd = result.parent_hwnd
        self.last_embed = result
        return result

    def _detach_if_attached(self) -> None:
        if self._attached:
            detach_from_desktop(self._cached_hwnd)
            self._attached = False
            self._parent_hwnd = 0
            self.last_embed = EmbedResult(False, "fallback", "Detached.")

    def _activate_scene(self, scene: str) -> None:
        self.stop_media()
        self._mode = "scene"
        self._loaded_key = ("scene", scene)
        if not self._paused:
            self._timer.start()
        self.update()

    def _load_media(self, path: Path) -> None:
        self.stop_media()
        self._timer.stop()
        kind = classify_media_kind(path)

        if kind in ("gif", "image") and path.stat().st_size > MAX_IMAGE_FILE_BYTES:
            raise ValidationError("Image/GIF exceeds 100 MB safety limit.")

        if kind == "video":
            if not HAS_MULTIMEDIA or self._player is None:
                raise ValidationError(
                    "Video wallpapers are not enabled in this build. Please choose an image or GIF."
                )
            self._mode = "video"
            self.decoded_frames = 0
            self._last_frame_ts = 0.0
            self._player.setSource(QUrl.fromLocalFile(str(path)))
            if not self._paused:
                self._player.play()
        elif kind == "gif":
            movie = QMovie(str(path))
            if not movie.isValid():
                raise ValidationError(f"Invalid or corrupted GIF: {path.name}")
            movie.setCacheMode(QMovie.CacheMode.CacheNone)
            movie.frameChanged.connect(self._on_gif_frame)
            self._movie = movie
            self._mode = "gif"
            if not self._paused:
                movie.start()
        else:
            reader = QImageReader(str(path))
            size = reader.size()
            if size.isValid() and (size.width() > 16384 or size.height() > 16384):
                raise ValidationError("Image dimensions exceed 16384x16384 safety limit.")
            img = reader.read()
            if img.isNull():
                raise ValidationError(f"Could not decode image: {path.name}")
            self._mode = "image"
            self._current_image = img
            self.update()
            self._emit_preview(img)

    def _on_gif_frame(self, _frame_idx: int) -> None:
        if self._movie is None or self._mode != "gif" or self._paused:
            return
        now = time.monotonic()
        if (now - self._last_frame_ts) < self._min_frame_interval:
            return
        img = self._movie.currentImage()
        if img.isNull():
            return
        self._last_frame_ts = now
        self._current_image = img
        self.update()
        self._emit_preview(img)

    def stop_media(self) -> None:
        if (
            self._player is not None
            and self._player.playbackState() != QMediaPlayer.PlaybackState.StoppedState
        ):
            self._player.stop()
        if self._movie is not None:
            self._movie.stop()
            self._movie.setFileName("")
            self._movie.deleteLater()
            self._movie = None
        self._loaded_key = None

    def _sync_playback_state(self) -> None:
        if self._mode == "scene":
            if self._paused or not self._cfg.enabled:
                self._timer.stop()
            elif not self._timer.isActive():
                self._timer.start()
        elif self._mode == "video" and self._player is not None:
            if self._paused:
                if self._player.playbackState() == QMediaPlayer.PlaybackState.PlayingState:
                    self._player.pause()
            elif self._cfg.enabled:
                if self._player.playbackState() != QMediaPlayer.PlaybackState.PlayingState:
                    self._player.play()
        elif self._mode == "gif" and self._movie is not None:
            self._movie.setPaused(self._paused)

    def set_paused(self, paused: bool) -> None:
        if paused == self._paused:
            return
        if paused:
            self._paused_elapsed = time.monotonic() - self._scene_start
        else:
            self._scene_start = time.monotonic() - self._paused_elapsed
        self._paused = paused
        self._sync_playback_state()

    def paintEvent(self, _event: QPaintEvent) -> None:
        painter = QPainter(self)
        rect = QRectF(self.rect())
        if self._mode == "scene":
            t = self._paused_elapsed if self._paused else (time.monotonic() - self._scene_start)
            self._scene_renderer.paint(painter, rect, self._cfg.scene, t)
        elif self._current_image is not None and not self._current_image.isNull():
            painter.fillRect(rect, QColor("#05060A"))
            _paint_image_with_fit(painter, rect, self._current_image, self._cfg.fit)
        else:
            painter.fillRect(rect, QColor("#05060A"))
        painter.end()

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        self.update()

    def shutdown(self) -> None:
        self._timer.stop()
        self.stop_media()
        self._detach_if_attached()
        self.close()
