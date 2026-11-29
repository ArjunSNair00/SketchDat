from __future__ import annotations

import json
import os
from pathlib import Path
import tempfile
from typing import Optional

from pydantic import BaseModel, validator

from src.core.logging import get_logger
from src.core.paths import get_user_data_dir
from src.scene.models import model_from_dict, model_to_dict

logger = get_logger("preferences")


class AppPreferences(BaseModel):
    """Global application preferences persisted separately from individual project files."""

    # Drawing
    default_stroke_color: str = "#38BDF8"
    default_fill_color: str = "transparent"
    default_stroke_width: float = 3.0
    randomize_shape_color: bool = True
    grid_size: float = 40.0

    # Animation
    animations_enabled: bool = True
    animation_speed: float = 1.0

    # Audio
    sound_enabled: bool = True
    sound_volume: float = 0.45

    # Application
    autosave_interval_sec: float = 15.0
    startup_mode: str = "passthrough"
    show_diagnostics: bool = False

    @validator("default_stroke_width")
    def _validate_sw(cls, v: float) -> float:
        if not (0.5 <= v <= 20.0):
            raise ValueError("default_stroke_width must be between 0.5 and 20.0")
        return v

    @validator("grid_size")
    def _validate_grid(cls, v: float) -> float:
        if not (10.0 <= v <= 200.0):
            raise ValueError("grid_size must be between 10 and 200")
        return v

    @validator("animation_speed")
    def _validate_speed(cls, v: float) -> float:
        if not (0.25 <= v <= 3.0):
            raise ValueError("animation_speed must be between 0.25 and 3.0")
        return v

    @validator("sound_volume")
    def _validate_vol(cls, v: float) -> float:
        if not (0.0 <= v <= 1.0):
            raise ValueError("sound_volume must be between 0.0 and 1.0")
        return v

    @validator("autosave_interval_sec")
    def _validate_autosave(cls, v: float) -> float:
        if not (5.0 <= v <= 300.0):
            raise ValueError("autosave_interval_sec must be between 5 and 300")
        return v

    @validator("startup_mode")
    def _validate_mode(cls, v: str) -> str:
        if v not in {"passthrough", "select"}:
            raise ValueError("startup_mode must be 'passthrough' or 'select'")
        return v


class PreferencesStore:
    """Atomic JSON persistence for global AppPreferences."""

    def __init__(self, prefs_path: Optional[Path] = None) -> None:
        self._path = (
            prefs_path
            if prefs_path is not None
            else get_user_data_dir() / "preferences.json"
        )

    @property
    def path(self) -> Path:
        return self._path

    def load(self) -> AppPreferences:
        if not self._path.exists():
            return AppPreferences()
        try:
            raw = json.loads(self._path.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                return model_from_dict(AppPreferences, raw)
        except Exception as exc:
            logger.warning("Failed to load preferences (%s); using defaults.", exc)
        return AppPreferences()

    def save(self, prefs: AppPreferences) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        payload = json.dumps(model_to_dict(prefs), indent=2, sort_keys=True)
        tmp_path: Optional[Path] = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="w",
                encoding="utf-8",
                dir=str(self._path.parent),
                prefix=".prefs_",
                suffix=".tmp",
                delete=False,
            ) as tmp:
                tmp_path = Path(tmp.name)
                tmp.write(payload)
                tmp.flush()
                os.fsync(tmp.fileno())
            os.replace(str(tmp_path), str(self._path))
            tmp_path = None
        except OSError as exc:
            logger.warning("Failed to save preferences: %s", exc)
        finally:
            if tmp_path is not None and tmp_path.exists():
                try:
                    tmp_path.unlink()
                except OSError:
                    pass
