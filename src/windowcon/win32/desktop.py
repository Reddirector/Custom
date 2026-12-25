"""Safe out-of-process Win32 helpers for Windows 10/11 desktop integration.

Handles:
- Progman / WorkerW wallpaper hosting (Win11 24H2/25H2 raised desktop & legacy 23H2 sibling)
- Safe taskbar accent styling (SetWindowCompositionAttribute, zero DLL injection)
- Distinct Transparent vs Clear taskbar modes
- Reading/restoring original Windows desktop wallpaper (SPI_GETDESKWALLPAPER / SPI_SETDESKWALLPAPER)
- WinRT Lock Screen image setter (non-blocking ready, zero console flash)
- Hardened fullscreen & battery / battery-saver detection (filters cloaked/shell/tool windows)
- TaskbarCreated registered message ID for Explorer restart recovery
"""

from __future__ import annotations

import ctypes
from ctypes import wintypes
from dataclasses import dataclass
import os
import subprocess
import sys

from windowcon.core.power_policy import PowerSnapshot

IS_WINDOWS = sys.platform == "win32"

# Win32 constants
PROGMAN_SPAWN_WORKERW = 0x052C
SMTO_ABORTIFHUNG = 0x0002
WS_CHILD = 0x40000000
WS_POPUP = 0x80000000
WS_CAPTION = 0x00C00000
WS_EX_LAYERED = 0x00080000
WS_EX_TRANSPARENT = 0x00000020
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_NOACTIVATE = 0x08000000
LWA_ALPHA = 0x00000002
SW_HIDE = 0
SWP_NOSIZE = 0x0001
SWP_NOMOVE = 0x0002
SWP_NOZORDER = 0x0004
SWP_NOACTIVATE = 0x0010
SWP_FRAMECHANGED = 0x0020
SWP_SHOWWINDOW = 0x0040
GWL_STYLE = -16
GWL_EXSTYLE = -20
SM_XVIRTUALSCREEN = 76
SM_YVIRTUALSCREEN = 77
SM_CXVIRTUALSCREEN = 78
SM_CYVIRTUALSCREEN = 79
MONITOR_DEFAULTTONEAREST = 2
MONITOR_DEFAULTTOPRIMARY = 1
WM_ENDSESSION = 0x0016
DWMWA_CLOAKED = 14

SPI_SETDESKWALLPAPER = 20
SPI_GETDESKWALLPAPER = 115
SPIF_UPDATEINIFILE = 0x01
SPIF_SENDCHANGE = 0x02

# Taskbar accent constants
WCA_ACCENT_POLICY = 19
ACCENT_DISABLED = 0
ACCENT_ENABLE_GRADIENT = 1
ACCENT_ENABLE_TRANSPARENTGRADIENT = 2
ACCENT_ENABLE_BLURBEHIND = 3
ACCENT_ENABLE_ACRYLICBLURBEHIND = 4
ACCENT_ENABLE_HOSTBACKDROP = 5

TASKBAR_MODE_TO_ACCENT = {
    "default": ACCENT_DISABLED,
    "transparent": ACCENT_ENABLE_TRANSPARENTGRADIENT,
    "clear": ACCENT_ENABLE_TRANSPARENTGRADIENT,
    "blur": ACCENT_ENABLE_BLURBEHIND,
    "acrylic": ACCENT_ENABLE_ACRYLICBLURBEHIND,
    "tint": ACCENT_ENABLE_GRADIENT,
}

HOST_MODE_LABELS = {
    "workerw_child": "Live",
    "workerw_sibling": "Live",
    "progman_raised": "Live",
    "fallback": "Standard",
}

_SHELL_IGNORE_CLASSES = frozenset(
    {
        "Progman",
        "WorkerW",
        "Shell_TrayWnd",
        "Shell_SecondaryTrayWnd",
        "Windows.UI.Core.CoreWindow",
        "XamlExplorerHostIslandWindow",
        "MultitaskingViewFrame",
        "",
    }
)

