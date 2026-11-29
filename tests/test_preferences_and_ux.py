from pathlib import Path
import re
import tempfile
import unittest

from pydantic import ValidationError

from src.core.preferences import AppPreferences, PreferencesStore
from src.persistence.schema import ProjectDocumentSettings


class PreferencesAndUXTests(unittest.TestCase):
    def test_preferences_validation_bounds(self) -> None:
        p = AppPreferences()
        self.assertEqual(p.startup_mode, "passthrough")
        self.assertFalse(p.show_diagnostics)
        self.assertAlmostEqual(p.animation_speed, 1.0)

        with self.assertRaises(ValidationError):
            AppPreferences(default_stroke_width=0.1)
        with self.assertRaises(ValidationError):
            AppPreferences(animation_speed=5.0)
        with self.assertRaises(ValidationError):
            AppPreferences(sound_volume=1.5)
        with self.assertRaises(ValidationError):
            AppPreferences(autosave_interval_sec=1.0)
        with self.assertRaises(ValidationError):
            AppPreferences(startup_mode="invalid")

    def test_preferences_atomic_roundtrip_and_corrupt_fallback(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "preferences.json"
            store = PreferencesStore(prefs_path=path)

            # Missing file -> defaults
            d = store.load()
            self.assertEqual(d.grid_size, 40.0)

            custom = AppPreferences(
                default_stroke_width=4.5,
                grid_size=20.0,
                animation_speed=1.5,
                sound_enabled=False,
                sound_volume=0.8,
                autosave_interval_sec=30.0,
                startup_mode="select",
                show_diagnostics=True,
            )
            store.save(custom)
            loaded = store.load()
            self.assertEqual(loaded, custom)

            # Corrupt file -> safe fallback to defaults
            path.write_text("{corrupt json", encoding="utf-8")
            fallback = store.load()
            self.assertEqual(fallback, AppPreferences())

    def test_global_preferences_independent_of_project_document_settings(self) -> None:
        proj_settings = ProjectDocumentSettings(background_enabled=True, background_opacity=0.75)
        prefs = AppPreferences(sound_enabled=False, show_diagnostics=True)
        self.assertFalse(hasattr(prefs, "background_enabled"))
        self.assertFalse(hasattr(proj_settings, "sound_enabled"))

    def test_qml_shortcuts_and_ux_contracts(self) -> None:
        cw = Path("src/qml/ComposerWindow.qml").read_text(encoding="utf-8")
        tb = Path("src/qml/Toolbar.qml").read_text(encoding="utf-8")

        # Unique Shortcut sequences in ComposerWindow
        seqs = re.findall(r'Shortcut\s*\{\s*sequence:\s*([^;]+);', cw)
        self.assertEqual(len(seqs), len(set(seqs)), f"Duplicate shortcut sequences: {seqs}")

        # Required UX controls present
        self.assertIn("settingsWindow", cw)
        self.assertIn("appState.showDiagnostics", cw)
        self.assertIn("onClosing:", cw)
        self.assertIn("scale: pressed ? 0.93 : 1.0", tb)


if __name__ == "__main__":
    unittest.main()
