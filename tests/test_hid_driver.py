from __future__ import annotations

import unittest
from unittest.mock import patch

from core import hid_driver
from core.hid_driver import (
    CMD_RGB_CONTROL,
    HW_BRIGHTNESS_HIGH,
    HW_BRIGHTNESS_OFF,
    MODE_OFF,
    MODE_STATIC,
    REPORT_ID,
    REPORT_LENGTH,
    TARGET_USAGE,
    TARGET_USAGE_PAGE,
    VENDOR_ID,
    ITEKeyboardDriver,
)


class _FakeHIDDevice:
    def __init__(self, write_results: list[int | Exception]) -> None:
        self._results = list(write_results)
        self.opened_paths: list[bytes] = []
        self.sent_packets: list[bytes] = []
        self.closed = False

    def open_path(self, path: bytes) -> None:
        self.opened_paths.append(path)

    def send_feature_report(self, packet: bytes) -> int:
        self.sent_packets.append(bytes(packet))
        if not self._results:
            return len(packet)
        outcome = self._results.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome

    def close(self) -> None:
        self.closed = True


class TestHIDDriver(unittest.TestCase):
    def test_build_feature_report_active_and_brightness_scaling(self) -> None:
        zones = ((200, 100, 40), (0, 255, 0), (0, 0, 255), (255, 255, 255))

        pkt_max = ITEKeyboardDriver.build_feature_report(zones, brightness_level=4, speed=4)
        self.assertEqual(len(pkt_max), REPORT_LENGTH)
        self.assertEqual(pkt_max[0], REPORT_ID)
        self.assertEqual(pkt_max[1], CMD_RGB_CONTROL)
        self.assertEqual(pkt_max[2], MODE_STATIC)
        self.assertEqual(pkt_max[3], 4)
        self.assertEqual(pkt_max[4], HW_BRIGHTNESS_HIGH)
        self.assertEqual(list(pkt_max[5:8]), [200, 100, 40])
        self.assertEqual(pkt_max[17:], bytes(16))

        # Level 1 = 25% software RGB scale, hardware byte[4] MUST remain 0x02
        pkt_low = ITEKeyboardDriver.build_feature_report(zones, brightness_level=1, speed=99)
        self.assertEqual(pkt_low[3], 4)  # speed clamped to 4
        self.assertEqual(pkt_low[4], HW_BRIGHTNESS_HIGH)
        self.assertEqual(list(pkt_low[5:8]), [50, 25, 10])

    def test_build_feature_report_true_hardware_off_when_all_black_or_power_off(self) -> None:
        black = ((0, 0, 0), (0, 0, 0), (0, 0, 0), (0, 0, 0))
        pkt_black = ITEKeyboardDriver.build_feature_report(black, brightness_level=4, speed=4)
        pkt_off = ITEKeyboardDriver.build_feature_report(
            ((255, 255, 255),) * 4, brightness_level=4, speed=4, power_off=True
        )
        for pkt in (pkt_black, pkt_off):
            self.assertEqual(len(pkt), REPORT_LENGTH)
            self.assertEqual(pkt[0], REPORT_ID)
            self.assertEqual(pkt[1], CMD_RGB_CONTROL)
            self.assertEqual(pkt[2], MODE_OFF)
            self.assertEqual(pkt[3], 0x01)
            self.assertEqual(pkt[4], HW_BRIGHTNESS_OFF)
            self.assertEqual(pkt[5:], bytes(REPORT_LENGTH - 5))

    def test_retry_negative_length_disconnects_and_records_error(self) -> None:
        fake_infos = [
            {
                "vendor_id": VENDOR_ID,
                "product_id": 0xC993,
                "usage_page": TARGET_USAGE_PAGE,
                "usage": TARGET_USAGE,
                "product_string": "ITE Device(8295)",
                "path": b"\\\\?\\hid#fake",
            }
        ]
        created: list[_FakeHIDDevice] = []

        def fake_device_factory() -> _FakeHIDDevice:
            # First handle fails twice (initial + fast wake retry); reconnected handle also fails with -1
            dev = _FakeHIDDevice([-1, -1])
            created.append(dev)
            return dev

        with patch.object(hid_driver.hid, "enumerate", return_value=fake_infos), patch.object(
            hid_driver.hid, "device", side_effect=fake_device_factory
        ):
            driver = ITEKeyboardDriver(reconnect_cooldown=0.0, auto_connect=True, min_write_interval=0.0)
            # Bypass cooldown check for deterministic retry test
            driver._reconnect_cooldown = 0.0
            driver._last_connect_attempt = 0.0
            self.assertTrue(driver.is_connected)

            ok = driver.send_frame(((255, 0, 0),) * 4, brightness_level=4, speed=4, auto_reconnect=True)
            self.assertFalse(ok)
            self.assertFalse(driver.is_connected)
            self.assertIsNotNone(driver.last_error)
            self.assertIn("negative length", driver.last_error.lower())
            self.assertTrue(all(d.closed for d in created))

    def test_fast_d3_wake_retry_recovers_single_post_idle_failure(self) -> None:
        fake_infos = [
            {
                "vendor_id": VENDOR_ID,
                "product_id": 0xC993,
                "usage_page": TARGET_USAGE_PAGE,
                "usage": TARGET_USAGE,
                "product_string": "ITE Device(8295)",
                "path": b"\\\\?\\hid#fake",
            }
        ]
        # First write fails once (simulating USB D3 Selective Suspend wake), second succeeds
        dev = _FakeHIDDevice([-1, REPORT_LENGTH])
        with patch.object(hid_driver.hid, "enumerate", return_value=fake_infos), patch.object(
            hid_driver.hid, "device", return_value=dev
        ):
            driver = ITEKeyboardDriver(reconnect_cooldown=0.5, auto_connect=True, min_write_interval=0.0)
            ok = driver.send_frame(((0, 200, 255),) * 4, brightness_level=4, speed=4)
            self.assertTrue(ok)
            self.assertTrue(driver.is_connected)
            self.assertIsNone(driver.last_error)
            self.assertFalse(dev.closed)
            self.assertEqual(len(dev.sent_packets), 2)

    def test_enumerate_exception_surfaces_real_error(self) -> None:
        with patch.object(hid_driver.hid, "enumerate", side_effect=OSError("USB bus busy")):
            driver = ITEKeyboardDriver(auto_connect=False)
            ok = driver.connect(force=True)
            self.assertFalse(ok)
            self.assertFalse(driver.is_connected)
            self.assertIn("USB bus busy", driver.last_error or "")


if __name__ == "__main__":
    unittest.main()