_HAS_SWCA = False
_HAS_DWM = False
if IS_WINDOWS:
    user32 = ctypes.windll.user32
    kernel32 = ctypes.windll.kernel32
    shell32 = ctypes.windll.shell32
    try:
        dwmapi = ctypes.windll.dwmapi
        _HAS_DWM = True
    except Exception:
        dwmapi = None  # type: ignore[assignment]

    WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    class ACCENT_POLICY(ctypes.Structure):
        _fields_ = [
            ("AccentState", ctypes.c_int),
            ("AccentFlags", ctypes.c_uint),
            ("GradientColor", ctypes.c_uint32),
            ("AnimationId", ctypes.c_int),
        ]

    class WINDOWCOMPOSITIONATTRIBDATA(ctypes.Structure):
        _fields_ = [
            ("Attrib", ctypes.c_int),
            ("pvData", ctypes.c_void_p),
            ("cbData", ctypes.c_size_t),
        ]

    class SYSTEM_POWER_STATUS(ctypes.Structure):
        _fields_ = [
            ("ACLineStatus", ctypes.c_ubyte),
            ("BatteryFlag", ctypes.c_ubyte),
            ("BatteryLifePercent", ctypes.c_ubyte),
            ("SystemStatusFlag", ctypes.c_ubyte),
            ("BatteryLifeTime", ctypes.c_ulong),
            ("BatteryFullLifeTime", ctypes.c_ulong),
        ]

    class MONITORINFO(ctypes.Structure):
        _fields_ = [
            ("cbSize", wintypes.DWORD),
            ("rcMonitor", wintypes.RECT),
            ("rcWork", wintypes.RECT),
            ("dwFlags", wintypes.DWORD),
        ]

    class POINT(ctypes.Structure):
        _fields_ = [("x", wintypes.LONG), ("y", wintypes.LONG)]

    class LASTINPUTINFO(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.UINT), ("dwTime", wintypes.DWORD)]

    user32.FindWindowW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR]
    user32.FindWindowW.restype = wintypes.HWND
    user32.FindWindowExW.argtypes = [
        wintypes.HWND,
        wintypes.HWND,
        wintypes.LPCWSTR,
        wintypes.LPCWSTR,
    ]
    user32.FindWindowExW.restype = wintypes.HWND
    user32.IsWindow.argtypes = [wintypes.HWND]
    user32.IsWindow.restype = wintypes.BOOL
    user32.IsWindowVisible.argtypes = [wintypes.HWND]
    user32.IsWindowVisible.restype = wintypes.BOOL
    user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
    user32.ShowWindow.restype = wintypes.BOOL
    user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    user32.GetWindowThreadProcessId.restype = wintypes.DWORD
    user32.SetParent.argtypes = [wintypes.HWND, wintypes.HWND]
    user32.SetParent.restype = wintypes.HWND
    user32.SetWindowPos.argtypes = [
        wintypes.HWND,
        wintypes.HWND,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_uint,
    ]
    user32.SetWindowPos.restype = wintypes.BOOL
    user32.SetLayeredWindowAttributes.argtypes = [
        wintypes.HWND,
        wintypes.COLORREF,
        ctypes.c_ubyte,
        wintypes.DWORD,
    ]
    user32.SetLayeredWindowAttributes.restype = wintypes.BOOL
    user32.SendMessageTimeoutW.argtypes = [
        wintypes.HWND,
        wintypes.UINT,
        wintypes.WPARAM,
        wintypes.LPARAM,
        wintypes.UINT,
        wintypes.UINT,
        ctypes.POINTER(ctypes.c_size_t),
    ]
    user32.SendMessageTimeoutW.restype = ctypes.c_ssize_t
    user32.EnumWindows.argtypes = [WNDENUMPROC, wintypes.LPARAM]
    user32.EnumWindows.restype = wintypes.BOOL
    user32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    user32.GetClassNameW.restype = ctypes.c_int
    user32.GetForegroundWindow.argtypes = []
    user32.GetForegroundWindow.restype = wintypes.HWND
    user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
    user32.GetWindowRect.restype = wintypes.BOOL
    user32.MonitorFromWindow.argtypes = [wintypes.HWND, wintypes.DWORD]
    user32.MonitorFromWindow.restype = wintypes.HMONITOR
    user32.MonitorFromPoint.argtypes = [POINT, wintypes.DWORD]
    user32.MonitorFromPoint.restype = wintypes.HMONITOR
    user32.GetMonitorInfoW.argtypes = [wintypes.HMONITOR, ctypes.POINTER(MONITORINFO)]
    user32.GetMonitorInfoW.restype = wintypes.BOOL
    user32.GetSystemMetrics.argtypes = [ctypes.c_int]
    user32.GetSystemMetrics.restype = ctypes.c_int
    user32.RegisterWindowMessageW.argtypes = [wintypes.LPCWSTR]
    user32.RegisterWindowMessageW.restype = wintypes.UINT
    user32.GetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int]
    user32.GetWindowLongPtrW.restype = ctypes.c_ssize_t
    user32.SetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_ssize_t]
    user32.SetWindowLongPtrW.restype = ctypes.c_ssize_t
    user32.SystemParametersInfoW.argtypes = [
        wintypes.UINT,
        wintypes.UINT,
        wintypes.LPWSTR,
        wintypes.UINT,
    ]
    user32.SystemParametersInfoW.restype = wintypes.BOOL

    _swca = getattr(user32, "SetWindowCompositionAttribute", None)
    if _swca is not None:
        _swca.argtypes = [wintypes.HWND, ctypes.POINTER(WINDOWCOMPOSITIONATTRIBDATA)]
        _swca.restype = wintypes.BOOL
        _HAS_SWCA = True

    if _HAS_DWM and dwmapi is not None:
        dwmapi.DwmGetWindowAttribute.argtypes = [
            wintypes.HWND,
            wintypes.DWORD,
            ctypes.c_void_p,
            wintypes.DWORD,
        ]
        dwmapi.DwmGetWindowAttribute.restype = ctypes.c_long

    shell32.SHQueryUserNotificationState.argtypes = [ctypes.POINTER(ctypes.c_int)]
    shell32.SHQueryUserNotificationState.restype = ctypes.c_long
    kernel32.GetSystemPowerStatus.argtypes = [ctypes.POINTER(SYSTEM_POWER_STATUS)]
    kernel32.GetSystemPowerStatus.restype = wintypes.BOOL
    user32.GetLastInputInfo.argtypes = [ctypes.POINTER(LASTINPUTINFO)]
    user32.GetLastInputInfo.restype = wintypes.BOOL
    kernel32.GetTickCount.argtypes = []
    kernel32.GetTickCount.restype = wintypes.DWORD


