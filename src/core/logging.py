from __future__ import annotations

import logging
from logging.handlers import RotatingFileHandler
import sys

from src.core.paths import get_user_data_dir
from typing import Optional


_CONFIGURED = False


def setup_logging(level: str = "INFO") -> logging.Logger:
    """Configure structured application logging and install a safe global exception hook."""
    global _CONFIGURED
    root_logger = logging.getLogger("doda")

    if not _CONFIGURED:
        handler = logging.StreamHandler(sys.stdout)
        formatter = logging.Formatter(
            fmt="%(asctime)s | %(levelname)-7s | %(name)s | %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
        )
        handler.setFormatter(formatter)
        root_logger.addHandler(handler)
        try:
            log_dir = get_user_data_dir() / "logs"
            log_dir.mkdir(parents=True, exist_ok=True)
            f_handler = RotatingFileHandler(
                str(log_dir / "doda.log"),
                maxBytes=2 * 1024 * 1024,
                backupCount=3,
                encoding="utf-8",
            )
            f_handler.setFormatter(formatter)
            root_logger.addHandler(f_handler)
        except OSError:
            pass
        root_logger.propagate = False

        def _handle_exception(exc_type, exc_value, exc_traceback) -> None:
            if issubclass(exc_type, KeyboardInterrupt):
                sys.__excepthook__(exc_type, exc_value, exc_traceback)
                return
            root_logger.critical(
                "Unhandled exception",
                exc_info=(exc_type, exc_value, exc_traceback),
            )

        sys.excepthook = _handle_exception
        _CONFIGURED = True

    numeric_level = getattr(logging, level.upper(), logging.INFO)
    root_logger.setLevel(numeric_level)
    return root_logger


def get_logger(name: Optional[str] = None) -> logging.Logger:
    if not name:
        return logging.getLogger("doda")
    return logging.getLogger(f"doda.{name}")
