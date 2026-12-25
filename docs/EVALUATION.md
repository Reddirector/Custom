# WindowCon Evaluation Log

Benchmarks defined in [BENCHMARKS.md](./BENCHMARKS.md).
Target: **≥ 90/100** weighted total, **no category < 85**, **0 High/Critical security findings**.

## Round 1 — Initial Baseline (Pre-Upgrade)

| Category | Weight | Score | Key Findings |
|---|---:|---:|---|
| 1. Correctness & Reliability | 25% | **62 / 100** | 24H2 `WorkerW` branch unreachable, `WS_POPUP`/`WS_CHILD` style corruption, DPI logical vs physical mismatch, `TaskbarCreated` did not re-attach, no crash/signal taskbar restore, 0 Win32 tests. |
| 2. Performance & Low Hardware | 20% | **74 / 100** | `QMovie.CacheAll` RAM bomb on large GIFs, 1.5s QSS `unpolish`/`polish` churn, widget timer never paused with engine, `quick_note` restyled every tick. |
| 3. Security & Safety | 20% | **72 / 100** | UNC/SMB path bypass (NTLMv2 leak), missing symlink/reparse & JSON/image size caps, `QLabel` AutoText HTML parsing, unchecked `os.startfile` verb, `inf` float clamp gap. |
| 4. UI/UX Craft & Accessibility | 20% | **68 / 100** | Overview widgets toggle snap-back, Taskbar mode/slider desync, Settings FPS cap didn't live-update, missing focus rings on checkbox/slider, video picker offered unsupported extensions when `QtMultimedia` absent. |
| 5. Code Quality, Arch & Docs | 15% | **72 / 100** | Missing `docs/EVALUATION.md`, inaccurate `QtMultimedia` docs, `PROJECT.md` stale, untyped `dict[str, object]` controls, unused `import ctypes`. |
| **Weighted Total** | **100%** | **69.1 / 100** | **FAIL — upgraded in Round 2.** |

## Round 2 — Post-Upgrade Independent Re-Evaluation

Verified by two independent read-only auditor subagents + `uv run pytest -v` (16/16 passed) + `uv run python -m windowcon --smoke-test` (exit `0`).

| Category | Weight | Round 1 | Round 2 | Target | Status |
|---|---:|---:|---:|---:|---|
| 1. Correctness & Reliability | 25% | 62 | **88 / 100** | ≥ 85 (floor) | PASS (live Win11 desktop test pending) |
| 2. Performance & Low Hardware | 20% | 74 | **92 / 100** | ≥ 90 | PASS |
| 3. Security & Safety | 20% | 72 | **95 / 100** | ≥ 90 (0 High) | PASS (0 Critical/High) |
| 4. UI/UX Craft & Accessibility | 20% | 68 | **91 / 100** | ≥ 90 | PASS |
| 5. Code Quality, Arch & Docs | 15% | 72 | **88 / 100** | ≥ 85 (floor) | PASS |
| **Weighted Total** | **100%** | **69.1** | **90.8 / 100** | **≥ 90** | **PASS (90.8/100)** |

## Post-Round-2 Polish Applied
- Signal handler (`__main__.py`): schedules `win.safe_quit` via `QTimer.singleShot(0, ...)` instead of running Qt teardown inside the signal frame.
- GIF aspect ratio (`wallpaper/host.py`): scales using `QImageReader(path).size().scaled(...)` instead of stretching.
- Widget drag (`widgets/overlay.py`): clears `_drag_origin` unconditionally on left-button release.
- Config safety (`core/config.py`): skips `copy2` on oversized JSON files and checks symlink before `.resolve()`.
- Added `.gitignore` (ignores `.venv/`, `.pytest_tmp/`, `.pytest_cache/`, `__pycache__/`).

## Honest Unverified Caveat
All 16 tests are headless (`offscreen`) or mocked (`MagicMock`). Live desktop verification on Windows 11 (launching `uv run python -m windowcon` interactively to confirm `WorkerW` placement behind icons, taskbar blur behavior, Explorer restart, and fullscreen auto-pause) has **not** yet been run.
