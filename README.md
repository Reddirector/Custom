# WindowCon

Lightweight, **100% local** Windows 11 desktop customization app — combining live wallpapers, desktop widgets, taskbar styling, and switchable profiles with **zero Chromium/WebView2 overhead**.

## Quick Start (PowerShell)
```powershell
uv sync --extra dev
uv run python -m windowcon
```

### Optional: Local Video Wallpaper Playback
The default install uses `PySide6-Essentials` (smallest footprint: built-in procedural scenes, GIF, and image wallpapers). To enable `.mp4`/`.webm`/`.mkv` video wallpapers via `QtMultimedia`:
```powershell
uv sync --extra video --extra dev
```

## Run Tests
```powershell
uv run pytest -v
```

## Features (V0.1)
- **Live Wallpapers:** 4 built-in low-CPU procedural scenes (*Aurora Mesh*, *Starfield Drift*, *Grid Wave*, *Gradient Pulse*) + local GIF/image support (and optional video via `--extra video`).
- **Win11 Desktop Integration:** `Progman`/`WorkerW` embedding supporting Windows 11 24H2 ("Raised Desktop" below `SHELLDLL_DefView`) and legacy 23H2 sibling `WorkerW`, with safe fallback if Stardock Fences or UIPI blocks attachment.
- **Power & Game Guards:** Auto-pauses wallpaper rendering and widget polling on fullscreen apps/games (`SHQueryUserNotificationState` + foreground rect fallback) and battery saver (`GetSystemPowerStatus`).
- **Desktop Widgets:** Translucent, draggable/lockable *Clock*, *System Monitor*, *Quick Note* (plain text), and *Battery* cards sharing one throttled timer (`>= 1000ms`), clamped to the virtual screen.
- **Taskbar Styling (Safe Out-of-Process):** Applies `SetWindowCompositionAttribute` with zero DLL injection and restores default state on exit/crash/signal. *Honest caveat: native Windows 11 XAML taskbars may ignore or overwrite out-of-process styles without DLL injection.*
- **One-Click Profiles:** Bundle wallpaper + widgets + taskbar settings into local JSON profiles in `%APPDATA%\WindowCon\profiles`.
- **Keyboard Shortcuts:** `Ctrl+1..5` switch views, `Ctrl+P` pause/resume, `Ctrl+Q` safe quit.

## Docs
- [PROJECT.md](./PROJECT.md)
- [DECISIONS.md](./DECISIONS.md)
- [ARCHITECTURE.md](./ARCHITECTURE.md)
- [docs/RESEARCH.md](./docs/RESEARCH.md)
- [docs/BENCHMARKS.md](./docs/BENCHMARKS.md)
- [docs/EVALUATION.md](./docs/EVALUATION.md)
