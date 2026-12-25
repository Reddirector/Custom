"""Strict local-only input validation and path safety guards."""

from __future__ import annotations

import ctypes
import math
import os
from pathlib import Path
import re
import sys

ALLOWED_VIDEO_EXTENSIONS = frozenset({".mp4", ".webm", ".wmv", ".mkv", ".mov", ".avi"})
ALLOWED_GIF_EXTENSIONS = frozenset({".gif"})
ALLOWED_IMAGE_EXTENSIONS = frozenset({".png", ".jpg", ".jpeg", ".bmp", ".webp"})
ALLOWED_MEDIA_EXTENSIONS = (
    ALLOWED_VIDEO_EXTENSIONS | ALLOWED_GIF_EXTENSIONS | ALLOWED_IMAGE_EXTENSIONS
)

ALLOWED_SCENES = frozenset(
    {"aurora", "starfield", "grid_wave", "gradient_pulse", "ocean_mist", "solar_horizon"}
)
ALLOWED_FIT_MODES = frozenset({"fill", "fit", "stretch", "center"})
ALLOWED_TASKBAR_MODES = frozenset(
    {"default", "transparent", "clear", "blur", "acrylic", "tint"}
)
ALLOWED_WIDGET_POSITIONS = frozenset(
    {"top_left", "top_right", "bottom_left", "bottom_right", "center"}
)
ALLOWED_WIDGET_IDS = frozenset(
    {"clock", "system_monitor", "quick_note", "battery", "network", "storage", "uptime"}
)

MAX_CONFIG_JSON_BYTES = 1_048_576  # 1 MB
MAX_IMAGE_FILE_BYTES = 100 * 1024 * 1024  # 100 MB

_WIN_RESERVED_NAMES = frozenset(
    {"CON", "PRN", "AUX", "NUL"}
    | {f"COM{i}" for i in range(1, 10)}
    | {f"LPT{i}" for i in range(1, 10)}
)
_LOCAL_DRIVE_RE = re.compile(r"^[A-Za-z]:$")
_PROFILE_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 _.-]{0,47}$")
_HEX_COLOR_RE = re.compile(r"^#[0-9A-Fa-f]{6}$")
_FILE_ATTRIBUTE_REPARSE_POINT = 0x0400
_DRIVE_REMOTE = 4


class ValidationError(ValueError):
    """Raised when user config, profile data, or media paths fail validation."""


def is_reparse_or_symlink(path: Path) -> bool:
    """Return True if path is a symlink or Windows reparse point (junction/etc.)."""
    try:
        if path.is_symlink():
            return True
    except OSError:
        return True
    if sys.platform == "win32":
        try:
            get_attrs = ctypes.windll.kernel32.GetFileAttributesW
            get_attrs.argtypes = [ctypes.c_wchar_p]
            get_attrs.restype = ctypes.c_uint32
            attrs = get_attrs(str(path))
            if attrs != 0xFFFFFFFF and (attrs & _FILE_ATTRIBUTE_REPARSE_POINT):
                return True
        except Exception:
            pass
    return False


def _has_symlink_ancestor(path: Path) -> bool:
    current = path
    while True:
        if is_reparse_or_symlink(current):
            return True
        parent = current.parent
        if parent == current:
            break
        current = parent
    return False


def _is_remote_drive(drive: str) -> bool:
    if sys.platform != "win32":
        return False
    if not _LOCAL_DRIVE_RE.match(drive):
        return True
    try:
        get_drive_type = ctypes.windll.kernel32.GetDriveTypeW
        get_drive_type.argtypes = [ctypes.c_wchar_p]
        get_drive_type.restype = ctypes.c_uint32
        return int(get_drive_type(drive + "\\")) == _DRIVE_REMOTE
    except Exception:
        return False