@dataclass(frozen=True)
class EmbedResult:
    ok: bool
    mode: str  # "workerw_child" | "workerw_sibling" | "progman_raised" | "fallback"
    message: str
    parent_hwnd: int = 0


@dataclass(frozen=True)
class TaskbarResult:
    ok: bool
    windows_updated: int
    message: str


def register_taskbar_created_message() -> int:
    if not IS_WINDOWS:
        return 0
    return int(user32.RegisterWindowMessageW("TaskbarCreated"))


def is_window_valid(hwnd: int) -> bool:
    if not IS_WINDOWS or not hwnd:
        return False
    return bool(user32.IsWindow(hwnd))


def get_virtual_screen_rect() -> tuple[int, int, int, int]:
    if not IS_WINDOWS:
        return (0, 0, 1920, 1080)
    left = user32.GetSystemMetrics(SM_XVIRTUALSCREEN)
    top = user32.GetSystemMetrics(SM_YVIRTUALSCREEN)
    width = user32.GetSystemMetrics(SM_CXVIRTUALSCREEN)
    height = user32.GetSystemMetrics(SM_CYVIRTUALSCREEN)
    return (left, top, max(1, width), max(1, height))


def get_primary_monitor_physical_rect() -> tuple[int, int, int, int]:
    if not IS_WINDOWS:
        return (0, 0, 1920, 1080)
    mon = user32.MonitorFromPoint(POINT(0, 0), MONITOR_DEFAULTTOPRIMARY)
    if mon:
        info = MONITORINFO()
        info.cbSize = ctypes.sizeof(MONITORINFO)
        if user32.GetMonitorInfoW(mon, ctypes.byref(info)):
            r = info.rcMonitor
            return (r.left, r.top, max(1, r.right - r.left), max(1, r.bottom - r.top))
    return get_virtual_screen_rect()


