# FOSS Windows Customization Research (GitHub & Reddit)

Date: 2026-12-25

Note: REA (`reverse-engineer-anything`) was **not** run because these apps are open-source (and `SKILL.md` explicitly says to skip REA for ordinary source-repo analysis). Save REA for closed-source binaries/packages if ever needed.

## Landscape & Licenses

| Project | Repo / Stack | License | What to borrow (conceptually) | Known pain points |
|---|---|---|---|---|
| **Lively Wallpaper** | `rocksdanister/lively` (C# / WinUI 3 + mpv + WebView2) | GPL-3.0 (verify repo LICENSE) | `WorkerW`/`Progman` desktop host, fullscreen/battery pause (~0% usage), audio/system info API, screensaver mode | Conflicts with Stardock Fences, Win11 24H2 hook breaks, multi-monitor mixed-DPI bugs, Chromium/WebView2 overhead |
| **Sucrose** | `Taiizor/Sucrose` (C#/.NET) | GPL-3.0 | Multi-engine wallpaper support, theme/store UX | Heavier resource usage reported vs Wallpaper Engine |
| **Seelen UI** | `eythaann/Seelen-UI` | AGPL-3.0 | Unified workspace (top bar, dock, tiling, CSS theming) | Strong copyleft (AGPL-3.0) |
| **AutumnDeck** | Rust + Direct2D | GPL-3.0 | Lightweight native rendering: dock + top bar + notch + widgets + shader/video wallpapers | Newer project, verify maturity before relying on patterns |
| **TranslucentTB** | `TranslucentTB/TranslucentTB` | GPL-3.0 (verify repo LICENSE) | Lightweight taskbar blur/transparency states | Focused only on taskbar appearance |
| **Windhawk** | `ramensoftware/windhawk` | Open-source | Modular toggle-based tweak model (e.g., Win11 Taskbar Styler) | Injection/hooking risk on Windows Updates |
| **Rainmeter** | `rainmeter/rainmeter` | GPL-2.0 (verify repo LICENSE) | Low-RAM floating desktop skins/widgets (clocks, stats, visualizers) | Dated UX/config language |
| **AutoWall** | `SegoCode/AutoWall` | MIT | Minimal wallpaper launcher ideas | Very narrow scope |
| **Featherwall** | Reddit-mentioned FOSS | Verify license | Direct desktop composition without spawning separate Chromium instances | Newer/smaller community |
| **Taskbar Widgets** | Reddit-mentioned FOSS | Verify license | Lightweight live widgets inside unused Win11 taskbar space | Narrow scope |

## Common Windows 11 Pain Points to Beat
1. **Desktop hook breakages** after Windows feature updates (e.g. 24H2) and conflicts with desktop-icon organizers (Stardock Fences).
2. **Mixed-DPI / multi-monitor glitches** (stretching, click-through bounds, disappearing icons).
3. **High RAM/GPU idle usage** from spinning up full Chromium instances per wallpaper.
4. **Fragmentation** — users currently juggle 3–4 separate apps (Lively + TranslucentTB + Windhawk + Rainmeter).

## Key License Rule
- Copying code from **GPL-3.0 / AGPL-3.0** repos requires releasing `windowcon` under the same copyleft license with attribution.
- Re-implementing behavior/architecture cleanly keeps license options open.
