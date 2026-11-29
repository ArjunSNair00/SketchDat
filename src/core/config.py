from __future__ import annotations

from dataclasses import dataclass
import os


@dataclass(frozen=True)
class AppConfig:
    """Application startup and runtime configuration."""

    app_name: str = "Desktop Overlay Drawing Assistant"
    log_level: str = os.environ.get("DODA_LOG_LEVEL", "INFO")
    default_mode: str = "passthrough"
    overlay_visible_on_start: bool = True
    composer_max_width: int = 1180
    composer_min_width: int = 720
    composer_height: int = 116
    composer_bottom_margin: int = 16
    perf_publish_interval_ms: int = 500