def _parent_relative_origin(parent_hwnd: int, phys_x: int, phys_y: int) -> tuple[int, int]:
    if IS_WINDOWS and parent_hwnd:
        pr = wintypes.RECT()
        if user32.GetWindowRect(parent_hwnd, ctypes.byref(pr)):
            return (phys_x - pr.left, phys_y - pr.top)
    virt_left, virt_top, _, _ = get_virtual_screen_rect()
    return (phys_x - virt_left, phys_y - virt_top)


def position_child_physical(
    hwnd: int,
    phys_x: int,
    phys_y: int,
    phys_w: int,
    phys_h: int,
    *,
    parent_hwnd: int = 0,
    show: bool = True,
) -> None:
    if not IS_WINDOWS or not hwnd:
        return
    rel_x, rel_y = _parent_relative_origin(parent_hwnd, phys_x, phys_y)
    flags = SWP_NOACTIVATE | (SWP_SHOWWINDOW if show else 0)
    progman = user32.FindWindowW("Progman", None)
    if progman and (not parent_hwnd or parent_hwnd == progman):
        defview = user32.FindWindowExW(progman, None, "SHELLDLL_DefView", None)
        if defview:
            user32.SetWindowPos(hwnd, defview, rel_x, rel_y, phys_w, phys_h, flags)
            return
    user32.SetWindowPos(hwnd, None, rel_x, rel_y, phys_w, phys_h, flags | SWP_NOZORDER)


def _get_class_name(hwnd: int) -> str:
    if not IS_WINDOWS or not hwnd:
        return ""
    buf = ctypes.create_unicode_buffer(256)
    length = user32.GetClassNameW(hwnd, buf, 256)
    return buf.value[:length] if length > 0 else ""


def _find_shell_defview(progman: int) -> tuple[int | None, int | None]:
    defview = user32.FindWindowExW(progman, None, "SHELLDLL_DefView", None)
    if defview:
        return progman, defview

    found: list[tuple[int, int]] = []

    def _callback(hwnd: int, _lparam: int) -> bool:
        dv = user32.FindWindowExW(hwnd, None, "SHELLDLL_DefView", None)
        if dv:
            found.append((hwnd, dv))
            return False
        return True

    user32.EnumWindows(WNDENUMPROC(_callback), 0)
    if found:
        return found[0]
    return None, None


def _prepare_child_style(hwnd: int, *, layered: bool = False) -> None:
    style = user32.GetWindowLongPtrW(hwnd, GWL_STYLE)
    new_style = (style & ~WS_POPUP) | WS_CHILD
    user32.SetWindowLongPtrW(hwnd, GWL_STYLE, new_style)
    ex_style = user32.GetWindowLongPtrW(hwnd, GWL_EXSTYLE)
    new_ex = ex_style | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE
    if layered:
        new_ex |= WS_EX_LAYERED | WS_EX_TRANSPARENT
    user32.SetWindowLongPtrW(hwnd, GWL_EXSTYLE, new_ex)
    if layered:
        user32.SetLayeredWindowAttributes(hwnd, 0, 255, LWA_ALPHA)
    user32.SetWindowPos(
        hwnd,
        None,
        0,
        0,
        0,
        0,
        SWP_FRAMECHANGED | SWP_NOMOVE | SWP_NOSIZE | SWP_NOZORDER | SWP_NOACTIVATE,
    )


