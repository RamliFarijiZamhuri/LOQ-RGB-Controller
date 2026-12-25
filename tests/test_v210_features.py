from __future__ import annotations

import unittest

from modes.audio_visualizer import AudioVisualizerMode
from modes.base import VIRTUAL_ZONE_COUNT, RenderContext
from modes.breathing_glow import BreathingGlowMode
from modes.dual_clash import DualClashMode
from modes.heartbeat import HeartbeatMode
from modes.matrix_pulse import MatrixPulseMode
from modes.mic_reactive import MicReactiveMode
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

    def test_custom_accent_overrides_palette_on_all_five_modes(self) -> None:
        red_only = [255, 0, 0]
        settings = {
            "accent_use_palette": {
                "pulse_scanner": False,
                "breathing_glow": False,
                "heartbeat": False,
                "matrix_pulse": False,
                "dual_clash": False,
            },
            "accent_colors": {
                "pulse_scanner": red_only,
                "breathing_glow": red_only,
                "heartbeat": red_only,
                "matrix_pulse": red_only,
                "dual_clash": red_only,
            },
        }

        for cls in (PulseScannerMode, BreathingGlowMode, HeartbeatMode, MatrixPulseMode):
            mode = cls()
            mode.on_activate()
            mode.configure(settings)
            out = mode.render(self._ctx(dt=0.4))
            self.assertEqual(len(out), VIRTUAL_ZONE_COUNT, msg=mode.mode_id)
            # Dominant channel must be red when Accent is pure red
            self.assertGreater(sum(c[0] for c in out), sum(c[2] for c in out), msg=mode.mode_id)

        dual = DualClashMode()
        dual.on_activate()
        dual.configure(settings)
        out_dual = dual.render(self._ctx(dt=0.1))
        self.assertEqual(len(out_dual), VIRTUAL_ZONE_COUNT)
        # Left orb uses pure red accent
        self.assertGreater(out_dual[0][0], out_dual[0][2])

    def test_quantum_ripple_and_step_ladder_render_24_zones(self) -> None:
        for cls in (QuantumRippleMode, StepLadderMode):
            mode = cls()
            mode.on_activate()
            out = mode.render(self._ctx(dt=0.25))
            self.assertEqual(len(out), VIRTUAL_ZONE_COUNT, msg=mode.mode_id)
            for r, g, b in out:
                self.assertTrue(0 <= r <= 255 and 0 <= g <= 255 and 0 <= b <= 255)

    def test_audio_and_mic_modes_react_to_meter_and_fallback(self) -> None:
        loud = _FakeMeter(0.9, 0.9, 0.8, available=True)
        quiet = _FakeMeter(0.0, 0.0, 0.0, available=False)

        vis = AudioVisualizerMode(meter=loud)  # type: ignore[arg-type]
        vis.on_activate()
        out_loud = vis.render(self._ctx(dt=0.2))
        self.assertEqual(len(out_loud), VIRTUAL_ZONE_COUNT)
        self.assertIn("90%", vis.get_status_text())
        self.assertGreater(sum(sum(c) for c in out_loud), 500)
        vis.on_deactivate()
        self.assertTrue(loud.closed)

        mic = MicReactiveMode(meter=quiet)  # type: ignore[arg-type]
        mic.on_activate()
        out_quiet = mic.render(self._ctx(dt=0.2))
        self.assertEqual(len(out_quiet), VIRTUAL_ZONE_COUNT)
        self.assertIn("No active microphone", mic.get_status_text())


if __name__ == "__main__":
    unittest.main()
