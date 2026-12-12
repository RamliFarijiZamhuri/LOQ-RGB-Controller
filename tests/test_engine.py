from __future__ import annotations

import threading
import time
import unittest
from typing import Sequence

from core.engine import RGBEngine, downsample_24_to_4, frames_exceed_threshold
from core.hid_driver import DeviceInfo, RGB, ZoneColors
from modes.base import BaseMode, RenderContext


class _MockDriver:
    def __init__(self, connected: bool = True, turn_off_ok: bool = True, send_ok: bool = True) -> None:
        self.is_connected = connected
        self.device_info = (
            DeviceInfo(0x048D, 0xC993, "ITE Device(8295)", b"fake") if connected else None
        )
        self.last_error: str | None = None
        self.turn_off_ok = turn_off_ok
        self.send_ok = send_ok
        self.sent_frames: list[tuple[ZoneColors, int, int]] = []
        self.forced_writes = 0
        self.turn_off_calls = 0
        self.force_reconnect_calls = 0
        self.closed = False

    def set_min_write_interval(self, seconds: float) -> None:
        self.min_write_interval = seconds

    def connect(self, force: bool = False) -> bool:
        return self.is_connected

    def force_reconnect(self) -> bool:
        self.force_reconnect_calls += 1
        return self.is_connected

    def send_frame(
        self,
        zones: Sequence[RGB],
        brightness_level: int = 4,
        speed: int = 4,
        auto_reconnect: bool = True,
        force: bool = False,
    ) -> bool:
        if not self.send_ok:
            self.is_connected = False
            self.last_error = "Simulated HID write failure"
            return False
        if force:
            self.forced_writes += 1
        self.sent_frames.append((tuple(zones), brightness_level, speed))  # type: ignore[arg-type]
        return True

    def turn_off(self, auto_reconnect: bool = True) -> bool:
        self.turn_off_calls += 1
        if not self.turn_off_ok:
            self.is_connected = False
            self.last_error = "Simulated Hardware Off failure"
            return False
        return True

    def close(self) -> None:
        self.closed = True
        self.is_connected = False


class _TrackingMode(BaseMode):
    def __init__(self, mode_id: str, color: RGB, animated: bool = False) -> None:
        self.mode_id = mode_id
        self.name = mode_id.title()
        self.is_animated = animated
        self._color = color
        self.activate_count = 0
        self.deactivate_count = 0

    def on_activate(self) -> None:
        self.activate_count += 1

    def on_deactivate(self) -> None:
        self.deactivate_count += 1

    def render(self, ctx: RenderContext) -> Sequence[RGB]:
        return [self._color] * 4


class _FlakyRenderMode(BaseMode):
    mode_id = "flaky"
    name = "Flaky Mode"
    is_animated = True

    def __init__(self) -> None:
        self.fail = True
        self.rendered_after_recovery = threading.Event()

    def render(self, ctx: RenderContext) -> Sequence[RGB]:
        if self.fail:
            raise RuntimeError("boom in render")
        self.rendered_after_recovery.set()
        return [(0, 200, 100)] * 4


class _RampAnimatedMode(BaseMode):
    """Animated mode producing changing RGB values every frame for pacing tests."""

    mode_id = "ramp"
    name = "Ramp"
    is_animated = True
    bypass_smoothing = True

    def __init__(self) -> None:
        self._step = 0

    def render(self, ctx: RenderContext) -> Sequence[RGB]:
        self._step = (self._step + 15) % 240
        c = self._step + 10
        return [(c, 255 - c, 128)] * 4


