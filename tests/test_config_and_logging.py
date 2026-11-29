import logging
import unittest

from src.core.config import AppConfig
from src.core.logging import get_logger, setup_logging


class ConfigAndLoggingTests(unittest.TestCase):
    def test_default_app_config(self) -> None:
        cfg = AppConfig()
        self.assertEqual(cfg.app_name, "Desktop Overlay Drawing Assistant")
        self.assertEqual(cfg.default_mode, "passthrough")
        self.assertTrue(cfg.overlay_visible_on_start)

    def test_structured_logging_setup(self) -> None:
        root_logger = setup_logging("DEBUG")
        self.assertEqual(root_logger.level, logging.DEBUG)
        child = get_logger("overlay_manager")
        self.assertEqual(child.name, "doda.overlay_manager")


if __name__ == "__main__":
    unittest.main()