def clamp_int(value: object, low: int, high: int, default: int) -> int:
    try:
        if isinstance(value, bool):
            return default
        num = int(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return default
    return max(low, min(high, num))


def clamp_float(value: object, low: float, high: float, default: float) -> float:
    try:
        if isinstance(value, bool):
            return default
        num = float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return default
    if not math.isfinite(num):
        return default
    return max(low, min(high, num))


def validate_hex_color(value: object, default: str = "#111827") -> str:
    if isinstance(value, str) and _HEX_COLOR_RE.match(value.strip()):
        return value.strip().upper()
    return default


def validate_profile_name(name: str) -> str:
    cleaned = name.strip()
    if (
        not cleaned
        or ".." in cleaned
        or cleaned.endswith((".", " "))
        or not _PROFILE_NAME_RE.match(cleaned)
    ):
        raise ValidationError(
            "Profile name must be 1-48 chars (letters, numbers, spaces, '_', '-', '.'), "
            "no trailing dot or traversal."
        )
    stem = cleaned.split(".")[0].upper()
    if stem in _WIN_RESERVED_NAMES:
        raise ValidationError(f"Profile name '{cleaned}' is a reserved Windows device name.")
    return cleaned


def validate_media_path(raw_path: str | Path, *, require_exists: bool = True) -> Path:
    """Resolve and validate a local-only wallpaper media file path.

    Blocks UNC/SMB/network shares, alternate data streams, reserved device names,
    symlinks/junctions, and disallowed file extensions.
    """
    if not raw_path or not str(raw_path).strip():
        raise ValidationError("Media path cannot be empty.")
    text = str(raw_path).strip()
    if "\x00" in text:
        raise ValidationError("Media path contains invalid null byte.")
    if text.startswith(("\\\\", "//")):
        raise ValidationError("Network (UNC) media paths are blocked for security.")

    candidate = Path(text).expanduser()
    if not candidate.is_absolute() and ".." in candidate.parts:
        raise ValidationError("Relative path traversal is not allowed.")

    drive, _ = os.path.splitdrive(str(candidate))
    if drive.startswith(("\\\\", "//")):
        raise ValidationError("Network/device media paths are blocked for security.")

    if candidate.name and ":" in candidate.name:
        raise ValidationError("Alternate data streams are not allowed in media paths.")
    if candidate.stem.upper() in _WIN_RESERVED_NAMES:
        raise ValidationError("Reserved Windows device names are not allowed.")

    if sys.platform == "win32" and drive and _is_remote_drive(drive):
        raise ValidationError("Remote/mapped network drives are blocked for local-only safety.")

    if candidate.exists() or is_reparse_or_symlink(candidate):
        if _has_symlink_ancestor(candidate):
            raise ValidationError("Symlinks and junction points are blocked for security.")

    resolved = candidate.resolve(strict=False)
    r_drive, _ = os.path.splitdrive(str(resolved))
    if r_drive.startswith(("\\\\", "//")) or (
        sys.platform == "win32" and r_drive and _is_remote_drive(r_drive)
    ):
        raise ValidationError("Resolved media path points to a network share.")

    if resolved.suffix.lower() not in ALLOWED_MEDIA_EXTENSIONS:
        raise ValidationError(
            f"Unsupported media format '{resolved.suffix}'. "
            f"Allowed: {', '.join(sorted(ALLOWED_MEDIA_EXTENSIONS))}"
        )
    if resolved.stem.upper() in _WIN_RESERVED_NAMES or ":" in resolved.name:
        raise ValidationError("Invalid media filename.")

    if require_exists:
        if not resolved.exists():
            raise ValidationError(f"Media file not found: {resolved}")
        if not resolved.is_file():
            raise ValidationError(f"Media path is not a regular file: {resolved}")
        if is_reparse_or_symlink(resolved):
            raise ValidationError("Symlinks and junction points are blocked for security.")
    return resolved


def classify_media_kind(path: Path) -> str:
    ext = path.suffix.lower()
    if ext in ALLOWED_VIDEO_EXTENSIONS:
        return "video"
    if ext in ALLOWED_GIF_EXTENSIONS:
        return "gif"
    if ext in ALLOWED_IMAGE_EXTENSIONS:
        return "image"
    raise ValidationError(f"Unsupported media extension: {ext}")


def pack_abgr(hex_color: str, alpha: int) -> int:
    """Pack #RRGGBB and alpha (0..255) into Win32 0xAABBGGRR uint32."""
    color = validate_hex_color(hex_color, "#111827")
    a = clamp_int(alpha, 0, 255, 160)
    r = int(color[1:3], 16)
    g = int(color[3:5], 16)
    b = int(color[5:7], 16)
    return (a << 24) | (b << 16) | (g << 8) | r


def sanitize_note_text(text: object, max_len: int = 500) -> str:
    if not isinstance(text, str):
        return ""
    cleaned = "".join(ch for ch in text if ch in ("\n", "\t") or ord(ch) >= 32)
    return cleaned[:max_len]
