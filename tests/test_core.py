"""Unit tests for WindowCon core config, security validation, power policy, and taskbar logic."""

from __future__ import annotations

from pathlib import Path

import pytest

from windowcon.core.config import (
    AppConfig,
    ConfigStore,
    SettingsConfig,
    TaskbarConfig,
    atomic_write_json,
    load_json_safe,
)
from windowcon.core.power_policy import PowerSnapshot, evaluate_pause_state
from windowcon.core.validation import (
    MAX_CONFIG_JSON_BYTES,
    ValidationError,
    classify_media_kind,
    clamp_float,
    clamp_int,
    pack_abgr,
    sanitize_note_text,
    validate_hex_color,
    validate_media_path,
    validate_profile_name,
)
from windowcon.taskbar.controller import TaskbarController


def test_clamp_and_hex_guards() -> None:
    assert clamp_int(999, 10, 60, 30) == 60
    assert clamp_int(True, 10, 60, 30) == 30
    assert clamp_int("bad", 10, 60, 30) == 30
    assert clamp_float(float("nan"), 0.2, 1.0, 0.8) == 0.8
    assert clamp_float(float("inf"), 0.2, 1.0, 0.8) == 0.8
    assert clamp_float(float("-inf"), 0.2, 1.0, 0.8) == 0.8
    assert clamp_float(5.0, 0.2, 1.0, 0.8) == 1.0
    assert validate_hex_color("#2563eb") == "#2563EB"
    assert validate_hex_color("not-a-color", "#000000") == "#000000"


def test_pack_abgr_byte_order() -> None:
    assert pack_abgr("#112233", 0xAA) == 0xAA332211


def test_profile_name_rejects_traversal_and_reserved() -> None:
    assert validate_profile_name("Gaming Setup 1") == "Gaming Setup 1"
    for bad in ("../evil", "a/b", "a\\b", "", "name..dot", "CON", "NUL.txt", "trail.", "COM1"):
        with pytest.raises(ValidationError):
            validate_profile_name(bad)


def test_media_path_blocks_unc_ads_reserved_and_extensions(tmp_path: Path) -> None:
    good = tmp_path / "loop.mp4"
    good.write_bytes(b"fake")
    resolved = validate_media_path(good, require_exists=True)
    assert resolved == good.resolve()
    assert classify_media_kind(resolved) == "video"

    exe = tmp_path / "bad.exe"
    exe.write_bytes(b"MZ")
    with pytest.raises(ValidationError):
        validate_media_path(exe, require_exists=True)

    for bad in (
        "../escape.mp4",
        "loop.mp4\x00.exe",
        r"\\attacker\share\video.mp4",
        "//attacker/share/bg.jpg",
        r"C:\folder\file:stream.mp4",
        r"C:\folder\CON.mp4",
    ):
        with pytest.raises(ValidationError):
            validate_media_path(bad, require_exists=False)


def test_sanitize_note_text() -> None:
    assert "\x07" not in sanitize_note_text("hello\x07world\nline2")
    assert len(sanitize_note_text("a" * 900, max_len=500)) == 500


def test_load_json_safe_rejects_oversized_file(tmp_path: Path) -> None:
    big = tmp_path / "huge.json"
    big.write_bytes(b"{" + b" " * (MAX_CONFIG_JSON_BYTES + 10) + b"}")
    data, warning = load_json_safe(big)
    assert data is None
    assert warning is not None and "exceeds" in warning


def test_config_store_atomic_and_corrupt_recovery(tmp_path: Path) -> None:
    store = ConfigStore(data_dir=tmp_path)
    cfg = store.load()
    assert isinstance(cfg, AppConfig)
    assert len(store.list_profiles()) >= 3

    cfg.wallpaper.fps_cap = 24
    store.save(cfg)
    assert store.load().wallpaper.fps_cap == 24

    store.config_path.write_text("{not valid json", encoding="utf-8")
    recovered = store.load()
    assert isinstance(recovered, AppConfig)
    assert store.last_warning is not None
    assert any(tmp_path.glob("config.corrupt-*.bak"))


def test_config_schema_clamps_malicious_values() -> None:
    cfg = AppConfig.from_dict(
        {
            "active_profile": "../../hack",
            "wallpaper": {"fps_cap": 9999, "scene": "unknown", "media_path": "evil.exe"},
            "taskbar": {"mode": "inject", "alpha": -50, "color_hex": "red"},
            "widgets": {"clock": {"opacity": 0.01}},
            "settings": {"metrics_poll_ms": 1, "global_fps_cap": 500},
        }
    )
    assert cfg.active_profile == "Midnight"
    assert cfg.wallpaper.fps_cap == 60
    assert cfg.wallpaper.scene == "aurora"
    assert cfg.wallpaper.media_path == ""
    assert cfg.taskbar.mode == "default"
    assert cfg.taskbar.alpha == 0
    assert cfg.taskbar.color_hex == "#0E1116"
    assert cfg.widgets["clock"].opacity == 0.35
    assert cfg.widgets["clock"].enabled is False
    assert cfg.settings.metrics_poll_ms == 1000
    assert cfg.settings.global_fps_cap == 60


def test_power_policy_priority() -> None:
    settings = SettingsConfig(
        pause_on_fullscreen=True, pause_on_battery=True, pause_on_battery_saver=True
    )
    assert evaluate_pause_state(PowerSnapshot(manual_paused=True), settings).reason == "manual"
    assert (
        evaluate_pause_state(PowerSnapshot(fullscreen_active=True, on_battery=True), settings).reason
        == "fullscreen"
    )
    assert (
        evaluate_pause_state(PowerSnapshot(battery_saver=True, on_battery=True), settings).reason
        == "battery_saver"
    )
    assert evaluate_pause_state(PowerSnapshot(on_battery=True), settings).reason == "battery"
    assert not evaluate_pause_state(PowerSnapshot(), settings).paused


def test_atomic_write_json_roundtrip(tmp_path: Path) -> None:
    target = tmp_path / "nested" / "data.json"
    atomic_write_json(target, {"ok": True})
    assert target.exists()


def test_taskbar_controller_default_restores() -> None:
    ctrl = TaskbarController()
    res = ctrl.apply(TaskbarConfig(enabled=False, mode="default"))
    assert ctrl.active is False
    assert isinstance(res.message, str)
