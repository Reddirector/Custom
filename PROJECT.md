# WindowCon

Free, open-source, 100% local Windows 11 desktop customization app unifying features typically split across Lively Wallpaper, Rainmeter, and TranslucentTB.

## Status
- Phase: **V0.1 implemented & evaluated** (see [docs/EVALUATION.md](./docs/EVALUATION.md))
- Date initialized: 2026-12-25

## Implemented (V0.1)
1. **Live Wallpapers** — 4 built-in procedural scenes (`QPainter`), local GIF/image wallpapers, optional video via `PySide6-Addons` (`--extra video`), multi-monitor physical DPI awareness, `WorkerW`/24H2 Raised Desktop embedding with fallback, and fullscreen/battery-saver auto-pause.
2. **Desktop Widgets** — Clock, System Monitor (CPU/RAM), Quick Note (plain text), and Battery cards with opacity floor, drag-to-move, virtual-screen clamping, and click-through lock.
3. **Taskbar Styling (Safe Out-of-Process)** — `SetWindowCompositionAttribute` (Clear/Blur/Acrylic/Tint/Default) with instant Restore Default, Explorer-restart recovery, and automatic restore on exit/crash/signal.
4. **Profiles & UI** — Dark WCAG-AA Qt 6 control panel, system tray menu, keyboard shortcuts (`Ctrl+1..5`, `Ctrl+P`, `Ctrl+Q`), and atomic JSON profile bundles.

## Planned (V0.2+)
- Hardware-accelerated shader / HTML widget support (optional, still battery-aware).
- Native Windows 11 XAML taskbar styling research (without fragile AV-triggering injection).
- Media-control widget (currently playing track).
- Per-monitor independent wallpapers.

## Non-Goals
- Hosted marketplace/workshop backend or paid tiers.
- Copying proprietary code or assets from closed-source apps.
- Kernel drivers or undocumented OS patches.
