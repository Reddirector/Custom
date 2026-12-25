# Architectural & Product Decisions

Record every non-trivial decision here with date, context, options considered, choice, and revisit trigger.

## ADR-001: Project Scope — Unified Free Desktop Customizer
- **Date:** 2026-12-25
- **Status:** Accepted
- **Decision:** Target a unified Windows customizer covering live wallpapers, animated procedural scenes, taskbar styling, desktop widgets, and theme profiles.
- **Note:** Lively Wallpaper (`rocksdanister/lively`, GPL-3.0) and other FOSS tools are studied strictly for behavior/architecture and re-implemented cleanly from scratch (no GPL/AGPL code copied).

## ADR-002: Tech Stack — Python 3.12 (`uv` local `.venv`) + PySide6-Essentials + Win32 `ctypes`
- **Date:** 2026-12-25
- **Status:** Accepted (Super-Agent Decision)
- **Context:** Local toolchain audit on this Windows 11 machine showed **no** `dotnet`, `cargo`/`rustc`, `cl`, `gcc`, or `cmake` installed. Only `uv` (Python 3.12.16) and `node` v26.15.0 are available, and global tool installs require explicit user approval.
- **Options:**
  - C# / .NET + WinUI 3 — unavailable locally without global SDK install.
  - Rust + Tauri/Direct2D — unavailable locally without Rust/MSVC toolchain.
  - **Python 3.12 + PySide6-Essentials + `ctypes` Win32** — runs locally in project `.venv`, zero Chromium/WebView2 overhead, native Qt 6 rendering, clean tray icon, translucent widgets, hardware-decoded video via `QMediaPlayer`, direct Win32 `ctypes` access, fast pytest verification.
- **Decision:** Python 3.12 + `PySide6-Essentials` (default: procedural scenes, GIF, image) + optional `PySide6-Addons` extra (`uv sync --extra video` for `QtMultimedia` video playback) + `psutil` + Win32 `ctypes`.
- **Revisit trigger:** If profiling shows idle RAM > 120 MB or user installs Rust/.NET SDK later and wants a single-binary rewrite.

## ADR-003: Wallpaper Engine / Renderer Backend
- **Date:** 2026-12-25
- **Status:** Accepted (Super-Agent Decision)
- **Decision:** Support three lightweight local wallpaper modes with zero Chromium/WebView2:
  1. **Built-in Procedural Scenes** (`QPainter` software/GPU-friendly animated scenes: Aurora Mesh, Starfield Drift, Minimal Grid Pulse, Gradient Breathing) — works out-of-the-box with zero media files and tiny CPU footprint.
  2. **Local Video / GIF / Image** (`QMediaPlayer` + `QVideoWidget` for MP4/WebM/WMV/MKV/MOV; `QMovie` for GIF; `QPixmap` for static images).
  3. **Auto-Pause Power Guard** — pauses animation/playback when a fullscreen app/game is active, when on battery saver (configurable), or when the desktop is locked/minimized to save RTX 3050 6GB + laptop battery.
- **Fallback:** If embedding into `WorkerW` fails (e.g., Stardock Fences conflict or future Windows build change), fall back safely to desktop-bottom frameless window mode and log the reason clearly instead of crashing or hiding icons.

## ADR-004: Taskbar Modification Strategy
- **Date:** 2026-12-25
- **Status:** Accepted (Super-Agent Decision)
- **Decision:** Out-of-process `SetWindowCompositionAttribute` (`WCA_ACCENT_POLICY = 19`) on `Shell_TrayWnd` and `Shell_SecondaryTrayWnd`. **No DLL injection into `explorer.exe`.**
- **Safety:** Always support instant **Restore Default**, re-apply on `TaskbarCreated` (Explorer restart), and automatically restore default taskbar state on clean app exit.

## ADR-005: Security & Local-Only Invariants
- **Date:** 2026-12-25
- **Status:** Accepted (Super-Agent Decision)
- **Invariants:**
  - 100% local: zero network calls, zero telemetry, zero cloud sync.
  - No `eval`, `exec`, `pickle`, `subprocess(..., shell=True)`, or unsafe HTML rendering.
  - Strict validation on wallpaper/profile file paths (canonical `Path.resolve()`, allowlisted extensions, file existence/type check, reject symlinks outside allowed dirs if importing bundles).
  - Atomic config persistence (write temp file in same directory + `os.replace`) with schema validation and corrupt-file backup recovery.
