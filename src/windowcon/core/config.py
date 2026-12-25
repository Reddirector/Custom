"""Typed configuration schema, atomic JSON persistence, and profile manager."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
import json
import os
from pathlib import Path
import shutil
import tempfile
import time
from typing import Any

from windowcon.core.validation import (
    ALLOWED_FIT_MODES,
    ALLOWED_SCENES,
    ALLOWED_TASKBAR_MODES,
    ALLOWED_WIDGET_POSITIONS,
    MAX_CONFIG_JSON_BYTES,
    ValidationError,
    clamp_float,
    clamp_int,
    is_reparse_or_symlink,
    sanitize_note_text,
    validate_hex_color,
    validate_media_path,
    validate_profile_name,
)

CONFIG_VERSION = 1


def default_data_dir() -> Path:
    base = os.environ.get("APPDATA")
    if base:
        return Path(base) / "Custom"
    return Path.home() / ".custom"


@dataclass
class WallpaperConfig:
    enabled: bool = True
    mode: str = "scene"  # "scene" | "media"
    scene: str = "aurora"
    media_path: str = ""
    fit: str = "fill"
    fps_cap: int = 30
    muted: bool = True
    use_workerw: bool = True


@dataclass
class TaskbarConfig:
    enabled: bool = False
    mode: str = "default"  # "default" | "transparent" | "clear" | "blur" | "acrylic" | "tint"
    color_hex: str = "#0E1116"
    alpha: int = 160
    # TranslucentTB-style dynamic state rules
    dynamic_enabled: bool = False
    desktop_mode: str = "transparent"
    window_mode: str = "tint"
    maximized_mode: str = "acrylic"
    fullscreen_action: str = "hide"  # "hide" | "transparent" | "clear" | "blur" | "default"
    show_on_hover: bool = True


@dataclass
class WidgetConfig:
    enabled: bool = False
    position: str = "top_right"
    opacity: float = 0.88
    locked: bool = False
    offset_x: int = 0
    offset_y: int = 0
    note_text: str = "Quick note..."


@dataclass
class CustomWidgetSpec:
    id: str
    title: str = "Custom Widget"
    body: str = "Your text here"
    enabled: bool = True
    position: str = "center"
    opacity: float = 0.85
    locked: bool = False
    offset_x: int = 0
    offset_y: int = 0
    accent_hex: str = "#38BDF8"


MAX_CUSTOM_WIDGETS = 12


def custom_widget_to_export_dict(spec: CustomWidgetSpec) -> dict[str, Any]:
    """Serialize a single custom widget into a portable, safe JSON schema."""
    return {
        "format": "custom-widget-v1",
        "title": spec.title,
        "body": spec.body,
        "position": spec.position,
        "opacity": round(float(spec.opacity), 2),
        "locked": bool(spec.locked),
        "accent_hex": validate_hex_color(spec.accent_hex, "#38BDF8"),
    }


def custom_widgets_pack_dict(specs: list[CustomWidgetSpec]) -> dict[str, Any]:
    """Serialize multiple custom widgets into a shareable pack JSON object."""
    return {
        "format": "custom-widget-pack-v1",
        "widgets": [custom_widget_to_export_dict(s) for s in specs[:MAX_CUSTOM_WIDGETS]],
    }


def parse_imported_widgets(data: object, *, new_id_fn: Any) -> list[CustomWidgetSpec]:
    """Parse and strictly sanitize a single exported widget or widget pack JSON object."""
    if not isinstance(data, dict):
        raise ValidationError("Widget file must be a JSON object.")
    raw_items: list[object]
    if "widgets" in data:
        if not isinstance(data["widgets"], list):
            raise ValidationError("'widgets' field must be a list.")
        raw_items = data["widgets"][:MAX_CUSTOM_WIDGETS]
    else:
        raw_items = [data]

    parsed: list[CustomWidgetSpec] = []
    for raw in raw_items:
        if not isinstance(raw, dict):
            continue
        title = sanitize_note_text(raw.get("title", ""), 60).strip()
        if not title:
            continue
        pos = raw.get("position", "top_left")
        parsed.append(
            CustomWidgetSpec(
                id=str(new_id_fn()),
                title=title,
                body=sanitize_note_text(raw.get("body", ""), 400),
                enabled=True,
                position=pos if pos in ALLOWED_WIDGET_POSITIONS else "top_left",
                opacity=clamp_float(raw.get("opacity"), 0.35, 1.0, 0.85),
                locked=bool(raw.get("locked", False)),
                offset_x=0,
                offset_y=0,
                accent_hex=validate_hex_color(raw.get("accent_hex"), "#38BDF8"),
            )
        )
    if not parsed:
        raise ValidationError("No valid widget definitions found in file.")
    return parsed


def _default_widgets() -> dict[str, WidgetConfig]:
    # Never place unsolicited widgets on the user's desktop until explicitly enabled.
    return {
        "clock": WidgetConfig(enabled=False, position="top_right", opacity=0.90),
        "system_monitor": WidgetConfig(enabled=False, position="bottom_right", opacity=0.88),
        "quick_note": WidgetConfig(enabled=False, position="bottom_left", opacity=0.90),
        "battery": WidgetConfig(enabled=False, position="top_left", opacity=0.88),
        "network": WidgetConfig(enabled=False, position="top_right", opacity=0.86),
        "storage": WidgetConfig(enabled=False, position="bottom_left", opacity=0.86),
        "uptime": WidgetConfig(enabled=False, position="top_left", opacity=0.86),
    }


@dataclass
class TopBarConfig:
    enabled: bool = False
    mode: str = "always"  # "always" | "auto_hide" | "overlap"
    show_metrics: bool = True
    opacity: float = 0.88


@dataclass
class SettingsConfig:
    pause_on_fullscreen: bool = True
    pause_on_battery: bool = False
    pause_on_battery_saver: bool = True
    global_fps_cap: int = 30
    restore_taskbar_on_exit: bool = True
    metrics_poll_ms: int = 1500
    idle_screensaver: bool = False
    idle_minutes: int = 2


@dataclass
class AppConfig:
    version: int = CONFIG_VERSION
    engine_active: bool = True
    active_profile: str = "Midnight"
    original_wallpaper: str = ""
    wallpaper: WallpaperConfig = field(default_factory=WallpaperConfig)
    taskbar: TaskbarConfig = field(default_factory=TaskbarConfig)
    widgets: dict[str, WidgetConfig] = field(default_factory=_default_widgets)
    custom_widgets: list[CustomWidgetSpec] = field(default_factory=list)
    topbar: TopBarConfig = field(default_factory=TopBarConfig)
    settings: SettingsConfig = field(default_factory=SettingsConfig)

    def to_dict(self) -> dict[str, Any]:
        return {
            "version": self.version,
            "engine_active": self.engine_active,
            "active_profile": self.active_profile,
            "original_wallpaper": self.original_wallpaper,
            "wallpaper": asdict(self.wallpaper),
            "taskbar": asdict(self.taskbar),
            "widgets": {k: asdict(v) for k, v in self.widgets.items()},
            "custom_widgets": [asdict(cw) for cw in self.custom_widgets],
            "topbar": asdict(self.topbar),
            "settings": asdict(self.settings),
        }

    @classmethod
    def from_dict(cls, data: object) -> AppConfig:
        if not isinstance(data, dict):
            return cls()
        cfg = cls()
        cfg.engine_active = bool(data.get("engine_active", True))
        orig_wp = data.get("original_wallpaper")
        if isinstance(orig_wp, str) and orig_wp.strip():
            cfg.original_wallpaper = sanitize_note_text(orig_wp, 520)

        profile = data.get("active_profile")
        if isinstance(profile, str):
            try:
                cfg.active_profile = validate_profile_name(profile)
            except ValidationError:
                pass

        wp = data.get("wallpaper")
        if isinstance(wp, dict):
            cfg.wallpaper.enabled = bool(wp.get("enabled", True))
            mode = wp.get("mode", "scene")
            cfg.wallpaper.mode = mode if mode in ("scene", "media") else "scene"
            scene = wp.get("scene", "aurora")
            cfg.wallpaper.scene = scene if scene in ALLOWED_SCENES else "aurora"
            raw_media = wp.get("media_path", "")
            if isinstance(raw_media, str) and raw_media.strip():
                try:
                    cfg.wallpaper.media_path = str(
                        validate_media_path(raw_media, require_exists=False)
                    )
                except ValidationError:
                    cfg.wallpaper.media_path = ""
            fit = wp.get("fit", "fill")
            cfg.wallpaper.fit = fit if fit in ALLOWED_FIT_MODES else "fill"
            cfg.wallpaper.fps_cap = clamp_int(wp.get("fps_cap"), 10, 60, 30)
            cfg.wallpaper.muted = bool(wp.get("muted", True))
            cfg.wallpaper.use_workerw = bool(wp.get("use_workerw", True))

        tb = data.get("taskbar")
        if isinstance(tb, dict):
            cfg.taskbar.enabled = bool(tb.get("enabled", False))
            tb_mode = tb.get("mode", "default")
            cfg.taskbar.mode = tb_mode if tb_mode in ALLOWED_TASKBAR_MODES else "default"
            cfg.taskbar.color_hex = validate_hex_color(tb.get("color_hex"), "#0E1116")
            cfg.taskbar.alpha = clamp_int(tb.get("alpha"), 0, 255, 160)
            cfg.taskbar.dynamic_enabled = bool(tb.get("dynamic_enabled", False))
            dm = tb.get("desktop_mode", "transparent")
            cfg.taskbar.desktop_mode = dm if dm in ALLOWED_TASKBAR_MODES else "transparent"
            wm = tb.get("window_mode", "tint")
            cfg.taskbar.window_mode = wm if wm in ALLOWED_TASKBAR_MODES else "tint"
            mm = tb.get("maximized_mode", "acrylic")
            cfg.taskbar.maximized_mode = mm if mm in ALLOWED_TASKBAR_MODES else "acrylic"
            fa = tb.get("fullscreen_action", "hide")
            cfg.taskbar.fullscreen_action = (
                fa if fa in ("hide", "transparent", "clear", "blur", "default") else "hide"
            )
            cfg.taskbar.show_on_hover = bool(tb.get("show_on_hover", True))

        w_map = data.get("widgets")
        if isinstance(w_map, dict):
            for widget_id, default_w in _default_widgets().items():
                raw_w = w_map.get(widget_id)
                if not isinstance(raw_w, dict):
                    cfg.widgets[widget_id] = default_w
                    continue
                pos = raw_w.get("position", default_w.position)
                cfg.widgets[widget_id] = WidgetConfig(
                    enabled=bool(raw_w.get("enabled", default_w.enabled)),
                    position=pos if pos in ALLOWED_WIDGET_POSITIONS else default_w.position,
                    opacity=clamp_float(raw_w.get("opacity"), 0.35, 1.0, default_w.opacity),
                    locked=bool(raw_w.get("locked", False)),
                    offset_x=clamp_int(raw_w.get("offset_x"), -4000, 4000, 0),
                    offset_y=clamp_int(raw_w.get("offset_y"), -4000, 4000, 0),
                    note_text=sanitize_note_text(raw_w.get("note_text", default_w.note_text)),
                )

        cw_list = data.get("custom_widgets")
        if isinstance(cw_list, list):
            for raw_cw in cw_list[:MAX_CUSTOM_WIDGETS]:
                if not isinstance(raw_cw, dict):
                    continue
                cw_id = sanitize_note_text(raw_cw.get("id", ""), 48).strip()
                if not cw_id:
                    continue
                pos = raw_cw.get("position", "center")
                cfg.custom_widgets.append(
                    CustomWidgetSpec(
                        id=cw_id,
                        title=sanitize_note_text(raw_cw.get("title", "Custom"), 60) or "Custom",
                        body=sanitize_note_text(raw_cw.get("body", ""), 400),
                        enabled=bool(raw_cw.get("enabled", True)),
                        position=pos if pos in ALLOWED_WIDGET_POSITIONS else "center",
                        opacity=clamp_float(raw_cw.get("opacity"), 0.35, 1.0, 0.85),
                        locked=bool(raw_cw.get("locked", False)),
                        offset_x=clamp_int(raw_cw.get("offset_x"), -4000, 4000, 0),
                        offset_y=clamp_int(raw_cw.get("offset_y"), -4000, 4000, 0),
                        accent_hex=validate_hex_color(raw_cw.get("accent_hex"), "#38BDF8"),
                    )
                )

        tb_top = data.get("topbar")
        if isinstance(tb_top, dict):
            cfg.topbar.enabled = bool(tb_top.get("enabled", False))
            top_mode = tb_top.get("mode", "always")
            cfg.topbar.mode = top_mode if top_mode in ("always", "auto_hide", "overlap") else "always"
            cfg.topbar.show_metrics = bool(tb_top.get("show_metrics", True))
            cfg.topbar.opacity = clamp_float(tb_top.get("opacity"), 0.55, 1.0, 0.88)

        st = data.get("settings")
        if isinstance(st, dict):
            cfg.settings.pause_on_fullscreen = bool(st.get("pause_on_fullscreen", True))
            cfg.settings.pause_on_battery = bool(st.get("pause_on_battery", False))
            cfg.settings.pause_on_battery_saver = bool(st.get("pause_on_battery_saver", True))
            cfg.settings.global_fps_cap = clamp_int(st.get("global_fps_cap"), 10, 60, 30)
            cfg.settings.restore_taskbar_on_exit = bool(st.get("restore_taskbar_on_exit", True))
            cfg.settings.metrics_poll_ms = clamp_int(st.get("metrics_poll_ms"), 1000, 10000, 1500)
            cfg.settings.idle_screensaver = bool(st.get("idle_screensaver", False))
            cfg.settings.idle_minutes = clamp_int(st.get("idle_minutes"), 1, 60, 2)

        return cfg


def atomic_write_json(path: Path, payload: dict[str, Any]) -> None:
    """Write JSON atomically using a temp file in the same directory + os.replace."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, indent=2, ensure_ascii=False)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_name, path)
    except Exception:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