def _restore_top_level_style(hwnd: int) -> None:
    style = user32.GetWindowLongPtrW(hwnd, GWL_STYLE)
    new_style = (style & ~WS_CHILD) | WS_POPUP
    user32.SetWindowLongPtrW(hwnd, GWL_STYLE, new_style)
    user32.SetWindowPos(
        hwnd,
        None,
        0,
        0,
        0,
        0,
        SWP_FRAMECHANGED | SWP_NOMOVE | SWP_NOSIZE | SWP_NOZORDER | SWP_NOACTIVATE,
    )


def embed_into_desktop(
    hwnd: int,
    phys_x: int,
    phys_y: int,
    phys_w: int,
    phys_h: int,
    *,
    show: bool = True,
) -> EmbedResult:
    """Attach a raster QWidget window behind desktop icons (Win11 24H2/25H2 & legacy 23H2)."""
    if not IS_WINDOWS:
        return EmbedResult(False, "fallback", "Desktop background mode is Windows-only.")
    if not hwnd:
        return EmbedResult(False, "fallback", "Could not initialize wallpaper window.")

    progman = user32.FindWindowW("Progman", None)
    if not progman:
        return EmbedResult(False, "fallback", "Using standard desktop background mode.")

    res = ctypes.c_size_t(0)
    user32.SendMessageTimeoutW(
        progman, PROGMAN_SPAWN_WORKERW, 0x0D, 0x1, SMTO_ABORTIFHUNG, 1000, ctypes.byref(res)
    )
    host, defview = _find_shell_defview(progman)
    if not (host and defview):
        user32.SendMessageTimeoutW(
            progman, PROGMAN_SPAWN_WORKERW, 0, 0, SMTO_ABORTIFHUNG, 1000, ctypes.byref(res)
        )
        host, defview = _find_shell_defview(progman)

    swp_flags = SWP_NOACTIVATE | (SWP_SHOWWINDOW if show else 0)

    if host and defview:
        # Case A: Win11 24H2 / 25H2 Raised Desktop (builds 26100–26300)
        # Our canvas is a pure RasterSurface QWidget (QVideoSink + QPainter), so
        # WS_EX_LAYERED + LWA_ALPHA=255 composites cleanly between icons and WorkerW.
        if host == progman:
            _prepare_child_style(hwnd, layered=True)
            parent = user32.SetParent(hwnd, progman)
            if parent:
                rel_x, rel_y = _parent_relative_origin(progman, phys_x, phys_y)
                user32.SetWindowPos(hwnd, defview, rel_x, rel_y, phys_w, phys_h, swp_flags)
                return EmbedResult(
                    True,
                    "progman_raised",
                    "Live wallpaper attached.",
                    parent_hwnd=int(progman),
                )
            _restore_top_level_style(hwnd)

        # Case B: Legacy Win10 / Win11 23H2 sibling WorkerW
        sibling_workerw = user32.FindWindowExW(None, host, "WorkerW", None)
        if sibling_workerw:
            _prepare_child_style(hwnd, layered=False)
            parent = user32.SetParent(hwnd, sibling_workerw)
            if parent:
                rel_x, rel_y = _parent_relative_origin(sibling_workerw, phys_x, phys_y)
                user32.SetWindowPos(hwnd, None, rel_x, rel_y, phys_w, phys_h, swp_flags)
                return EmbedResult(
                    True,
                    "workerw_sibling",
                    "Live wallpaper attached.",
                    parent_hwnd=int(sibling_workerw),
                )
            _restore_top_level_style(hwnd)

    # Case C: Fallback direct child WorkerW under Progman
    child_workerw = user32.FindWindowExW(progman, None, "WorkerW", None)
    if child_workerw:
        _prepare_child_style(hwnd, layered=False)
        parent = user32.SetParent(hwnd, child_workerw)
        if parent:
            rel_x, rel_y = _parent_relative_origin(child_workerw, phys_x, phys_y)
            user32.SetWindowPos(hwnd, None, rel_x, rel_y, phys_w, phys_h, swp_flags)
            return EmbedResult(
                True,
                "workerw_child",
                "Live wallpaper attached.",
                parent_hwnd=int(child_workerw),
            )
        _restore_top_level_style(hwnd)

    return EmbedResult(
        False,
        "fallback",
        "Using standard desktop mode (another desktop tool may be active).",
    )


