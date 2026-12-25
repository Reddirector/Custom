"""Tests for TranslucentTB-style dynamic taskbar rules and config round-trip."""

from __future__ import annotations

from unittest.mock import patch

from windowcon.core.config import AppConfig, TaskbarConfig
from windowcon.taskbar.controller import TaskbarController, resolve_dynamic_taskbar_action
from windowcon.win32.desktop import TaskbarResult


def test_dynamic_taskbar_resolver_states() -> None:
    cfg = TaskbarConfig(
        enabled=True,
        dynamic_enabled=True,
        desktop_mode="transparent",
        window_mode="tint",
        maximized_mode="acrylic",
        fullscreen_action="hide",
        show_on_hover=True,
    )
    assert resolve_dynamic_taskbar_action(cfg, "desktop") == ("transparent", False)
    assert resolve_dynamic_taskbar_action(cfg, "window") == ("tint", False)
    assert resolve_dynamic_taskbar_action(cfg, "maximized") == ("acrylic", False)
    assert resolve_dynamic_taskbar_action(cfg, "fullscreen") == ("transparent", True)
    assert resolve_dynamic_taskbar_action(cfg, "fullscreen", cursor_at_bottom=True) == (
        "transparent",
        False,
    )
    cfg.show_on_hover = False
    assert resolve_dynamic_taskbar_action(cfg, "fullscreen", cursor_at_bottom=True) == (
        "transparent",
        True,
    )


def test_taskbar_config_dynamic_roundtrip_and_sanitization() -> None:
    cfg = AppConfig.from_dict(
        {
            "taskbar": {
                "enabled": True,
                "dynamic_enabled": True,
                "desktop_mode": "transparent",
                "window_mode": "INVALID_MODE",
                "maximized_mode": "blur",
                "fullscreen_action": "hide",
                "show_on_hover": False,
            }
        }
    )
    assert cfg.taskbar.dynamic_enabled is True
    assert cfg.taskbar.desktop_mode == "transparent"
    assert cfg.taskbar.window_mode == "tint"  # invalid falls back safely
    assert cfg.taskbar.maximized_mode == "blur"
    assert cfg.taskbar.fullscreen_action == "hide"
    assert cfg.taskbar.show_on_hover is False


def test_controller_apply_context_hides_and_restores() -> None:
    cfg = TaskbarConfig(enabled=True, dynamic_enabled=True, fullscreen_action="hide")
    ctrl = TaskbarController()
    with (
        patch("windowcon.taskbar.controller.set_taskbar_visible") as mock_vis,
        patch(
            "windowcon.taskbar.controller.apply_taskbar_accent",
            return_value=TaskbarResult(True, 1, "OK"),
        ) as mock_accent,
        patch(
            "windowcon.taskbar.controller.restore_taskbar_default",
            return_value=TaskbarResult(True, 1, "Default"),
        ) as mock_restore,
    ):
        ctrl.apply_context(cfg, "desktop")
        mock_accent.assert_called_once()
        ctrl.apply_context(cfg, "fullscreen")
        mock_vis.assert_called_with(False)
        assert ctrl.hidden is True
        ctrl.restore()
        mock_vis.assert_called_with(True)
        mock_restore.assert_called_once()
        assert ctrl.hidden is False
