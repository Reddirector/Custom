"""Raycast / Linear / macOS Sequoia-inspired dark design tokens & QSS.

NOTE: Qt 6 QSS requires integer alpha (0..255) in rgba(), NOT CSS float (0..1).
"""

from __future__ import annotations

from pathlib import Path

_DIR = Path(__file__).resolve().parent
_CHEVRON_DOWN = (_DIR / "chevron.svg").as_posix()
_CHEVRON_UP = (_DIR / "chevron-up.svg").as_posix()

COLORS = {
    "system_bg": "#06070B",          # Deep obsidian midnight canvas
    "sidebar_bg": "#0A0D14",         # Elevated dark slate sidebar
    "secondary_bg": "#0E121B",       # Primary card surface
    "tertiary_bg": "#161B27",        # Controls & inputs
    "quaternary_fill": "#22293A",    # Hover surface
    "label": "#F5F7FA",
    "secondary_label": "#94A3B8",
    "tertiary_label": "#64748B",
    "system_blue": "#0A84FF",        # Primary electric blue accent
    "system_indigo": "#6366F1",      # Companion indigo accent
    "system_teal": "#14B8A6",        # Widgets accent
    "system_cyan": "#06B6D4",        # Taskbar / FPS accent
    "system_blue_hover": "#389CFF",
    "accent_soft": "#60B2FF",
    "system_orange": "#F5A524",      # Semantic paused/warning
    "system_red": "#F43F5E",         # Semantic destructive rose
}