def load_json_safe(path: Path) -> tuple[dict[str, Any] | None, str | None]:
    """Load JSON safely with symlink and size-bomb guards; backs up corrupt files."""
    if not path.exists() and not is_reparse_or_symlink(path):
        return None, None
    if is_reparse_or_symlink(path):
        return None, f"Blocked unsafe linked config file: {path.name}."
    try:
        size = path.stat().st_size
        if size > MAX_CONFIG_JSON_BYTES:
            return None, f"Config file exceeds {MAX_CONFIG_JSON_BYTES} bytes limit; using defaults."
        raw = path.read_text(encoding="utf-8")
        data = json.loads(raw)
        if not isinstance(data, dict):
            raise ValueError("Top-level JSON must be an object.")
        return data, None
    except Exception as exc:
        backup = path.with_suffix(f".corrupt-{int(time.time())}.bak")
        try:
            shutil.copy2(path, backup)
        except OSError:
            pass
        return None, f"Recovered from corrupt config ({exc}); backup saved to {backup.name}."


class ConfigStore:
    """Manages WindowCon config.json and saved profile presets."""

    def __init__(self, data_dir: Path | None = None) -> None:
        raw_dir = data_dir or default_data_dir()
        if is_reparse_or_symlink(raw_dir):
            raise ValidationError("Data directory cannot be a symlink or reparse point.")
        self.data_dir = raw_dir.resolve()
        self.config_path = self.data_dir / "config.json"
        self.profiles_dir = self.data_dir / "profiles"
        self.last_warning: str | None = None

    def load(self) -> AppConfig:
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.profiles_dir.mkdir(parents=True, exist_ok=True)
        data, warning = load_json_safe(self.config_path)
        self.last_warning = warning
        if data is None:
            cfg = AppConfig()
            self.save(cfg)
            self._ensure_builtin_profiles()
            return cfg
        cfg = AppConfig.from_dict(data)
        self._ensure_builtin_profiles()
        return cfg

    def save(self, cfg: AppConfig) -> None:
        atomic_write_json(self.config_path, cfg.to_dict())

    def _profile_path(self, name: str) -> Path:
        safe = validate_profile_name(name)
        if is_reparse_or_symlink(self.data_dir) or is_reparse_or_symlink(self.profiles_dir):
            raise ValidationError("Data or profiles directory cannot be a symlink.")
        raw_target = self.profiles_dir / f"{safe}.json"
        if is_reparse_or_symlink(raw_target):
            raise ValidationError("Profile file cannot be a symlink.")
        target = raw_target.resolve()
        if target.parent != self.profiles_dir.resolve():
            raise ValidationError("Profile path escaped profiles directory.")
        return target

    def _ensure_builtin_profiles(self) -> None:
        if any(self.profiles_dir.glob("*.json")):
            return
        builtins = [
            AppConfig(
                active_profile="Midnight",
                wallpaper=WallpaperConfig(enabled=True, mode="scene", scene="aurora", fps_cap=30),
                taskbar=TaskbarConfig(
                    enabled=True,
                    mode="transparent",
                    dynamic_enabled=True,
                    desktop_mode="transparent",
                    window_mode="tint",
                    maximized_mode="acrylic",
                    fullscreen_action="hide",
                ),
                topbar=TopBarConfig(enabled=True, mode="overlap", show_metrics=True),
            ),
            AppConfig(
                active_profile="Minimal",
                wallpaper=WallpaperConfig(enabled=True, mode="scene", scene="gradient_pulse", fps_cap=15),
                taskbar=TaskbarConfig(
                    enabled=True,
                    mode="transparent",
                    dynamic_enabled=True,
                    desktop_mode="transparent",
                    window_mode="tint",
                    maximized_mode="tint",
                    fullscreen_action="hide",
                ),
                topbar=TopBarConfig(enabled=False, mode="auto_hide", show_metrics=False),
            ),
            AppConfig(
                active_profile="Grid",
                wallpaper=WallpaperConfig(enabled=True, mode="scene", scene="grid_wave", fps_cap=30),
                taskbar=TaskbarConfig(
                    enabled=True,
                    mode="clear",
                    dynamic_enabled=True,
                    desktop_mode="clear",
                    window_mode="tint",
                    maximized_mode="acrylic",
                    fullscreen_action="hide",
                ),
                topbar=TopBarConfig(enabled=True, mode="always", show_metrics=True),
            ),
        ]
        for profile in builtins:
            self.save_profile(profile.active_profile, profile)

    def list_profiles(self) -> list[str]:
        self.profiles_dir.mkdir(parents=True, exist_ok=True)
        return sorted(p.stem for p in self.profiles_dir.glob("*.json"))

    def save_profile(self, name: str, cfg: AppConfig) -> Path:
        safe = validate_profile_name(name)
        payload = cfg.to_dict()
        payload["active_profile"] = safe
        target = self._profile_path(safe)
        atomic_write_json(target, payload)
        return target

    def load_profile(self, name: str) -> AppConfig:
        target = self._profile_path(name)
        if not target.exists():
            raise ValidationError(f"Profile '{name}' does not exist.")
        data, warning = load_json_safe(target)
        if data is None:
            raise ValidationError(warning or f"Profile '{name}' could not be loaded.")
        cfg = AppConfig.from_dict(data)
        cfg.active_profile = validate_profile_name(name)
        return cfg

    def delete_profile(self, name: str) -> None:
        target = self._profile_path(name)
        if is_reparse_or_symlink(target):
            raise ValidationError("Refusing to delete symlink profile file.")
        if target.exists():
            target.unlink()
