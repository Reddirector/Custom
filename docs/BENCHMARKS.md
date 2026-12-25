# WindowCon Benchmarks (Set by Super-Agent)

Every evaluation round scores WindowCon strictly from **0 to 100** across 5 weighted dimensions.
**Target:** Weighted total **≥ 90/100** with **no single category < 85/100** and **0 Critical/High security findings**.
Scores must be backed by **independently verified test/runtime evidence** — never assumed.

| # | Category | Weight | Scoring Rubric (what 90+ requires) |
|---|---|---|---|
| 1 | **Correctness & Reliability** | 25% | Clean startup/shutdown; config atomic writes & corruption recovery; Win32 handle safety; Windows 11 24H2 `WorkerW` fallback; Explorer-restart (`TaskbarCreated`) listener; original taskbar state restored on exit; all unit tests pass. |
| 2 | **Performance & Low Hardware Cost** | 20% | No Chromium/WebView2 process; pure local execution; auto-pause on fullscreen game/app & battery saver; configurable FPS cap; throttled system-metrics polling (≥1s); clean timer cleanup when hidden/paused. |
| 3 | **Security & Safety** | 20% | Zero network/telemetry calls; no `eval`/`exec`/`shell=True`/unsafe deserialization; strict path-traversal & symlink/extension checks on wallpaper/profile imports; safe out-of-process taskbar API (no DLL injection into `explorer.exe`); atomic config writes with schema/bounds validation. |
| 4 | **UI/UX Craft & Accessibility** | 20% | Cohesive dark modern Windows 11 aesthetic (clean spacing, clear hierarchy, high contrast ≥ 4.5:1); intuitive navigation (Home/Profiles, Wallpapers, Widgets, Taskbar, Settings); tray icon with quick actions (Pause/Resume, Switch Profile, Restore Taskbar, Quit); keyboard shortcuts & tooltips; empty/error states that tell users what to do. |
| 5 | **Code Quality, Architecture & Docs** | 15% | Clean separation (`core/`, `win32/`, `wallpaper/`, `widgets/`, `taskbar/`, `ui/`); typed Python 3.12; small cohesive modules; accurate `PROJECT.md`, `DECISIONS.md`, `ARCHITECTURE.md`, `README.md`, and `docs/EVALUATION.md`. |

## Honest Verification Rules
- Mark headless/automated test checks separately from live GUI visual/desktop-shell checks.
- Do **not** inflate scores. Any unverified desktop-hook behavior stays explicitly labeled.
