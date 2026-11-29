from __future__ import annotations

from src.core.config import AppConfig
from src.core.lifecycle import ApplicationLifecycle


def run() -> int:
    lifecycle = ApplicationLifecycle(AppConfig())
    return lifecycle.run()
