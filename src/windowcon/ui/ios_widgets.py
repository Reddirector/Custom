"""Smoothly animated desktop controls (QPainter, interruption-safe, zero layout thrash)."""

from __future__ import annotations

from typing import Callable

from PySide6.QtCore import (
    Property,
    QEasingCurve,
    QPropertyAnimation,
    QRectF,
    QSize,
    Qt,
    Signal,
)
from PySide6.QtGui import QColor, QKeyEvent, QMouseEvent, QPainter, QPen
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from windowcon.ui.icons import render_vector_icon


class IOSToggle(QWidget):
    """Silky animated pill toggle switch (48x28) with crisp hairline & keyboard focus."""

    toggled = Signal(bool)

    def __init__(
        self,
        checked: bool = False,
        on_color: str = "#0A84FF",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._checked = checked
        self._on_color = QColor(on_color)
        self._thumb_pos = 1.0 if checked else 0.0
        self._hovered = False

        self.setFixedSize(48, 28)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)

        self._anim = QPropertyAnimation(self, b"thumbPos", self)
        self._anim.setDuration(190)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)

    def _get_thumb_pos(self) -> float:
        return self._thumb_pos

    def _set_thumb_pos(self, value: float) -> None:
        self._thumb_pos = value
        self.update()

    thumbPos = Property(float, _get_thumb_pos, _set_thumb_pos)

    def isChecked(self) -> bool:
        return self._checked

    def setChecked(self, checked: bool) -> None:
        target = bool(checked)
        if target == self._checked:
            return
        self._checked = target
        self._anim.stop()
        self._anim.setStartValue(self._thumb_pos)
        self._anim.setEndValue(1.0 if target else 0.0)
        self._anim.start()
        if not self.signalsBlocked():
            self.toggled.emit(target)

    def toggle(self) -> None:
        self.setChecked(not self._checked)

    def sizeHint(self) -> QSize:
        return QSize(48, 28)

    def enterEvent(self, event: object) -> None:
        self._hovered = True
        self.update()
        super().enterEvent(event)  # type: ignore[arg-type]

    def leaveEvent(self, event: object) -> None:
        self._hovered = False
        self.update()
        super().leaveEvent(event)  # type: ignore[arg-type]

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self.isEnabled():
            self.toggle()
            event.accept()
            return
        super().mousePressEvent(event)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() in (Qt.Key.Key_Space, Qt.Key.Key_Return, Qt.Key.Key_Enter):
            if self.isEnabled():
                self.toggle()
                event.accept()
                return
        super().keyPressEvent(event)

    def paintEvent(self, _event: object) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        rect = QRectF(2.0, 2.0, self.width() - 4.0, self.height() - 4.0)
        radius = rect.height() / 2.0

        off = QColor("#252933")
        on = self._on_color
        if not self.isEnabled():
            track = QColor("#1A1D24")
        else:
            t = self._thumb_pos
            track = QColor(
                int(off.red() + (on.red() - off.red()) * t),
                int(off.green() + (on.green() - off.green()) * t),
                int(off.blue() + (on.blue() - off.blue()) * t),
            )
            if self._hovered:
                track = track.lighter(115)

        p.setBrush(track)
        border_col = QColor(255, 255, 255, 42 if self._hovered else 24)
        p.setPen(QPen(border_col, 1.0))
        p.drawRoundedRect(rect, radius, radius)

        if self.hasFocus():
            p.setPen(QPen(QColor("#389CFF"), 1.6))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(rect.adjusted(-1.2, -1.2, 1.2, 1.2), radius + 1.2, radius + 1.2)

        pad = 2.5
        thumb_d = rect.height() - pad * 2.0
        travel = rect.width() - thumb_d - pad * 2.0
        tx = rect.left() + pad + travel * self._thumb_pos
        ty = rect.top() + pad

        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(0, 0, 0, 80))
        p.drawEllipse(QRectF(tx, ty + 1.2, thumb_d, thumb_d))
        p.setBrush(QColor("#FFFFFF") if self.isEnabled() else QColor("#64748B"))
        p.drawEllipse(QRectF(tx, ty, thumb_d, thumb_d))
        p.end()


