"""WindowCon entry point with crash/signal/shutdown taskbar restore guards."""

from __future__ import annotations

import argparse
import atexit
import signal
import sys
import traceback

from PySide6.QtCore import QTimer

from windowcon.ui.main_window import MainWindow, build_app
from windowcon.win32.desktop import restore_taskbar_default


def _install_safety_hooks(win: MainWindow, *, restore_on_crash: bool) -> None:
    atexit.register(win.safe_quit)

    def _on_signal(_signum: int, _frame: object) -> None:
        if restore_on_crash:
            try:
                restore_taskbar_default()
            except Exception:
                pass
        QTimer.singleShot(0, win.safe_quit)

    for sig_name in ("SIGINT", "SIGTERM", "SIGBREAK"):
        sig = getattr(signal, sig_name, None)
        if sig is not None:
            try:
                signal.signal(sig, _on_signal)
            except (OSError, ValueError):
                pass

    prev_excepthook = sys.excepthook

    def _excepthook(exc_type: type[BaseException], exc: BaseException, tb: object) -> None:
        if restore_on_crash:
            try:
                restore_taskbar_default()
            except Exception:
                pass
        try:
            win.safe_quit(from_close=True)
        except Exception:
            pass
        if prev_excepthook is not None:
            prev_excepthook(exc_type, exc, tb)  # type: ignore[arg-type]
        else:
            traceback.print_exception(exc_type, exc, tb)  # type: ignore[arg-type]

    sys.excepthook = _excepthook


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="WindowCon — local Windows 11 desktop customizer")
    parser.add_argument(
        "--smoke-test",
        action="store_true",
        help="Construct UI, verify initialization, and exit cleanly without attaching to desktop.",
    )
    args = parser.parse_args(argv)

    app = build_app()
    enable_desktop = not args.smoke_test
    win = MainWindow(enable_desktop=enable_desktop)
    app.aboutToQuit.connect(win.safe_quit)
    if enable_desktop:
        app.commitDataRequest.connect(lambda _mgr: win.safe_quit(from_close=True))
    _install_safety_hooks(win, restore_on_crash=enable_desktop)

    if args.smoke_test:
        win.safe_quit()
        return 0
    try:
        win.show()
        return app.exec()
    finally:
        win.safe_quit(from_close=True)


if __name__ == "__main__":
    sys.exit(main())
