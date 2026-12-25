"""Headless Qt UI tests for Custom — clean copy, zero default widgets, wallpaper gallery."""

from __future__ import annotations

import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from windowcon.core.config import ConfigStore
from windowcon.ui.main_window import MainWindow, build_app


def test_custom_ui_clean_and_universal_power(tmp_path: Path) -> None:
    build_app()
    store = ConfigStore(data_dir=tmp_path)
    win = MainWindow(store=store, enable_desktop=False)

    # Zero unsolicited widgets enabled by default
    assert not any(w.enabled for w in win.cfg.widgets.values())
    assert win._ov_wg_toggle.isChecked() is False

    # All 5 pages switch cleanly
    for idx in range(5):
        win._switch_view(idx)
        assert win._stack.currentIndex() == idx

    # Universal Deactivate / Activate
    win.set_engine_active(False)
    assert win.cfg.engine_active is False
    assert win._btn_universal.text() == "Activate"
    assert win._btn_pause.isEnabled() is False
    assert win._hero_subtitle.text() == "Off"
    assert win.windowTitle() == "Custom"

    win.set_engine_active(True)
    assert win.cfg.engine_active is True
    assert win._btn_universal.text() == "Deactivate"
    assert win._btn_pause.isEnabled() is True
    assert win._hero_subtitle.text() == ""
    assert not win._hero_subtitle.isVisible()
    assert not win._banner.isVisible()

    # Wallpaper dropdown has 6 scenes + Custom option at the bottom
    assert win._wp_scene_combo.count() == 7
    assert win._wp_scene_combo.itemData(6) == "__custom__"
    win._select_scene_and_apply("ocean_mist")
    assert win.cfg.wallpaper.scene == "ocean_mist"
    assert win._wp_scene_combo.currentData() == "ocean_mist"

    # Widgets dropdown switches active widget config card
    assert win._widget_picker.count() == 7
    win._widget_picker.setCurrentIndex(2)
    assert win._widget_stack.currentIndex() == 2

    # Custom widget survives tray hide/show toggle
    from windowcon.core.config import CustomWidgetSpec

    win.cfg.custom_widgets.append(
        CustomWidgetSpec(id="cw1", title="Hi", body="World", enabled=True, position="top_left")
    )
    win._sync_ui_from_config()
    assert win._ov_wg_toggle.isChecked() is True
    win._toggle_widgets_from_tray(False)
    assert win._ov_wg_toggle.isChecked() is False
    win._toggle_widgets_from_tray(True)
    assert win._ov_wg_toggle.isChecked() is True
    assert len(win.cfg.custom_widgets) == 1
    assert win.cfg.widgets["clock"].enabled is False  # did not forcibly enable clock

    # Transparent taskbar mode works and stays in sync
    win._on_taskbar_mode_clicked("transparent")
    assert win._tb_enabled.isChecked() is True
    assert win._tb_seg.current_key() == "transparent"

    # Taskbar segmented controls stay in sync
    win._on_taskbar_mode_clicked("blur")
    assert win._tb_enabled.isChecked() is True
    assert win._ov_tb_toggle.isChecked() is True
    assert win._tb_seg.current_key() == "blur"
    win._on_taskbar_mode_clicked("default")
    assert win._tb_enabled.isChecked() is False
    assert win._ov_tb_toggle.isChecked() is False

    # Settings global FPS cap updates Overview metric immediately
    win._st_fps_spin.setValue(18)
    assert "18 FPS" in win._lbl_fps_state.text()

    # Pause toggles cleanly
    win.toggle_pause()
    assert win._manual_paused is True
    assert "Resume" in win._btn_pause.text()

    # Plain text on banner prevents HTML injection
    win._show_banner("<b>not bold</b>", level="info")
    assert "<b>not bold</b>" in win._banner_label.text()

    win.safe_quit()
