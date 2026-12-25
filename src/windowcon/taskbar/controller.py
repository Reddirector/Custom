"""Out-of-process taskbar appearance controller (TranslucentTB-style dynamic rules)."""

from __future__ import annotations

from windowcon.core.config import TaskbarConfig
from windowcon.core.validation import pack_abgr
from windowcon.win32.desktop import (
    TaskbarResult,
    apply_taskbar_accent,
    restore_taskbar_default,
    set_taskbar_visible,
)


def resolve_dynamic_taskbar_action(
    cfg: TaskbarConfig,
    context: str,
    *,
    cursor_at_bottom: bool = False,
) -> tuple[str, bool]:
    """Pure state resolver returning (accent_mode, should_hide_taskbar)."""
    if context == "fullscreen":
        if cfg.fullscreen_action == "hide":
            if cursor_at_bottom and cfg.show_on_hover:
                return ("transparent", False)
            return ("transparent", True)
        return (cfg.fullscreen_action, False)
    if context == "maximized":
        return (cfg.maximized_mode, False)
    if context == "window":
        return (cfg.window_mode, False)
    return (cfg.desktop_mode, False)


class TaskbarController:
    """Applies and cleanly restores static or dynamic taskbar blur/acrylic/clear/tint/hide."""

    def __init__(self) -> None:
        self.active = False
        self.hidden = False
        self.last_status = "Default (Untouched)"
        self.last_context = "desktop"
        self._last_key: tuple[str, bool, int] | None = None

    def apply(self, cfg: TaskbarConfig) -> TaskbarResult:
        if not cfg.enabled or (not cfg.dynamic_enabled and cfg.mode == "default"):
            return self.restore()
        if cfg.dynamic_enabled:
            return self.apply_context(cfg, self.last_context, force=True)
        abgr = pack_abgr(cfg.color_hex, cfg.alpha)
        key = (cfg.mode, False, abgr)
        if self.hidden:
            set_taskbar_visible(True)
            self.hidden = False
        result = apply_taskbar_accent(cfg.mode, abgr)
        self.active = result.ok
        self.last_status = result.message
        self._last_key = key if result.ok else None
        return result

    def apply_context(
        self,
        cfg: TaskbarConfig,
        context: str,
        *,
        cursor_at_bottom: bool = False,
        force: bool = False,
    ) -> TaskbarResult:
        self.last_context = context
        if not cfg.enabled or not cfg.dynamic_enabled:
            return self.apply(cfg)
        mode, should_hide = resolve_dynamic_taskbar_action(
            cfg, context, cursor_at_bottom=cursor_at_bottom
        )
        # Solid tint uses stronger alpha automatically when a window is open
        alpha = max(cfg.alpha, 235) if mode == "tint" and context in ("window", "maximized") else cfg.alpha
        abgr = pack_abgr(cfg.color_hex, alpha)
        key = (mode, should_hide, abgr)
        if not force and key == self._last_key:
            return TaskbarResult(True, 1, self.last_status)

        if should_hide:
            set_taskbar_visible(False)
            self.hidden = True
            self.active = True
            self.last_status = "Hidden (Fullscreen / Video)"
            self._last_key = key
            return TaskbarResult(True, 1, self.last_status)

        if self.hidden:
            set_taskbar_visible(True)
            self.hidden = False
        result = apply_taskbar_accent(mode, abgr)
        self.active = result.ok
        self.last_status = f"{context.title()} → {mode.title()}" if result.ok else result.message
        self._last_key = key if result.ok else None
        return result

    def restore(self) -> TaskbarResult:
        if self.hidden:
            set_taskbar_visible(True)
            self.hidden = False
        result = restore_taskbar_default()
        self.active = False
        self._last_key = None
        self.last_status = result.message if result.ok else "Default (Not applied)"
        return result