class TestEngineLifecycle(unittest.TestCase):
    def test_downsample_24_to_4_averages_each_6_virtual_zones(self) -> None:
        virtual = (
            [(60, 0, 0)] * 6
            + [(0, 120, 0)] * 6
            + [(0, 0, 180)] * 6
            + [(240, 240, 240)] * 6
        )
        self.assertEqual(
            downsample_24_to_4(virtual),
            ((60, 0, 0), (0, 120, 0), (0, 0, 180), (240, 240, 240)),
        )

    def test_frames_exceed_threshold_snaps_to_true_zero(self) -> None:
        prev = ((1, 0, 0), (0, 0, 0), (0, 0, 0), (0, 0, 0))
        curr = ((0, 0, 0), (0, 0, 0), (0, 0, 0), (0, 0, 0))
        # Even though delta is 1 (< threshold 3), settling to pure 0 MUST emit
        self.assertTrue(frames_exceed_threshold(curr, prev, threshold=3))

    def test_off_then_switch_mode_does_not_double_deactivate(self) -> None:
        driver = _MockDriver(connected=True, turn_off_ok=True)
        engine = RGBEngine(driver, target_fps=60.0)  # type: ignore[arg-type]
        m1 = _TrackingMode("m1", (255, 0, 0))
        m2 = _TrackingMode("m2", (0, 255, 0))
        engine.register_modes([m1, m2])

        engine.set_mode("m1")
        engine.start()
        try:
            time.sleep(0.05)
            self.assertEqual(m1.activate_count, 1)
            self.assertEqual(m1.deactivate_count, 0)

            engine.set_lights_enabled(False)
            self.assertEqual(m1.deactivate_count, 1)
            self.assertEqual(driver.turn_off_calls, 1)

            # Switching from Off to m2 must NOT deactivate m1 a second time
            engine.set_mode("m2")
            self.assertEqual(m1.deactivate_count, 1)
            self.assertEqual(m2.activate_count, 1)
        finally:
            engine.stop()

        # Idempotent stop when already stopped
        engine.stop()
        self.assertEqual(m2.deactivate_count, 1)
        self.assertTrue(driver.closed)

    def test_lights_off_failure_notifies_connection_and_status(self) -> None:
        driver = _MockDriver(connected=True, turn_off_ok=False)
        engine = RGBEngine(driver, target_fps=60.0)  # type: ignore[arg-type]
        m1 = _TrackingMode("m1", (255, 0, 0))
        engine.register_modes([m1])

        conn_events: list[tuple[bool, str | None]] = []
        statuses: list[str] = []
        engine.set_callbacks(
            on_connection_changed=lambda ok, _info, err: conn_events.append((ok, err)),
            on_status_changed=lambda msg: statuses.append(msg),
        )

        engine.set_mode("m1")
        engine.start()
        try:
            engine.set_lights_enabled(False)
            self.assertTrue(any("failed" in s.lower() for s in statuses))
            self.assertTrue(any((not ok and err and "Hardware Off" in err) for ok, err in conn_events))
        finally:
            engine.stop()

    def test_render_exception_is_isolated_reported_and_recovers(self) -> None:
        driver = _MockDriver(connected=True)
        engine = RGBEngine(driver, target_fps=60.0)  # type: ignore[arg-type]
        flaky = _FlakyRenderMode()
        engine.register_modes([flaky])

        statuses: list[str] = []
        engine.set_callbacks(on_status_changed=lambda msg: statuses.append(msg))
        engine.set_mode("flaky")
        engine.start()
        try:
            deadline = time.monotonic() + 1.0
            while time.monotonic() < deadline and not any("Mode error" in s for s in statuses):
                time.sleep(0.02)
            self.assertTrue(any("boom in render" in s for s in statuses))

            # Recover and confirm worker loop is still alive and renders cleanly
            flaky.fail = False
            self.assertTrue(flaky.rendered_after_recovery.wait(timeout=1.0))
            self.assertTrue(engine.is_running)
        finally:
            engine.stop()

    def test_handle_system_resume_reapplies_hardware_off_when_paused(self) -> None:
        driver = _MockDriver(connected=True, turn_off_ok=True)
        engine = RGBEngine(driver, target_fps=60.0)  # type: ignore[arg-type]
        m1 = _TrackingMode("m1", (0, 128, 255))
        engine.register_modes([m1])
        engine.set_mode("m1")
        engine.start()
        try:
            engine.set_lights_enabled(False)
            before = driver.turn_off_calls
            engine.handle_system_resume()
            self.assertGreaterEqual(driver.force_reconnect_calls, 1)
            self.assertEqual(driver.turn_off_calls, before + 1)
        finally:
            engine.stop()

    def test_set_fps_updates_driver_pacing_and_caps_write_rate(self) -> None:
        driver = _MockDriver(connected=True)
        engine = RGBEngine(driver, target_fps=60.0)  # type: ignore[arg-type]
        self.assertAlmostEqual(driver.min_write_interval, (1.0 / 60.0) * 0.85, places=4)

        engine.set_fps(15.0)
        self.assertEqual(engine.target_fps, 15.0)
        self.assertAlmostEqual(driver.min_write_interval, (1.0 / 15.0) * 0.85, places=4)

        ramp = _RampAnimatedMode()
        engine.register_modes([ramp])
        engine.set_mode("ramp")
        engine.start()
        try:
            time.sleep(0.40)
            writes_15 = len(driver.sent_frames)
            # At 15 FPS (~66.7ms/frame) over 0.40s, writes stay well below 60 FPS (~24 writes)
            self.assertGreaterEqual(writes_15, 2)
            self.assertLessEqual(writes_15, 10)
        finally:
            engine.stop()

    def test_idle_keepalive_refreshes_hid_while_armed(self) -> None:
        driver = _MockDriver(connected=True)
        # Short keepalive window for deterministic test (mirrors Ripple Type sitting pitch-black idle)
        engine = RGBEngine(driver, target_fps=60.0, idle_keepalive_sec=0.06)  # type: ignore[arg-type]
        idle_black = _TrackingMode("ripple_idle", (0, 0, 0), animated=True)
        engine.register_modes([idle_black])
        engine.set_mode("ripple_idle")
        engine.start()
        try:
            deadline = time.monotonic() + 1.5
            while time.monotonic() < deadline and driver.forced_writes < 2:
                time.sleep(0.02)
            self.assertGreaterEqual(driver.forced_writes, 2)
        finally:
            engine.stop()


if __name__ == "__main__":
    unittest.main()
