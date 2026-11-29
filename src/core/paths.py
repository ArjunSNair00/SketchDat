from __future__ import annotations

import os
from pathlib import Path
import sys

APP_NAME = "Desktop Overlay Drawing Assistant"
APP_VERSION = "1.0.0"
APP_DESCRIPTION = "Transparent always-on-top desktop visual composition and annotation assistant."


def is_frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


def get_resource_root() -> Path:
    """Return the root directory for bundled assets & QML (works in dev and PyInstaller frozen mode)."""
    meipass = getattr(sys, "_MEIPASS", None)
    if is_frozen() and meipass:
        return Path(meipass)
    return Path(__file__).resolve().parent.parent.parent


def get_qml_dir() -> Path:
    return get_resource_root() / "src" / "qml"


def get_assets_dir() -> Path:
    return get_resource_root() / "assets"


def get_user_data_dir() -> Path:
    """Return a user-writable directory for preferences, autosave, recent projects, and logs."""
    if sys.platform == "win32":
        base = os.environ.get("LOCALAPPDATA", "").strip()
        if base:
            return Path(base) / "DesktopOverlayDrawingAssistant"
        return Path.home() / "AppData" / "Local" / "DesktopOverlayDrawingAssistant"
    return Path.home() / ".desktop_overlay_drawing_assistant"
