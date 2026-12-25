# Architecture

Clean-room, 100% local Windows 11 desktop customizer built on **Python 3.12 (`uv` local `.venv`) + PySide6-Essentials + Win32 `ctypes`** (zero Chromium/WebView2). See [DECISIONS.md](./DECISIONS.md) for ADRs.

## Module Layout
```text
windowcon/
├── src/windowcon/
│   ├── __main__.py              # Entry point + --smoke-test flag
│   ├── core/
│   │   ├── validation.py        # Path traversal, extension, hex/ABGR, bounds & note sanitization
│   │   ├── config.py            # Typed AppConfig, atomic JSON writes, corrupt backup recovery, profiles
│   │   └── power_policy.py      # Pure pause-state decision engine (manual/fullscreen/battery saver/battery)
│   ├── win32/
│   │   └── desktop.py           # Progman/WorkerW (23H2 & 24H2), SetWindowCompositionAttribute, power/fullscreen, TaskbarCreated
│   ├── wallpaper/
│   │   ├── scenes.py            # Lightweight QPainter procedural scenes (Aurora, Starfield, Grid Wave, Gradient Pulse)
│   │   └── host.py              # WallpaperHostWindow (scenes, QMediaPlayer video, QMovie GIF, QPixmap image, FPS cap)
│   ├── widgets/
│   │   └── overlay.py           # DesktopWidgetCard & WidgetManager (Clock, System Monitor, Quick Note, Battery)
│   ├── taskbar/
│   │   └── controller.py        # Safe out-of-process TaskbarController with restore support
│   └── ui/
│       ├── theme.py             # Dark-first WCAG AA QSS design tokens
│       └── main_window.py       # 5-view control panel, inline banner, QSystemTrayIcon, shortcuts, TaskbarCreated hook
├── tests/
│   ├── test_core.py             # Unit tests for core security, config, power policy, taskbar
│   └── test_ui_smoke.py         # Offscreen Qt smoke test
├── docs/
│   ├── RESEARCH.md              # GitHub/Reddit FOSS research & license notes
│   ├── BENCHMARKS.md            # Super-Agent 0–100 weighted rubric
│   └── EVALUATION.md            # Round-by-round evaluator scores & fixes
└── .agents/skills/
    └── reverse-engineer-anything/
```

## Key Technical Guarantees
- **Explorer restarts:** `MainWindow.nativeEvent` catches `TaskbarCreated` and re-applies state after a 500ms settle delay.
- **Power & GPU:** Auto-pauses wallpaper via `SHQueryUserNotificationState` + foreground rect fallback and `GetSystemPowerStatus`.
- **Clean shutdown:** Restores default taskbar state (if enabled), stops timers/media, and calls `SetParent(hwnd, None)` before closing the wallpaper host so `Progman` stays clean.
