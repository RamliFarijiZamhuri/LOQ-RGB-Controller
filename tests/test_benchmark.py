from __future__ import annotations

import unittest
from typing import Sequence

from core.hid_driver import DeviceInfo, RGB


class _StubBenchmarkDriver:
    def __init__(
        self,
        connected: bool = True,
        fail_on_calls: set[int] | None = None,
        last_error: str | None = None,
    ) -> None:
        self.is_connected = connected
        self.device_info = (
            DeviceInfo(0x048D, 0xC993, "ITE Device(8295)", b"fake") if connected else None
        )
        self.last_error = last_error
        self._fail_on = fail_on_calls or set()
        self._send_count = 0
        self.turn_off_calls = 0
        self.reconnect_calls = 0

    def send_frame(
        self,
        zones: Sequence[RGB],
        brightness_level: int = 4,
        speed: int = 4,
        auto_reconnect: bool = True,
        force: bool = False,
    ) -> bool:
        self._send_count += 1
        if self._send_count in self._fail_on:
            self.last_error = f"Simulated write failure #{self._send_count}"
            return False
        return True

    def set_min_write_interval(self, seconds: float) -> None:
        self.min_write_interval = float(seconds)

    def connect(self, force: bool = False) -> bool:
        return self.is_connected

    def turn_off(self, auto_reconnect: bool = True) -> bool:
        self.turn_off_calls += 1
        return self.is_connected

    def force_reconnect(self) -> bool:
        self.reconnect_calls += 1
        return self.is_connected


class TestHardwareBenchmark(unittest.TestCase):
    def test_disconnected_driver_reports_failure_without_faking_metrics(self) -> None:
        from benchmark_hardware import format_markdown_report, run_benchmark

        drv = _StubBenchmarkDriver(connected=False, last_error="Device not found")
        result = run_benchmark(driver=drv, frames=10, target_fps=60.0, idle_sec=0.01)

        self.assertFalse(result.connected)
        self.assertEqual(result.frames_ok, 0)
        self.assertIn("Device not found", result.error or "")

        md = format_markdown_report(result)
        self.assertIn("NOT CONNECTED", md)
        self.assertIn("Device not found", md)

    def test_connected_driver_produces_reproducible_metrics_and_markdown(self) -> None:
        from benchmark_hardware import format_markdown_report, run_benchmark

        drv = _StubBenchmarkDriver(connected=True)
        result = run_benchmark(
            driver=drv,
            frames=12,
            target_fps=60.0,
            idle_sec=0.12,
            engine_keepalive_sec=0.04,
            system_model="Lenovo LOQ 15IRX9",
            os_version="Windows 11 Build 26300",
        )

        self.assertTrue(result.connected)
        self.assertEqual(result.frames_requested, 12)
        self.assertEqual(result.frames_ok, 12)
        self.assertEqual(result.frames_err, 0)
        self.assertGreater(result.achieved_fps, 0.0)
        self.assertGreaterEqual(result.p95_ms, result.avg_ms * 0.0)
        self.assertGreaterEqual(result.max_ms, result.p95_ms)
        self.assertTrue(result.off_ok)
        self.assertTrue(result.keepalive_ok)
        self.assertGreaterEqual(result.engine_keepalive_count, 1)
        self.assertTrue(result.wake_ok)
        self.assertTrue(result.reconnect_ok)

        md = format_markdown_report(result)
        self.assertIn("Lenovo LOQ 15IRX9", md)
        self.assertIn("Windows 11 Build 26300", md)
        self.assertIn("ITE Device(8295)", md)
        self.assertIn("12/12", md)
        self.assertIn("RGBEngine", md)

    def test_engine_keepalive_fails_when_idle_shorter_than_keepalive_interval(self) -> None:
        from benchmark_hardware import run_benchmark

        drv = _StubBenchmarkDriver(connected=True)
        result = run_benchmark(
            driver=drv,
            frames=6,
            target_fps=60.0,
            idle_sec=0.02,
            engine_keepalive_sec=5.0,
        )

        self.assertTrue(result.connected)
        self.assertEqual(result.engine_keepalive_count, 0)
        self.assertFalse(result.keepalive_ok)
        self.assertTrue(result.wake_ok)

    def test_partial_write_failures_are_counted_accurately(self) -> None:
        from benchmark_hardware import run_benchmark

        drv = _StubBenchmarkDriver(connected=True, fail_on_calls={3, 7})
        result = run_benchmark(driver=drv, frames=10, target_fps=60.0, idle_sec=0.01)

        self.assertTrue(result.connected)
        self.assertEqual(result.frames_ok, 8)
        self.assertEqual(result.frames_err, 2)


if __name__ == "__main__":
    unittest.main()
