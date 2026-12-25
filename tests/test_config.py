from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from core.config import CURRENT_CONFIG_VERSION, DEFAULT_CONFIG, ConfigManager


class TestConfigManager(unittest.TestCase):
    def test_corrupt_json_is_backed_up_and_not_silently_destroyed(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cfg_path = Path(tmp) / "config.json"
            raw_corrupt = '{"brightness": 4, "active_mode": "static"'  # truncated JSON
            cfg_path.write_text(raw_corrupt, encoding="utf-8")

            mgr = ConfigManager(config_path=cfg_path)
            self.assertIsNotNone(mgr.load_error)
            self.assertEqual(mgr.get("brightness"), DEFAULT_CONFIG["brightness"])

            backup = cfg_path.with_name(f"{cfg_path.name}.corrupt.bak")
            self.assertTrue(backup.is_file())
            self.assertEqual(backup.read_text(encoding="utf-8"), raw_corrupt)

    def test_single_invalid_field_preserves_other_user_settings(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cfg_path = Path(tmp) / "config.json"
            user_data = {
                "config_version": CURRENT_CONFIG_VERSION,
                "active_mode": "campfire",
                "last_active_mode": "campfire",
                "active_profile": "profile_3",
                "last_active_profile": "profile_3",
                "favorite_modes": ["campfire", "starlight", "meteor_shower"],
                "brightness": "not-a-number",  # corrupted single field!
                "fps": None,                   # corrupted single field!
                "palette": "UnknownPalette",   # invalid palette
                "static_colors": [[10, 20, 30], ["bad", 0, 0], [1, 2, 3], [4, 5, 6]],
                "reactive_color": [999, -5, "x"],
                "profiles": {
                    "profile_3": {
                        "mode": "starlight",
                        "palette": "Vaporwave",
                        "speed": None,  # bad field inside valid profile
                        "brightness": 3,
                        "smoothness": 80,
                    }
                },
            }
            cfg_path.write_text(json.dumps(user_data), encoding="utf-8")

            mgr = ConfigManager(config_path=cfg_path)
            self.assertIsNone(mgr.load_error)
            # Valid user preferences MUST be preserved
            self.assertEqual(mgr.get("active_mode"), "campfire")
            self.assertEqual(mgr.get("active_profile"), "profile_3")
            self.assertEqual(mgr.get("favorite_modes"), ["campfire", "starlight", "meteor_shower"])
            self.assertEqual(mgr.get_profile("profile_3")["mode"], "starlight")
            self.assertEqual(mgr.get_profile("profile_3")["palette"], "Vaporwave")
            self.assertEqual(mgr.get_profile("profile_3")["brightness"], 3)
            self.assertEqual(mgr.get_profile("profile_3")["smoothness"], 80)

            # Only broken fields fall back / clamp safely
            self.assertEqual(mgr.get("brightness"), 4)
            self.assertEqual(mgr.get("fps"), 60)
            self.assertEqual(mgr.get("palette"), "Cyberpunk")
            self.assertEqual(mgr.get("static_colors")[0], [10, 20, 30])
            self.assertEqual(mgr.get("reactive_color")[0], 255)
            self.assertEqual(mgr.get("reactive_color")[1], 0)

    def test_legacy_migration_v1_and_removed_modes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cfg_path = Path(tmp) / "config.json"
            legacy = {
                "config_version": 1,
                "active_mode": "audio_visualizer",
                "last_active_mode": "reactive_typing",
                "favorite_modes": ["Audio Visualizer", "reactive_typing", "off"],
                "palette": "Pastel",
                "brightness": 80,
                "speed": 75,
                "smoothness": 42,
            }
            cfg_path.write_text(json.dumps(legacy), encoding="utf-8")

            mgr = ConfigManager(config_path=cfg_path)
            self.assertEqual(mgr.get("config_version"), CURRENT_CONFIG_VERSION)
            self.assertEqual(mgr.get("active_mode"), "audio_visualizer")
            self.assertEqual(mgr.get("last_active_mode"), "ripple_type")
            self.assertEqual(mgr.get("favorite_modes"), ["audio_visualizer", "ripple_type"])
            self.assertEqual(mgr.get("brightness"), 4)
            self.assertEqual(mgr.get("speed"), 4)
            self.assertEqual(mgr.get_profile("profile_1")["mode"], "ripple_type")
            self.assertEqual(mgr.get_profile("profile_1")["palette"], "Pastel")


if __name__ == "__main__":
    unittest.main()
