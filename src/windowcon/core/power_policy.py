"""Pure power & pause policy engine (easily unit-testable without Win32)."""

from __future__ import annotations

from dataclasses import dataclass

from windowcon.core.config import SettingsConfig


@dataclass(frozen=True)
class PowerSnapshot:
    fullscreen_active: bool = False
    on_battery: bool = False
    battery_saver: bool = False
    manual_paused: bool = False


@dataclass(frozen=True)
class PauseDecision:
    paused: bool
    reason: str  # "none" | "manual" | "fullscreen" | "battery_saver" | "battery"
    label: str


def evaluate_pause_state(snapshot: PowerSnapshot, settings: SettingsConfig) -> PauseDecision:
    """Determine whether wallpaper/heavy rendering should pause and why."""
    if snapshot.manual_paused:
        return PauseDecision(True, "manual", "Paused (Manual)")
    if settings.pause_on_fullscreen and snapshot.fullscreen_active:
        return PauseDecision(True, "fullscreen", "Paused (Fullscreen)")
    if settings.pause_on_battery_saver and snapshot.battery_saver:
        return PauseDecision(True, "battery_saver", "Paused (Battery Saver)")
    if settings.pause_on_battery and snapshot.on_battery:
        return PauseDecision(True, "battery", "Paused (Battery)")
    return PauseDecision(False, "none", "Active")