class IOSSegmentedControl(QWidget):
    """True sliding-pill segmented control (painted in paintEvent, zero layout thrash)."""

    changed = Signal(str)

    def __init__(
        self,
        items: list[tuple[str, str]],
        selected: str | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setFixedHeight(36)
        self._items = items
        self._buttons: dict[str, QPushButton] = {}
        self._keys: list[str] = [k for k, _ in items]
        self._current = selected if selected in self._keys else (self._keys[0] if self._keys else "")
        self._pill_x = 0.0
        self._pill_w = 0.0
        self._initialized = False

        layout = QHBoxLayout(self)
        layout.setContentsMargins(3, 3, 3, 3)
        layout.setSpacing(0)

        for key, label in items:
            btn = QPushButton(label, self)
            btn.setCheckable(True)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setStyleSheet(
                "QPushButton { background: transparent; border: none; padding: 0 8px; "
                "font-size: 13px; font-weight: 500; color: #94A3B8; }"
                "QPushButton:hover { color: #F1F5F9; }"
                "QPushButton:checked { color: #FFFFFF; font-weight: 600; }"
                "QPushButton:disabled { color: #475569; }"
            )
            btn.setChecked(key == self._current)
            btn.clicked.connect(lambda _c, k=key: self._select(k, emit=True, animate=True))
            self._buttons[key] = btn
            layout.addWidget(btn, 1)

        self._anim = QPropertyAnimation(self, b"pillX", self)
        self._anim.setDuration(200)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)

    def _get_pill_x(self) -> float:
        return self._pill_x

    def _set_pill_x(self, val: float) -> None:
        self._pill_x = val
        self.update()

    pillX = Property(float, _get_pill_x, _set_pill_x)

    def current_key(self) -> str:
        return self._current

    def set_current(self, key: str) -> None:
        if key in self._buttons:
            self._select(key, emit=False, animate=self._initialized and self.isVisible())

    def _target_for(self, key: str) -> tuple[float, float]:
        btn = self._buttons.get(key)
        if btn is None:
            return (3.0, 0.0)
        return (float(btn.x()), float(btn.width()))

    def _snap_pill(self) -> None:
        tx, tw = self._target_for(self._current)
        self._pill_x = tx
        self._pill_w = tw
        self.update()

    def _select(self, key: str, *, emit: bool, animate: bool) -> None:
        changed = key != self._current
        self._current = key
        for k, btn in self._buttons.items():
            btn.blockSignals(True)
            btn.setChecked(k == key)
            btn.blockSignals(False)

        tx, tw = self._target_for(key)
        self._pill_w = tw
        if animate and self.isVisible() and tw > 0:
            self._anim.stop()
            self._anim.setStartValue(self._pill_x)
            self._anim.setEndValue(tx)
            self._anim.start()
        else:
            self._pill_x = tx
            self.update()

        if emit and changed:
            self.changed.emit(key)

    def showEvent(self, event: object) -> None:
        super().showEvent(event)  # type: ignore[arg-type]
        self._snap_pill()
        self._initialized = True

    def resizeEvent(self, event: object) -> None:
        super().resizeEvent(event)  # type: ignore[arg-type]
        self._snap_pill()

    def paintEvent(self, _event: object) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        track = QRectF(0.5, 0.5, self.width() - 1.0, self.height() - 1.0)
        p.setBrush(QColor("#14171F"))
        p.setPen(QPen(QColor(255, 255, 255, 20), 1.0))
        p.drawRoundedRect(track, 9.0, 9.0)

        if self._pill_w > 0:
            pill = QRectF(self._pill_x, 3.0, self._pill_w, self.height() - 6.0)
            fill = QColor("#0A84FF") if self.isEnabled() else QColor("#262B36")
            p.setBrush(fill)
            p.setPen(QPen(QColor(255, 255, 255, 45 if self.isEnabled() else 14), 1.0))
            p.drawRoundedRect(pill, 6.5, 6.5)
        p.end()


class EngineActivityBar(QWidget):
    """Kept for backward compatibility."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedHeight(6)
        self._state = "off"

    def set_state(self, state: str, *, animate: bool = False) -> None:
        self._state = state
        self.update()

    def stop(self) -> None:
        pass


def make_ios_icon_badge(
    glyph: str,
    bg_hex: str = "#161B26",
    size: int = 34,
    font_px: int = 16,
    bg_end_hex: str | None = None,
    fg_hex: str = "#60B2FF",
    border_hex: str | None = None,
    vector_name: str | None = None,
) -> QLabel:
    """Clean Raycast-style icon tile rendering crisp vector icons."""
    lbl = QLabel()
    lbl.setFixedSize(size, size)
    lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
    radius = max(7, int(size * 0.25))
    border_css = f"border: 1px solid {border_hex or 'rgba(255, 255, 255, 32)'};"
    lbl.setStyleSheet(
        f"""
        background-color: {bg_hex};
        color: {fg_hex};
        {border_css}
        border-radius: {radius}px;
        font-size: {font_px}px;
        font-weight: 600;
        padding: 0px;
        """
    )
    if vector_name:
        lbl.setPixmap(render_vector_icon(vector_name, color=fg_hex, size=int(size * 0.54), stroke=1.8))
    else:
        lbl.setText(glyph)
    return lbl


def make_ios_row(
    title: str,
    subtitle: str,
    control: QWidget,
    *,
    show_separator: bool = True,
    icon_badge: QLabel | None = None,
) -> QWidget:
    """Hairline-separated settings row in Raycast / macOS Sequoia style."""
    container = QFrame()
    container.setObjectName("iosRow" if show_separator else "iosRowLast")
    layout = QHBoxLayout(container)
    layout.setContentsMargins(6, 12, 6, 12)
    layout.setSpacing(14)

    if icon_badge is not None:
        layout.addWidget(icon_badge, 0, Qt.AlignmentFlag.AlignVCenter)

    text_col = QWidget()
    text_col.setObjectName("iosRowText")
    tl = QVBoxLayout(text_col)
    tl.setContentsMargins(0, 0, 0, 0)
    tl.setSpacing(2)
    t_lbl = QLabel(title)
    t_lbl.setObjectName("rowTitle")
    tl.addWidget(t_lbl)
    if subtitle:
        s_lbl = QLabel(subtitle)
        s_lbl.setObjectName("rowSubtitle")
        s_lbl.setWordWrap(True)
        tl.addWidget(s_lbl)

    layout.addWidget(text_col, 1)
    layout.addWidget(control, 0, Qt.AlignmentFlag.AlignVCenter)
    return container


def bind_toggle(toggle: IOSToggle, handler: Callable[[bool], None]) -> IOSToggle:
    toggle.toggled.connect(handler)
    return toggle