def detach_from_desktop(hwnd: int) -> None:
    """Safely hide, detach, and restore top-level style before closing."""
    if not IS_WINDOWS or not hwnd or not is_window_valid(hwnd):
        return
    try:
        user32.ShowWindow(hwnd, SW_HIDE)
        user32.SetParent(hwnd, None)
        _restore_top_level_style(hwnd)
    except Exception:
        pass


def find_taskbar_hwnds() -> list[int]:
    if not IS_WINDOWS:
        return []
    hwnds: list[int] = []
    primary = user32.FindWindowW("Shell_TrayWnd", None)
    if primary:
        hwnds.append(primary)

    def _callback(hwnd: int, _lparam: int) -> bool:
        if _get_class_name(hwnd) == "Shell_SecondaryTrayWnd":
            hwnds.append(hwnd)
        return True

    user32.EnumWindows(WNDENUMPROC(_callback), 0)
    return hwnds


def apply_taskbar_accent(mode: str, abgr_color: int) -> TaskbarResult:
    """Apply out-of-process ACCENT_POLICY to primary and secondary taskbars."""
    if not IS_WINDOWS:
        return TaskbarResult(False, 0, "Taskbar styling is Windows-only.")
    if not _HAS_SWCA:
        return TaskbarResult(False, 0, "Taskbar styling is not supported on this Windows version.")
    hwnds = find_taskbar_hwnds()
    if not hwnds:
        return TaskbarResult(False, 0, "Taskbar not found.")

    state = TASKBAR_MODE_TO_ACCENT.get(mode, ACCENT_DISABLED)
    flags = 0 if state == ACCENT_DISABLED else 2
    color = 0 if state == ACCENT_DISABLED else (abgr_color & 0xFFFFFFFF)
    if mode == "transparent":
        # True transparent taskbar (near-zero alpha, no tint)
        color = 0x01000000
    elif mode == "clear":
        # Distinct Clear mode: honors user's color & strength with translucent alpha
        alpha = max(0x18, min(0xB0, (color >> 24) or 0x50))
        color = (alpha << 24) | (color & 0x00FFFFFF)
    elif state == ACCENT_ENABLE_ACRYLICBLURBEHIND and (color >> 24) == 0:
        color = (0x01 << 24) | (color & 0x00FFFFFF)

    policy = ACCENT_POLICY(
        AccentState=state,
        AccentFlags=flags,
        GradientColor=color,
        AnimationId=0,
    )
    data = WINDOWCOMPOSITIONATTRIBDATA(
        Attrib=WCA_ACCENT_POLICY,
        pvData=ctypes.cast(ctypes.pointer(policy), ctypes.c_void_p),
        cbData=ctypes.sizeof(policy),
    )

    updated = 0
    for hwnd in hwnds:
        if user32.SetWindowCompositionAttribute(hwnd, ctypes.byref(data)):
            updated += 1

    if updated == 0:
        return TaskbarResult(False, 0, "Windows blocked this taskbar style.")
    if mode == "default":
        return TaskbarResult(True, updated, "Default")
    return TaskbarResult(True, updated, "Applied (Windows 11 may limit custom bar effects).")


def restore_taskbar_default() -> TaskbarResult:
    set_taskbar_visible(True)
    return apply_taskbar_accent("default", 0)


SW_HIDE = 0
SW_SHOWNA = 8


def set_taskbar_visible(visible: bool) -> bool:
    """Safely hide or restore native Windows taskbar windows (always restorable)."""
    if not IS_WINDOWS:
        return False
    hwnds = find_taskbar_hwnds()
    if not hwnds:
        return False
    cmd = SW_SHOWNA if visible else SW_HIDE
    ok = False
    for hwnd in hwnds:
        try:
            user32.ShowWindow(hwnd, cmd)
            ok = True
        except Exception:
            continue
    return ok


