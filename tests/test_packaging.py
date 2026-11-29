import os
from pathlib import Path
import struct
import sys
import unittest
from unittest.mock import patch

from src.core.paths import (
    APP_NAME,
    APP_VERSION,
    get_assets_dir,
    get_qml_dir,
    get_resource_root,
    get_user_data_dir,
)


class PackagingAndPathsTests(unittest.TestCase):
    def test_dev_resource_paths_exist(self) -> None:
        root = get_resource_root()
        self.assertTrue(root.exists())
        qml = get_qml_dir()
        self.assertTrue((qml / "OverlayWindow.qml").exists())
        self.assertTrue((qml / "ComposerWindow.qml").exists())
        self.assertTrue((qml / "Toolbar.qml").exists())
        assets = get_assets_dir()
        self.assertTrue((assets / "app_icon.ico").exists())
        self.assertTrue((assets / "app_icon.svg").exists())

    def test_frozen_meipass_resource_resolution(self) -> None:
        fake_meipass = "/tmp/fake_meipass_bundle"
        with patch.object(sys, "frozen", True, create=True), patch.object(
            sys, "_MEIPASS", fake_meipass, create=True
        ):
            self.assertEqual(get_resource_root(), Path(fake_meipass))
            self.assertEqual(get_qml_dir(), Path(fake_meipass) / "src" / "qml")
            self.assertEqual(get_assets_dir(), Path(fake_meipass) / "assets")

    def test_windows_user_data_dir_uses_localappdata(self) -> None:
        with patch.object(sys, "platform", "win32"), patch.dict(
            os.environ, {"LOCALAPPDATA": r"C:\Users\Test\AppData\Local"}
        ):
            d = get_user_data_dir()
            self.assertIn("DesktopOverlayDrawingAssistant", str(d))
            self.assertIn("AppData", str(d))

    def test_icon_and_packaging_artifacts_consistency(self) -> None:
        ico = Path("assets/app_icon.ico").read_bytes()
        reserved, itype, count = struct.unpack("<HHH", ico[:6])
        self.assertEqual((reserved, itype, count), (0, 1, 4))

        spec = Path("packaging/DesktopOverlayDrawingAssistant.spec").read_text(encoding="utf-8")
        self.assertIn("console=False", spec)
        self.assertIn("PySide6.QtWebEngineCore", spec)
        self.assertIn("src/qml", spec)

        iss = Path("packaging/installer.iss").read_text(encoding="utf-8")
        self.assertIn(APP_NAME, iss)
        self.assertIn(APP_VERSION, iss)


if __name__ == "__main__":
    unittest.main()
