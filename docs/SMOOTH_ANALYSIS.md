# Clean-Room Analysis: `fursonek/smooth`

Reference studied (read-only): https://github.com/fursonek/smooth (`v0.4.1`, **GPL-3.0-only**, Rust).
**Rule:** Zero source code copied from `smooth`. Only architecture principles and UX patterns were studied and re-implemented clean-room inside `Custom`.

## Architecture Extracted

| Layer in `smooth` | Responsibility | Clean-Room Equivalent in `Custom` |
|---|---|---|
| `motion` | Spring physics & interruptible animations | `QPropertyAnimation` (`OutCubic`) on pill slide & hover expand |
| `shapes` | Palettes, rounded rectangles, color tokens | `src/windowcon/ui/theme.py` |
| `compose` | Glass surfaces & compositor visuals | Translucent floating dark-glass islands (`src/windowcon/ui/topbar.py`) |
| `core` | Pure config/state decoupled from Win32 | `TopBarConfig` in `src/windowcon/core/config.py` |
| `platform` | Safe taskbar/power/window inspection | `src/windowcon/win32/desktop.py` (no injection, safe restore) |
| `shell` | Floating glass islands, dynamic center pill, smart auto-hide | `SmoothTopBar` (`always` / `auto_hide` / `overlap` + drag-to-set wallpaper) |

## Safety & Design Rules Adopted
1. **Safe coexistence (`--try` spirit):** top bar runs alongside the native Windows taskbar without hiding `Shell_TrayWnd` or modifying `explorer.exe`.
2. **No code injection:** strictly out-of-process Win32 calls (`GetForegroundWindow`, `IsZoomed`, `GetWindowRect`).
3. **Zero work when hidden:** timers stop completely when disabled or paused; metrics poll at 2s coarse interval only while visible.
4. **Drag-and-drop interactivity:** dropping any local image/GIF/video onto the floating top bar validates it through `validate_media_path` and applies it immediately.

## Why Not Rust Yet?
`cargo` / `rustc` and MSVC Build Tools are **not installed** on this machine. Rather than stalling or installing multi-GB global toolchains without explicit approval, the Smooth-style floating top bar runs now inside our verified Python/Qt 6 app.

## Optional Future Hybrid Rust Migration Path
If you approve installing `rustup` + Visual Studio C++ Build Tools later:
1. Build a standalone `smooth-topbar.exe` sidecar crate (using `windows-rs` + `Windows.UI.Composition` / Direct2D, MIT/Apache-2.0 clean-room).
2. Talk to `Custom` over a tiny local named pipe or JSON-lines stdin/stdout (`{"cmd":"state","wallpaper":"...","cpu":18,"paused":false}`).
3. Keep the verified `Progman`/`QVideoSink` video wallpaper engine, lock-screen worker, and PySide6 control panel untouched.
