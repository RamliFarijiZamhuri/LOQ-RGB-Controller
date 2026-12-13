from __future__ import annotations

import os
import sys
import unittest
from types import SimpleNamespace
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QLabel

from modes.base import RenderContext
from modes.screen_ambilight import ScreenAmbilightMode
from ui.theme import LoadedFonts
from ui.widgets import AnimatedFadeStack, AnimatedPaletteButton, LiveStatusIndicator


def _ensure_qapp() -> QApplication:
    app = QApplication.instance()
    if app is None:
        app = QApplication(sys.argv[:1])
    return app


class TestBatch1Reliability(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = _ensure_qapp()
        cls.fonts = LoadedFonts(ui_family="Segoe UI", mono_family="Consolas")

    def test_screen_ambilight_handles_tiny_capture_without_index_error(self) -> None:
        mode = ScreenAmbilightMode()
        mode.on_activate()

        tiny_shot = SimpleNamespace(width=2, height=1, raw=bytes(8))

        class _FakeMSS:
            monitors = [{"left": 0, "top": 0, "width": 2, "height": 1}]

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def grab(self, monitor):
                return tiny_shot

        ctx = RenderContext(elapsed=0.0, dt=0.016, speed=4, speed_percent=100, brightness_scale=1.0)
        with patch("modes.screen_ambilight.mss.mss", return_value=_FakeMSS()):
            zones = mode.render(ctx)

        self.assertEqual(zones, [(0, 0, 0)] * 4)

    def test_screen_ambilight_rate_limits_lock_screen_warnings_and_resets_status(self) -> None:
        mode = ScreenAmbilightMode()
        mode.on_deactivate()
        self.assertIn("paused", mode.get_status_text().lower())
        mode.on_activate()
        self.assertNotIn("paused", mode.get_status_text().lower())

        class _FailingMSS:
            monitors = [{"left": 0, "top": 0, "width": 1920, "height": 1080}]

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def grab(self, monitor):
                raise RuntimeError("Secure desktop locked")

        ctx = RenderContext(elapsed=0.0, dt=0.016, speed=4, speed_percent=100, brightness_scale=1.0)
        with (
            patch("modes.screen_ambilight.mss.mss", return_value=_FailingMSS()),
            patch("modes.screen_ambilight.logger.warning") as mock_warn,
        ):
            for _ in range(5):
                mode._last_capture = 0.0
                mode.render(ctx)

        self.assertEqual(mock_warn.call_count, 1)

    def test_palette_button_timer_stops_when_hidden_and_runs_only_when_visible_and_active(self) -> None:
        btn = AnimatedPaletteButton("Rainbow", self.fonts)
        # Hidden on construction -> timer must NOT be running
        self.assertFalse(btn._flow_timer.isActive())

        btn.setChecked(True)
        btn.show()
        self.app.processEvents()
        self.assertTrue(btn._flow_timer.isActive())

        btn.hide()
        self.app.processEvents()
        self.assertFalse(btn._flow_timer.isActive())
        btn.deleteLater()

    def test_live_status_indicator_stops_search_timer_when_hidden(self) -> None:
        ind = LiveStatusIndicator(self.fonts)
        # Hidden on construction -> timer must NOT be running
        self.assertFalse(ind._search_timer.isActive())

        ind.show()
        self.app.processEvents()
        self.assertTrue(ind._search_timer.isActive())

        ind.hide()
        self.app.processEvents()
        self.assertFalse(ind._search_timer.isActive())

        ind.set_state(True, "ITE Device(8295)", "")
        ind.show()
        self.app.processEvents()
        self.assertFalse(ind._search_timer.isActive())
        ind.deleteLater()

    def test_animated_fade_stack_stops_previous_animation_on_rapid_switch(self) -> None:
        stack = AnimatedFadeStack()
        stack.addWidget(QLabel("Page 0"))
        stack.addWidget(QLabel("Page 1"))
        stack.show()
        self.app.processEvents()

        stack.setCurrentIndex(1)
        first_anim = stack._anim
        self.assertIsNotNone(first_anim)

        stack.setCurrentIndex(0)
        second_anim = stack._anim
        self.assertIsNotNone(second_anim)
        self.assertIsNot(first_anim, second_anim)
        # Previous animation must have been stopped before starting the new one
        from PySide6.QtCore import QAbstractAnimation

        self.assertEqual(first_anim.state(), QAbstractAnimation.State.Stopped)
        stack.deleteLater()


if __name__ == "__main__":
    unittest.main()
