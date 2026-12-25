"""Mocked Win32 unit tests for 24H2 raised desktop, 23H2 sibling, detach, and taskbar."""

from __future__ import annotations

from unittest.mock import MagicMock

from windowcon.win32 import desktop


def test_embed_24h2_raised_desktop_and_detach(monkeypatch) -> None:
    fake_user32 = MagicMock()
    # Progman=100, SHELLDLL_DefView=200 (direct child of Progman -> Win11 24H2)
    fake_user32.FindWindowW.return_value = 100
    fake_user32.FindWindowExW.side_effect = lambda parent, _after, cls, _name: (
        200 if (parent == 100 and cls == "SHELLDLL_DefView") else 0
    )
    fake_user32.GetWindowLongPtrW.return_value = desktop.WS_POPUP
    fake_user32.SetParent.return_value = 100
    fake_user32.GetSystemMetrics.side_effect = lambda idx: {
        desktop.SM_XVIRTUALSCREEN: 0,
        desktop.SM_YVIRTUALSCREEN: 0,
        desktop.SM_CXVIRTUALSCREEN: 1920,
        desktop.SM_CYVIRTUALSCREEN: 1080,
    }.get(idx, 0)

    monkeypatch.setattr(desktop, "IS_WINDOWS", True)
    monkeypatch.setattr(desktop, "user32", fake_user32)

    res = desktop.embed_into_desktop(999, 0, 0, 1920, 1080)
    assert res.ok is True
    assert res.mode == "progman_raised"
    assert res.parent_hwnd == 100

    # Ensure WS_POPUP cleared and WS_CHILD set before SetParent
    style_call = fake_user32.SetWindowLongPtrW.call_args_list[0].args
    assert style_call[1] == desktop.GWL_STYLE
    assert (style_call[2] & desktop.WS_CHILD) != 0
    assert (style_call[2] & desktop.WS_POPUP) == 0

    # Detach restores WS_POPUP and clears WS_CHILD
    desktop.detach_from_desktop(999)
    fake_user32.SetParent.assert_called_with(999, None)


def test_embed_23h2_sibling_workerw(monkeypatch) -> None:
    fake_user32 = MagicMock()
    fake_user32.FindWindowW.return_value = 100
    fake_user32.FindWindowExW.side_effect = lambda parent, after, cls, _name: (
        300 if (parent is None and after == 50 and cls == "WorkerW") else 0
    )
    fake_user32.GetWindowLongPtrW.return_value = desktop.WS_POPUP
    fake_user32.SetParent.return_value = 300
    fake_user32.GetSystemMetrics.return_value = 0

    monkeypatch.setattr(desktop, "IS_WINDOWS", True)
    monkeypatch.setattr(desktop, "user32", fake_user32)
    monkeypatch.setattr(desktop, "_find_shell_defview", lambda _p: (50, 60))

    res = desktop.embed_into_desktop(999, 0, 0, 1920, 1080)
    assert res.ok is True
    assert res.mode == "workerw_sibling"
    assert res.parent_hwnd == 300


def test_apply_taskbar_accent_handles_missing_swca(monkeypatch) -> None:
    monkeypatch.setattr(desktop, "IS_WINDOWS", True)
    monkeypatch.setattr(desktop, "_HAS_SWCA", False)
    res = desktop.apply_taskbar_accent("blur", 0xAA000000)
    assert res.ok is False
    assert "not supported" in res.message.lower()


def test_apply_taskbar_accent_acrylic_nonzero_alpha(monkeypatch) -> None:
    fake_user32 = MagicMock()
    captured = {}

    def _fake_swca(hwnd, data_ptr):
        captured["hwnd"] = hwnd
        captured["called"] = True
        return True

    fake_user32.SetWindowCompositionAttribute.side_effect = _fake_swca
    monkeypatch.setattr(desktop, "IS_WINDOWS", True)
    monkeypatch.setattr(desktop, "_HAS_SWCA", True)
    monkeypatch.setattr(desktop, "user32", fake_user32)
    monkeypatch.setattr(desktop, "find_taskbar_hwnds", lambda: [111, 222])

    res = desktop.apply_taskbar_accent("acrylic", 0x00112233)
    assert res.ok is True
    assert res.windows_updated == 2


def test_set_windows_wallpaper_calls_spi(monkeypatch) -> None:
    fake_user32 = MagicMock()
    fake_user32.SystemParametersInfoW.return_value = True
    monkeypatch.setattr(desktop, "IS_WINDOWS", True)
    monkeypatch.setattr(desktop, "user32", fake_user32)

    assert desktop.set_windows_wallpaper(r"C:\test\aurora.png") is True
    fake_user32.SystemParametersInfoW.assert_called_once_with(
        desktop.SPI_SETDESKWALLPAPER,
        0,
        r"C:\test\aurora.png",
        desktop.SPIF_UPDATEINIFILE | desktop.SPIF_SENDCHANGE,
    )


def test_taskbar_clear_vs_transparent_distinct_alpha(monkeypatch) -> None:
    import ctypes

    fake_user32 = MagicMock()
    captured: dict[str, int] = {}

    def _capture(mode_name: str):
        def _fake_swca(_hwnd, data_ptr):
            data = ctypes.cast(data_ptr, ctypes.POINTER(desktop.WINDOWCOMPOSITIONATTRIBDATA)).contents
            pol = ctypes.cast(data.pvData, ctypes.POINTER(desktop.ACCENT_POLICY)).contents
            captured[mode_name] = int(pol.GradientColor)
            return True
        return _fake_swca

    monkeypatch.setattr(desktop, "IS_WINDOWS", True)
    monkeypatch.setattr(desktop, "_HAS_SWCA", True)
    monkeypatch.setattr(desktop, "user32", fake_user32)
    monkeypatch.setattr(desktop, "find_taskbar_hwnds", lambda: [111])

    fake_user32.SetWindowCompositionAttribute.side_effect = _capture("transparent")
    desktop.apply_taskbar_accent("transparent", 0xA0112233)
    fake_user32.SetWindowCompositionAttribute.side_effect = _capture("clear")
    desktop.apply_taskbar_accent("clear", 0xA0112233)

    assert captured["transparent"] == 0x01000000
    assert (captured["clear"] >> 24) == 0xA0
    assert (captured["clear"] & 0x00FFFFFF) == 0x112233