def query_taskbar_context() -> str:
    """Return dynamic taskbar context: 'fullscreen' | 'maximized' | 'window' | 'desktop'."""
    if not IS_WINDOWS:
        return "desktop"
    try:
        state = ctypes.c_int(0)
        hr = shell32.SHQueryUserNotificationState(ctypes.byref(state))
        if hr == 0 and state.value in (3, 4):  # D3D_FULLSCREEN, PRESENTATION_MODE
            return "fullscreen"
    except Exception:
        pass

    if _is_foreground_fullscreen():
        return "fullscreen"

    hwnd = user32.GetForegroundWindow()
    if hwnd and user32.IsWindowVisible(hwnd) and not _is_window_cloaked(hwnd):
        pid = wintypes.DWORD(0)
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if pid.value != os.getpid():
            cls = _get_class_name(hwnd)
            if cls not in _SHELL_IGNORE_CLASSES:
                ex_style = user32.GetWindowLongPtrW(hwnd, GWL_EXSTYLE)
                if not (ex_style & (WS_EX_TOOLWINDOW | WS_EX_TRANSPARENT)):
                    if user32.IsZoomed(hwnd):
                        return "maximized"
                    if not user32.IsIconic(hwnd):
                        return "window"
    return "desktop"


def get_windows_wallpaper() -> str:
    """Read the user's current static Windows desktop wallpaper path."""
    if not IS_WINDOWS:
        return ""
    buf = ctypes.create_unicode_buffer(520)
    if user32.SystemParametersInfoW(SPI_GETDESKWALLPAPER, 520, buf, 0):
        return buf.value
    return ""


def set_windows_wallpaper(image_path: str) -> bool:
    """Apply a local image file directly as the real Windows desktop wallpaper."""
    if not IS_WINDOWS or not image_path:
        return False
    return bool(
        user32.SystemParametersInfoW(
            SPI_SETDESKWALLPAPER,
            0,
            str(image_path),
            SPIF_UPDATEINIFILE | SPIF_SENDCHANGE,
        )
    )


def set_windows_lock_screen(image_path: str) -> tuple[bool, str]:
    """Apply a local image directly to the real Windows 10/11 Lock Screen via WinRT."""
    if not IS_WINDOWS or not image_path:
        return False, "Lock screen setting is Windows-only."

    ps_script = (
        "$ErrorActionPreference = 'Stop'; "
        "$p = $env:CUSTOM_LOCK_IMG; "
        "Add-Type -AssemblyName System.Runtime.WindowsRuntime; "
        "$asTaskG = ([System.WindowsRuntimeSystemExtensions].GetMethods() | "
        "Where-Object { $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 "
        "-and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' })[0]; "
        "$asTaskA = ([System.WindowsRuntimeSystemExtensions].GetMethods() | "
        "Where-Object { $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 "
        "-and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncAction' })[0]; "
        "[Windows.Storage.StorageFile, Windows.Storage, ContentType = WindowsRuntime] | Out-Null; "
        "[Windows.System.UserProfile.LockScreen, Windows.System.UserProfile, ContentType = WindowsRuntime] | Out-Null; "
        "$sf = $asTaskG.MakeGenericMethod([Windows.Storage.StorageFile]).Invoke($null, @([Windows.Storage.StorageFile]::GetFileFromPathAsync($p))); "
        "$sf.Wait(-1) | Out-Null; "
        "$act = $asTaskA.Invoke($null, @([Windows.System.UserProfile.LockScreen]::SetImageFileAsync($sf.Result))); "
        "$act.Wait(-1) | Out-Null; "
        "Write-Output 'OK'"
    )
    env = os.environ.copy()
    env["CUSTOM_LOCK_IMG"] = str(image_path)
    creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    try:
        proc = subprocess.run(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", ps_script],
            env=env,
            capture_output=True,
            text=True,
            timeout=15,
            shell=False,
            creationflags=creationflags,
        )
        if proc.returncode == 0 and "OK" in proc.stdout:
            return True, "Lock screen updated."
        err = (proc.stderr or proc.stdout).strip()
        return False, err or "Could not update Windows lock screen."
    except Exception as exc:
        return False, f"Lock screen error: {exc}"


