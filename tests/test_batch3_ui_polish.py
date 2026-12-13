from __future__ import annotations

import os
import sys
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from ui.widgets import ModeTileWidget


def _ensure_qapp() -> QApplication:
    app = QApplication.instance()
    if app is None:
        app = QApplication(sys.argv[:1])
    return app


class TestBatch3UIPolish(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = _ensure_qapp()

    def test_mode_tile_restarts_ambient_timer_on_show_and_resets_hover_on_hide(self) -> None:
        with patch("ui.widgets.prefers_reduced_motion", return_value=False):
            tile = ModeTileWidget("smooth_wave", "Smooth Wave", "Flowing rainbow wave", False)

        # Activated before show (like initial app launch)
        tile.set_active(True)
        self.assertFalse(tile._hover_preview_timer.isActive())

        # Showing the tile must start its ambient preview timer automatically
        tile.show()
        self.app.processEvents()
        self.assertTrue(tile._hover_preview_timer.isActive())

        # Simulate hover then hide (e.g. unfavorited while Favorites filter active)
        tile._hovered = True
        tile._hover_t = 1.0
        tile.hide()
        self.app.processEvents()
        self.assertFalse(tile._hovered)
        self.assertEqual(tile._hover_t, 0.0)
        self.assertFalse(tile._hover_preview_timer.isActive())

        # Re-showing active tile restarts ambient timer again
        tile.show()
        self.app.processEvents()
        self.assertTrue(tile._hover_preview_timer.isActive())
        tile.deleteLater()

    def test_resolve_initial_mode_uses_last_active_mode_when_saved_mode_is_off(self) -> None:
        from main import _resolve_initial_mode_id

        # Cold-start with `--cmd on` or `--cmd toggle` when saved active_mode is "off"
        resolved = _resolve_initial_mode_id(
            initial_mode_override=None,
            saved_active_mode="off",
            last_active_mode="cyberpunk_wave",
            start_off=False,
        )
        self.assertEqual(resolved, "cyberpunk_wave")

        # Explicit CLI override always wins
        self.assertEqual(
            _resolve_initial_mode_id("campfire", "off", "cyberpunk_wave", False),
            "campfire",
        )


if __name__ == "__main__":
    unittest.main()
