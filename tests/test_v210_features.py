from __future__ import annotations

import unittest
from unittest.mock import patch

from modes.audio_visualizer import AudioVisualizerMode
from modes.base import VIRTUAL_ZONE_COUNT, RenderContext
from modes.breathing_glow import BreathingGlowMode
from modes.color_cycle import ColorCycleMode
from modes.dual_clash import DualClashMode
from modes.heartbeat import HeartbeatMode
from modes.matrix_pulse import MatrixPulseMode
from modes.pulse_scanner import PulseScannerMode
from modes.quantum_ripple import QuantumRippleMode
from modes.step_ladder import StepLadderMode


class _FakeMeter:
    def __init__(self, master: float, left: float, right: float, available: bool = True) -> None:
        self._val = (master, left, right)
        self.available = available
        self.closed = False

    def read(self) -> tuple[float, float, float]:
        return self._val

    def close(self) -> None:
        self.closed = True


class TestV210Features(unittest.TestCase):
    def _ctx(self, dt: float = 0.05) -> RenderContext:
        return RenderContext(dt=dt, elapsed=0.5, speed=2.0, speed_percent=65, brightness_scale=1.0)

    def test_custom_accent_overrides_palette_on_all_accent_modes(self) -> None:
        red_only = [255, 0, 0]
        blue_only = [0, 0, 255]
        settings = {
            "accent_use_palette": {
                "pulse_scanner": False,
                "breathing_glow": False,
                "heartbeat": False,
                "matrix_pulse": False,
                "dual_clash": False,
                "step_ladder": False,
                "audio_visualizer": False,
            },
            "accent_colors": {
                "pulse_scanner": red_only,
                "breathing_glow": red_only,
                "heartbeat": red_only,
                "matrix_pulse": red_only,
                "dual_clash": red_only,
                "step_ladder": red_only,
                "audio_visualizer": red_only,
            },
            "dual_clash_right_color": blue_only,
            "step_ladder_zone_colors": [red_only] * 4,
        }

        for cls in (PulseScannerMode, BreathingGlowMode, HeartbeatMode, MatrixPulseMode, StepLadderMode):
            mode = cls()
            mode.on_activate()
            mode.configure(settings)
            out = mode.render(self._ctx(dt=0.4))
            self.assertEqual(len(out), VIRTUAL_ZONE_COUNT, msg=mode.mode_id)
            self.assertGreater(sum(c[0] for c in out), sum(c[2] for c in out), msg=mode.mode_id)

        dual = DualClashMode()
        dual.on_activate()
        dual.configure(settings)
        out_dual = dual.render(self._ctx(dt=0.1))
        self.assertEqual(len(out_dual), VIRTUAL_ZONE_COUNT)
        self.assertGreater(out_dual[0][0], out_dual[0][2])
        self.assertGreater(out_dual[-1][2], out_dual[-1][0])

        vis = AudioVisualizerMode(meter=_FakeMeter(0.8, 0.8, 0.8, available=True))  # type: ignore[arg-type]
        vis.on_activate()
        vis.configure({**settings, "audio_style": "left_right", "audio_zone_colors": [red_only] * 4})
        out_vis = vis.render(self._ctx(dt=0.25))
        self.assertGreater(sum(c[0] for c in out_vis), sum(c[2] for c in out_vis))

    def test_new_modes_render_24_zones(self) -> None:
        for cls in (QuantumRippleMode, StepLadderMode, ColorCycleMode):
            mode = cls()
            mode.on_activate()
            out = mode.render(self._ctx(dt=0.25))
            self.assertEqual(len(out), VIRTUAL_ZONE_COUNT, msg=mode.mode_id)
            for r, g, b in out:
                self.assertTrue(0 <= r <= 255 and 0 <= g <= 255 and 0 <= b <= 255)

    def test_audio_mode_reacts_to_meter_and_fallback(self) -> None:
        loud = _FakeMeter(0.9, 0.9, 0.8, available=True)

        vis = AudioVisualizerMode(meter=loud)  # type: ignore[arg-type]
        vis.on_activate()
        out_loud = vis.render(self._ctx(dt=0.2))
        self.assertEqual(len(out_loud), VIRTUAL_ZONE_COUNT)
        self.assertIn("90%", vis.get_status_text())
        self.assertGreater(sum(sum(c) for c in out_loud), 500)
        vis.on_deactivate()
        self.assertTrue(loud.closed)

    def test_palette_loop_wrap_has_no_color_snap(self) -> None:
        # Advance just up to and across multiple loop wraps with a tiny step to catch any snap.
        tiny_ctx = self._ctx(dt=1e-3)
        for cls in (DualClashMode, StepLadderMode, HeartbeatMode):
            mode = cls()
            mode.on_activate()
            prev = mode.render(tiny_ctx)
            prev_phase = mode._phase
            wraps = 0
            for _ in range(15000):
                cur = mode.render(tiny_ctx)
                if mode._phase < prev_phase:
                    wraps += 1
                    max_delta = max(
                        abs(c[ch] - p[ch]) for c, p in zip(cur, prev) for ch in range(3)
                    )
                    self.assertLessEqual(max_delta, 4, msg=f"{mode.mode_id} snapped at wrap: {max_delta}")
                    if wraps >= 3:
                        break
                prev = cur
                prev_phase = mode._phase
            self.assertGreaterEqual(wraps, 3, msg=f"{mode.mode_id} did not wrap 3 times")

    def test_ambilight_reuses_mss_handle_and_closes_on_deactivate_or_error(self) -> None:
        from modes.screen_ambilight import ScreenAmbilightMode

        class _Shot:
            width = 8
            height = 4
            raw = bytes([0, 128, 255, 255]) * (8 * 4)

        created = []

        class _FakeMss:
            monitors = [{}, {"left": 0, "top": 0, "width": 8, "height": 4}]

            def __init__(self, fail: bool = False) -> None:
                self.fail = fail
                self.closed = False
                created.append(self)

            def grab(self, _mon):
                if self.fail:
                    raise RuntimeError("grab failed")
                return _Shot()

            def close(self) -> None:
                self.closed = True

        mode = ScreenAmbilightMode()
        mode.on_activate()
        with patch("modes.screen_ambilight.mss.mss", side_effect=lambda: _FakeMss()):
            mode._capture_4_slices(1.0)
            mode._capture_4_slices(1.0)
        self.assertEqual(len(created), 1)
        self.assertFalse(created[0].closed)
        mode.on_deactivate()
        self.assertTrue(created[0].closed)

        with patch("modes.screen_ambilight.mss.mss", side_effect=lambda: _FakeMss(fail=True)):
            with self.assertRaises(RuntimeError):
                mode._capture_4_slices(1.0)
        self.assertEqual(len(created), 2)
        self.assertTrue(created[1].closed)


if __name__ == "__main__":
    unittest.main()
