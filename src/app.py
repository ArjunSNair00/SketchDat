from __future__ import annotations

import os
import sys

from src.core.config import AppConfig
from src.core.lifecycle import ApplicationLifecycle


def run() -> int:
    if "--diagnostic" in sys.argv:
        os.environ["DODA_LOG_LEVEL"] = "DEBUG"
        return ApplicationLifecycle(AppConfig(log_level="DEBUG")).run()
    return ApplicationLifecycle(AppConfig()).run()