def _is_window_cloaked(hwnd: int) -> bool:
    if not _HAS_DWM or dwmapi is None:
        return False
    cloaked = ctypes.c_int(0)
    hr = dwmapi.DwmGetWindowAttribute(
        hwnd, DWMWA_CLOAKED, ctypes.byref(cloaked), ctypes.sizeof(cloaked)
    )
    return hr == 0 and cloaked.value != 0


def _is_foreground_fullscreen() -> bool:
    hwnd = user32.GetForegroundWindow()
    if not hwnd or not user32.IsWindowVisible(hwnd) or _is_window_cloaked(hwnd):
        return False
    pid = wintypes.DWORD(0)
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    if pid.value == os.getpid():
        return False
    cls = _get_class_name(hwnd)
    if cls in _SHELL_IGNORE_CLASSES:
        return False
    ex_style = user32.GetWindowLongPtrW(hwnd, GWL_EXSTYLE)
    if ex_style & (WS_EX_TOOLWINDOW | WS_EX_TRANSPARENT):
        return False
    style = user32.GetWindowLongPtrW(hwnd, GWL_STYLE)
    # Normal maximized app with title bar shouldn't pause live wallpaper on auto-hide taskbar
    if (style & WS_CAPTION) == WS_CAPTION:
        return False
    rect = wintypes.RECT()
    if not user32.GetWindowRect(hwnd, ctypes.byref(rect)):
        return False
    mon = user32.MonitorFromWindow(hwnd, MONITOR_DEFAULTTONEAREST)
    primary = user32.MonitorFromPoint(POINT(0, 0), MONITOR_DEFAULTTOPRIMARY)
    if not mon or mon != primary:
        return False
    info = MONITORINFO()
    info.cbSize = ctypes.sizeof(MONITORINFO)
    if not user32.GetMonitorInfoW(mon, ctypes.byref(info)):
        return False
    mr = info.rcMonitor
    tol = 2
    return (
        rect.left <= mr.left + tol
        and rect.top <= mr.top + tol
        and rect.right >= mr.right - tol
        and rect.bottom >= mr.bottom - tol
    )


def get_idle_seconds() -> float:
    """Return seconds since last keyboard/mouse input (0.0 on non-Windows/error)."""
    if not IS_WINDOWS:
        return 0.0
    try:
        info = LASTINPUTINFO()
        info.cbSize = ctypes.sizeof(LASTINPUTINFO)
        if user32.GetLastInputInfo(ctypes.byref(info)):
            elapsed_ms = (kernel32.GetTickCount() - info.dwTime) & 0xFFFFFFFF
            return elapsed_ms / 1000.0
    except Exception:
        pass
    return 0.0


def query_power_snapshot(manual_paused: bool = False) -> PowerSnapshot:
    """Query Win32 fullscreen & battery state without QUNS_BUSY false positives."""
    if not IS_WINDOWS:
        return PowerSnapshot(manual_paused=manual_paused)

    fullscreen = False
    try:
        state = ctypes.c_int(0)
        hr = shell32.SHQueryUserNotificationState(ctypes.byref(state))
        if hr == 0 and state.value in (3, 4):  # D3D_FULLSCREEN, PRESENTATION_MODE
            fullscreen = True
        else:
            fullscreen = _is_foreground_fullscreen()
    except Exception:
        fullscreen = False

    on_battery = False
    battery_saver = False
    try:
        status = SYSTEM_POWER_STATUS()
        if kernel32.GetSystemPowerStatus(ctypes.byref(status)):
            on_battery = status.ACLineStatus == 0
            battery_saver = status.SystemStatusFlag == 1
    except Exception:
        pass

    return PowerSnapshot(
        fullscreen_active=fullscreen,
        on_battery=on_battery,
        battery_saver=battery_saver,
        manual_paused=manual_paused,
    )