QSS = f"""
* {{
    font-family: "Segoe UI Variable Display", "Segoe UI Variable", "Segoe UI", sans-serif;
    font-size: 13px;
    color: {COLORS["label"]};
}}

QMainWindow, QWidget#rootPane {{
    background-color: {COLORS["system_bg"]};
}}

QFrame#sidebar {{
    background-color: {COLORS["sidebar_bg"]};
    border-right: 1px solid rgba(148, 163, 184, 52);
}}

QLabel#brandTitle {{
    font-size: 21px;
    font-weight: 700;
    letter-spacing: -0.4px;
    color: {COLORS["label"]};
}}

QLabel#pageTitle {{
    font-size: 26px;
    font-weight: 700;
    letter-spacing: -0.5px;
    color: {COLORS["label"]};
}}

QLabel#groupHeader {{
    font-size: 11px;
    font-weight: 600;
    letter-spacing: 0.7px;
    color: {COLORS["tertiary_label"]};
    padding-left: 2px;
}}

QLabel#rowTitle {{
    font-size: 14px;
    font-weight: 500;
    color: {COLORS["label"]};
}}

QLabel#rowSubtitle {{
    font-size: 12px;
    color: {COLORS["secondary_label"]};
}}

QLabel#mutedLabel {{
    color: {COLORS["secondary_label"]};
    font-size: 12px;
}}

QPushButton#navBtn {{
    text-align: left;
    padding: 8px 14px;
    border-radius: 10px;
    border: 1px solid transparent;
    background-color: transparent;
    color: {COLORS["secondary_label"]};
    font-size: 15px;
    font-weight: 500;
    min-height: 46px;
}}

QPushButton#navBtn:hover {{
    background-color: rgba(255, 255, 255, 10);
    color: {COLORS["label"]};
}}

QPushButton#navBtn:checked {{
    background-color: transparent;
    border: 1px solid transparent;
    color: #FFFFFF;
    font-weight: 600;
}}

QFrame#navActivePill {{
    background: qlineargradient(
        x1: 0, y1: 0, x2: 1, y2: 0,
        stop: 0 rgba(10, 132, 255, 52),
        stop: 0.6 rgba(99, 102, 241, 30),
        stop: 1 rgba(6, 182, 212, 12)
    );
    border: 1px solid rgba(99, 152, 255, 110);
    border-left: 3px solid #38BDF8;
    border-radius: 10px;
}}

QFrame#iosHeroCard {{
    background: qlineargradient(
        x1: 0, y1: 0, x2: 1, y2: 1,
        stop: 0 #0F172A,
        stop: 0.45 #111932,
        stop: 1 #1C1A3E
    );
    border: 1px solid rgba(110, 158, 255, 88);
    border-radius: 16px;
}}

QFrame#metricTile {{
    border-radius: 14px;
    border: 1px solid rgba(255, 255, 255, 24);
}}

QFrame#metricTile[accent="indigo"] {{
    background: qlineargradient(
        x1: 0, y1: 0, x2: 1, y2: 1,
        stop: 0 rgba(99, 102, 241, 38),
        stop: 1 rgba(14, 18, 27, 245)
    );
    border: 1px solid rgba(129, 140, 248, 72);
    border-top: 2px solid rgba(129, 140, 248, 190);
}}

QFrame#metricTile[accent="indigo"]:hover {{
    background: qlineargradient(
        x1: 0, y1: 0, x2: 1, y2: 1,
        stop: 0 rgba(99, 102, 241, 60),
        stop: 1 rgba(20, 25, 40, 250)
    );
    border: 1px solid rgba(165, 180, 252, 130);
    border-top: 2px solid #818CF8;
}}

QFrame#metricTile[accent="cyan"] {{
    background: qlineargradient(
        x1: 0, y1: 0, x2: 1, y2: 1,
        stop: 0 rgba(6, 182, 212, 36),
        stop: 1 rgba(14, 18, 27, 245)
    );
    border: 1px solid rgba(56, 189, 248, 72);
    border-top: 2px solid rgba(56, 189, 248, 190);
}}

QFrame#metricTile[accent="cyan"]:hover {{
    background: qlineargradient(
        x1: 0, y1: 0, x2: 1, y2: 1,
        stop: 0 rgba(6, 182, 212, 58),
        stop: 1 rgba(20, 25, 40, 250)
    );
    border: 1px solid rgba(103, 232, 249, 130);
    border-top: 2px solid #38BDF8;
}}

QFrame#metricTile[accent="emerald"] {{
    background: qlineargradient(
        x1: 0, y1: 0, x2: 1, y2: 1,
        stop: 0 rgba(20, 184, 166, 36),
        stop: 1 rgba(14, 18, 27, 245)
    );
    border: 1px solid rgba(45, 212, 191, 72);
    border-top: 2px solid rgba(45, 212, 191, 190);
}}

QFrame#metricTile[accent="emerald"]:hover {{
    background: qlineargradient(
        x1: 0, y1: 0, x2: 1, y2: 1,
        stop: 0 rgba(20, 184, 166, 58),
        stop: 1 rgba(20, 25, 40, 250)
    );
    border: 1px solid rgba(110, 231, 183, 130);
    border-top: 2px solid #2DD4BF;
}}

QFrame#metricTile[accent="amber"] {{
    background: qlineargradient(
        x1: 0, y1: 0, x2: 1, y2: 1,
        stop: 0 rgba(245, 158, 11, 38),
        stop: 1 rgba(14, 18, 27, 245)
    );
    border: 1px solid rgba(251, 191, 36, 78);
    border-top: 2px solid rgba(251, 191, 36, 200);
}}

QFrame#metricTile[accent="amber"]:hover {{
    background: qlineargradient(
        x1: 0, y1: 0, x2: 1, y2: 1,
        stop: 0 rgba(245, 158, 11, 60),
        stop: 1 rgba(20, 25, 40, 250)
    );
    border: 1px solid rgba(252, 211, 77, 140);
    border-top: 2px solid #FBBF24;
}}

QFrame#iosCard {{
    background-color: {COLORS["secondary_bg"]};
    border: 1px solid rgba(148, 163, 184, 68);
    border-radius: 14px;
}}

QFrame#iosRow {{
    border-bottom: 1px solid rgba(148, 163, 184, 62);
    background-color: transparent;
}}

QFrame#iosRow:hover {{
    background-color: rgba(255, 255, 255, 8);
}}

QFrame#iosRowLast {{
    border-bottom: none;
    background-color: transparent;
}}

QFrame#iosRowLast:hover {{
    background-color: rgba(255, 255, 255, 8);
    border-bottom-left-radius: 14px;
    border-bottom-right-radius: 14px;
}}

QFrame#banner {{
    background-color: rgba(245, 165, 36, 26);
    border: 1px solid rgba(245, 165, 36, 120);
    border-radius: 10px;
}}

QFrame#banner[level="error"] {{
    background-color: rgba(239, 68, 68, 28);
    border-color: rgba(239, 68, 68, 140);
}}

QFrame#banner[level="success"] {{
    background-color: rgba(10, 132, 255, 28);
    border-color: rgba(56, 189, 248, 130);
}}

QFrame#banner[level="info"] {{
    background-color: rgba(148, 163, 184, 22);
    border-color: rgba(148, 163, 184, 90);
}}

QPushButton {{
    background-color: #191E2A;
    border: 1px solid rgba(255, 255, 255, 36);
    border-radius: 8px;
    padding: 8px 16px;
    color: {COLORS["label"]};
    font-weight: 500;
}}

QPushButton:hover {{
    background-color: #232A3A;
    border-color: rgba(255, 255, 255, 64);
}}

QPushButton:pressed {{
    background-color: #131722;
    border-color: {COLORS["system_blue"]};
}}

QPushButton:focus {{
    border: 1px solid {COLORS["system_blue"]};
}}

QPushButton:disabled {{
    color: {COLORS["tertiary_label"]};
    background-color: #12151E;
    border-color: rgba(255, 255, 255, 14);
}}

QPushButton#primaryBtn {{
    background: qlineargradient(
        x1: 0, y1: 0, x2: 1, y2: 0,
        stop: 0 #0A84FF,
        stop: 1 #4F6BFF
    );
    border: 1px solid rgba(165, 208, 255, 165);
    color: #FFFFFF;
    font-weight: 600;
}}

QPushButton#primaryBtn:hover {{
    background: qlineargradient(
        x1: 0, y1: 0, x2: 1, y2: 0,
        stop: 0 #2B9BFF,
        stop: 1 #6980FF
    );
    border-color: rgba(210, 232, 255, 220);
}}

QPushButton#primaryBtn:pressed {{
    background: qlineargradient(
        x1: 0, y1: 0, x2: 1, y2: 0,
        stop: 0 #006FE0,
        stop: 1 #3E58E5
    );
}}

QPushButton#powerOnBtn {{
    background: qlineargradient(
        x1: 0, y1: 0, x2: 1, y2: 0,
        stop: 0 #0A84FF,
        stop: 1 #4F6BFF
    );
    border: 1px solid rgba(165, 208, 255, 165);
    color: #FFFFFF;
    font-weight: 600;
    border-radius: 8px;
    padding: 8px 18px;
}}

QPushButton#powerOnBtn:hover {{
    background: qlineargradient(
        x1: 0, y1: 0, x2: 1, y2: 0,
        stop: 0 #2B9BFF,
        stop: 1 #6980FF
    );
}}

QPushButton#powerOffBtn {{
    background-color: rgba(244, 63, 94, 34);
    border: 1px solid rgba(251, 113, 133, 140);
    color: #FECDD3;
    font-weight: 600;
    border-radius: 8px;
    padding: 8px 18px;
}}

QPushButton#powerOffBtn:hover {{
    background-color: rgba(244, 63, 94, 58);
    border-color: rgba(253, 164, 175, 200);
}}

QPushButton#dangerBtn {{
    background-color: rgba(244, 63, 94, 24);
    border: 1px solid rgba(251, 113, 133, 105);
    color: #FDA4AF;
    font-weight: 500;
}}

QPushButton#dangerBtn:hover {{
    background-color: rgba(244, 63, 94, 46);
    border-color: rgba(253, 164, 175, 170);
}}

QComboBox, QLineEdit, QSpinBox, QPlainTextEdit {{
    background-color: #151923;
    border: 1px solid rgba(255, 255, 255, 34);
    border-radius: 8px;
    padding: 7px 12px;
    color: {COLORS["label"]};
    min-height: 20px;
}}

QComboBox:hover, QLineEdit:hover, QSpinBox:hover, QPlainTextEdit:hover {{
    background-color: #1B202D;
    border-color: rgba(255, 255, 255, 60);
}}

QComboBox:focus, QLineEdit:focus, QSpinBox:focus, QPlainTextEdit:focus {{
    border: 1px solid {COLORS["system_blue"]};
}}

QComboBox::drop-down {{
    subcontrol-origin: padding;
    subcontrol-position: top right;
    width: 28px;
    border: none;
}}

QComboBox::down-arrow {{
    image: url("{_CHEVRON_DOWN}");
    width: 14px;
    height: 14px;
}}

QComboBox QAbstractItemView {{
    background-color: #131722;
    border: 1px solid rgba(255, 255, 255, 36);
    border-radius: 10px;
    padding: 6px;
    outline: none;
    selection-background-color: rgba(10, 132, 255, 58);
    selection-color: #FFFFFF;
}}

QComboBox QAbstractItemView::item {{
    padding: 7px 12px;
    border-radius: 6px;
    min-height: 20px;
}}

QSpinBox::up-button {{
    subcontrol-origin: border;
    subcontrol-position: top right;
    background-color: #202636;
    border: none;
    width: 22px;
    border-top-right-radius: 7px;
    margin: 1px 1px 0px 0px;
}}

QSpinBox::down-button {{
    subcontrol-origin: border;
    subcontrol-position: bottom right;
    background-color: #202636;
    border: none;
    width: 22px;
    border-bottom-right-radius: 7px;
    margin: 0px 1px 1px 0px;
}}

QSpinBox::up-button:hover, QSpinBox::down-button:hover {{
    background-color: #2E384F;
}}

QSpinBox::up-arrow {{
    image: url("{_CHEVRON_UP}");
    width: 10px;
    height: 10px;
}}

QSpinBox::down-arrow {{
    image: url("{_CHEVRON_DOWN}");
    width: 10px;
    height: 10px;
}}

QScrollArea {{
    border: none;
    background-color: transparent;
}}

QScrollArea > QWidget#qt_scrollarea_viewport {{
    background-color: transparent;
}}

QWidget#pageContainer, QWidget#iosRowText {{
    background-color: transparent;
}}

QScrollBar:vertical {{
    background: #0D1017;
    width: 10px;
    border-radius: 5px;
    margin: 2px;
}}

QScrollBar::handle:vertical {{
    background: #2E374B;
    border-radius: 4px;
    min-height: 36px;
}}

QScrollBar::handle:vertical:hover {{
    background: #465370;
}}

QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
    height: 0px;
}}

QMenu {{
    background-color: #131722;
    border: 1px solid rgba(255, 255, 255, 36);
    border-radius: 10px;
    padding: 6px;
}}

QMenu::item {{
    padding: 7px 18px;
    border-radius: 6px;
}}

QMenu::item:selected {{
    background-color: {COLORS["system_blue"]};
    color: #FFFFFF;
}}
"""
