"""Unit tests for v2.0.0 multi-device drivers (LampArray 24-Zone, DriverManager, 24-zone engine)."""

from __future__ import annotations

import time
import unittest
from unittest.mock import patch

from core.drivers import (
    DYNAMIC_LIGHTING_HINT,
    DriverManager,
    ITE4ZoneDriver,
    LAMP_ARRAY_USAGE,
    LAMP_ARRAY_USAGE_PAGE,
    LAMP_ARRAY_ZONE_COUNT,
    LampArray24ZoneDriver,
)
from core.drivers.lamparray_24zone import (
    LAMP_ARRAY_PACKET_SIZE,
    REPORT_ID_CONTROL,
    REPORT_ID_MULTI_UPDATE,
    REPORT_ID_RANGE_UPDATE,
)
from core.engine import RGBEngine, frames_exceed_threshold
from core.hid_driver import TARGET_USAGE, TARGET_USAGE_PAGE, VENDOR_ID, DeviceInfo, RGB
from modes.base import BaseMode, RenderContext


class _FakeHidDevice:
    def __init__(
        self,
        fail_open_paths: set[bytes] | None = None,
        fail_feature_report: bool = False,
    ) -> None:
        self.fail_open_paths = fail_open_paths or set()
        self.fail_feature_report = fail_feature_report
        self.opened_path: bytes | None = None
        self.reports: list[bytes] = []
        self.closed = False

    def open_path(self, path: bytes) -> None:
        if path in self.fail_open_paths:
            raise OSError("Access denied (held by Windows Dynamic Lighting)")
        self.opened_path = path

    def send_feature_report(self, data: bytes) -> int:
        if self.fail_feature_report:
            return -1
        self.reports.append(bytes(data))
        return len(data)

    def close(self) -> None:
        self.closed = True


class _Mock24ZoneDriver:
    def __init__(self) -> None:
        self.zone_count = 24
        self.driver_name = "Mock 24-Zone"
        self.is_connected = True
        self.device_info = DeviceInfo(VENDOR_ID, 0xC693, "LOQ 24-Zone Mock", b"mock://24")
        self.last_error = None
        self.frames: list[tuple[RGB, ...]] = []
        self.turned_off = 0

    def set_min_write_interval(self, seconds: float) -> None:
        del seconds

    def connect(self, force: bool = False) -> bool:
        del force
        return True

    def disconnect(self) -> None:
        pass

    def force_reconnect(self) -> bool:
        return True

    def send_frame(self, zones, brightness_level=4, speed=4, auto_reconnect=True, force=False) -> bool:
        del brightness_level, speed, auto_reconnect, force
        self.frames.append(tuple(zones))
        return True

    def turn_off(self, auto_reconnect: bool = True) -> bool:
        del auto_reconnect
        self.turned_off += 1
        return True

    def close(self) -> None:
        pass


class _Gradient24Mode(BaseMode):
    mode_id = "test_grad_24"
    name = "Test Gradient 24"
    description = "Returns 24 distinct RGB values."
    is_animated = False

    def render(self, ctx: RenderContext):
        del ctx
        return tuple((i * 10, 255 - i * 10, (i * 5) % 256) for i in range(24))


class LampArrayProtocolTests(unittest.TestCase):
    def test_control_and_range_report_layout(self) -> None:
        ctrl = LampArray24ZoneDriver.build_control_report(autonomous=False)
        self.assertEqual(ctrl, bytes((REPORT_ID_CONTROL, 0x00)))

        pkt = LampArray24ZoneDriver.build_range_report(0, 23, (200, 100, 50), brightness_level=2)
        self.assertEqual(len(pkt), LAMP_ARRAY_PACKET_SIZE)
        self.assertEqual(pkt[0], REPORT_ID_RANGE_UPDATE)
        self.assertEqual(pkt[1], 0x01)
        self.assertEqual(pkt[2:6], bytes((0, 0, 23, 0)))
        self.assertEqual(pkt[6:10], bytes((100, 50, 25, 0x01)))
        self.assertEqual(pkt[10:], bytes(LAMP_ARRAY_PACKET_SIZE - 10))

    def test_solid_frame_uses_single_range_report(self) -> None:
        solid = ((10, 20, 30),) * LAMP_ARRAY_ZONE_COUNT
        packets = LampArray24ZoneDriver.build_frame_packets(solid, brightness_level=4)
        self.assertEqual(len(packets), 1)
        self.assertEqual(packets[0][0], REPORT_ID_RANGE_UPDATE)

    def test_multi_update_splits_24_zones_into_3_packets_with_commit_on_last(self) -> None:
        zones = tuple((i * 10, i * 5, 255 - i * 10) for i in range(LAMP_ARRAY_ZONE_COUNT))
        packets = LampArray24ZoneDriver.build_frame_packets(zones, brightness_level=4)
        self.assertEqual(len(packets), 3)

        for idx, pkt in enumerate(packets):
            self.assertEqual(len(pkt), LAMP_ARRAY_PACKET_SIZE)
            self.assertEqual(pkt[0], REPORT_ID_MULTI_UPDATE)
            self.assertEqual(pkt[1], 0x08)
            self.assertEqual(pkt[2], 0x01 if idx == 2 else 0x00)
            for j in range(8):
                expected_zone = idx * 8 + j
                self.assertEqual(pkt[3 + j * 2], expected_zone)
                self.assertEqual(pkt[4 + j * 2], 0x00)
                off = 19 + j * 4
                r, g, b = zones[expected_zone]
                self.assertEqual(pkt[off : off + 4], bytes((r, g, b, 0x01)))


class DriverManagerPriorityTests(unittest.TestCase):
    def test_loq_15irx10_with_both_interfaces_prefers_24_zone_lamparray(self) -> None:
        fake_devs = [
            {
                "vendor_id": VENDOR_ID,
                "product_id": 0xC693,
                "usage_page": TARGET_USAGE_PAGE,
                "usage": TARGET_USAGE,
                "product_string": "ITE Device(8295)",
                "path": b"hid://if0_4zone",
            },
            {
                "vendor_id": VENDOR_ID,
                "product_id": 0xC693,
                "usage_page": LAMP_ARRAY_USAGE_PAGE,
                "usage": LAMP_ARRAY_USAGE,
                "product_string": "ITE Device(8295) LampArray",
                "path": b"hid://if1_24zone",
            },
        ]
        created: list[_FakeHidDevice] = []

        def make_dev() -> _FakeHidDevice:
            d = _FakeHidDevice()
            created.append(d)
            return d

        with patch("hid.enumerate", return_value=fake_devs), patch("hid.device", side_effect=make_dev):
            mgr = DriverManager(auto_connect=True, min_write_interval=0.0)
            self.assertTrue(mgr.is_connected)
            self.assertEqual(mgr.zone_count, 24)
            self.assertIsInstance(mgr.active_driver, LampArray24ZoneDriver)
            self.assertEqual(created[0].opened_path, b"hid://if1_24zone")
            self.assertEqual(created[0].reports[0], bytes((REPORT_ID_CONTROL, 0x00)))
            mgr.close()

    def test_24_zone_blocked_by_dynamic_lighting_does_not_misroute_to_4_zone(self) -> None:
        fake_devs = [
            {
                "vendor_id": VENDOR_ID,
                "product_id": 0xC693,
                "usage_page": TARGET_USAGE_PAGE,
                "usage": TARGET_USAGE,
                "product_string": "ITE Device(8295)",
                "path": b"hid://if0_4zone",
            },
            {
                "vendor_id": VENDOR_ID,
                "product_id": 0xC693,
                "usage_page": LAMP_ARRAY_USAGE_PAGE,
                "usage": LAMP_ARRAY_USAGE,
                "product_string": "ITE Device(8295) LampArray",
                "path": b"hid://if1_24zone",
            },
        ]

        with (
            patch("hid.enumerate", return_value=fake_devs),
            patch("hid.device", side_effect=lambda: _FakeHidDevice(fail_open_paths={b"hid://if1_24zone"})),
            patch("core.drivers.lamparray_24zone.promote_windows_lighting", return_value=False),
        ):
            mgr = DriverManager(auto_connect=True, min_write_interval=0.0)
            self.assertFalse(mgr.is_connected)
            self.assertEqual(mgr.zone_count, 24)
            self.assertEqual(mgr.last_error, DYNAMIC_LIGHTING_HINT)
            mgr.close()

    def test_loq_15irx9_with_only_4_zone_interface_selects_ite_4_zone(self) -> None:
        fake_devs = [
            {
                "vendor_id": VENDOR_ID,
                "product_id": 0xC993,
                "usage_page": TARGET_USAGE_PAGE,
                "usage": TARGET_USAGE,
                "product_string": "ITE Device(8295)",
                "path": b"hid://irx9_4zone",
            }
        ]
        created: list[_FakeHidDevice] = []

        def make_dev() -> _FakeHidDevice:
            d = _FakeHidDevice()
            created.append(d)
            return d

        with patch("hid.enumerate", return_value=fake_devs), patch("hid.device", side_effect=make_dev):
            mgr = DriverManager(auto_connect=True, min_write_interval=0.0)
            self.assertTrue(mgr.is_connected)
            self.assertEqual(mgr.zone_count, 4)
            self.assertIsInstance(mgr.active_driver, ITE4ZoneDriver)
            ok = mgr.send_frame(((255, 0, 0), (0, 255, 0), (0, 0, 255), (255, 255, 255)), force=True)
            self.assertTrue(ok)
            self.assertEqual(len(created[0].reports[-1]), 33)
            self.assertEqual(created[0].reports[-1][0:2], bytes((0xCC, 0x16)))
            mgr.close()

    def test_ite_4zone_ignores_non_c9xx_pid_like_loq_15irx10(self) -> None:
        fake_devs = [
            {
                "vendor_id": VENDOR_ID,
                "product_id": 0xC693,
                "usage_page": TARGET_USAGE_PAGE,
                "usage": TARGET_USAGE,
                "product_string": "ITE Device(8295)",
                "path": b"hid://if0_c693",
            }
        ]
        with patch("hid.enumerate", return_value=fake_devs), patch("hid.device", side_effect=_FakeHidDevice):
            mgr = DriverManager(auto_connect=True, min_write_interval=0.0)
            self.assertFalse(mgr.is_connected)
            self.assertEqual(ITE4ZoneDriver.discover_devices(), [])
            mgr.close()

    def test_lamparray_active_probe_rejects_unresponsive_handle(self) -> None:
        fake_devs = [
            {
                "vendor_id": VENDOR_ID,
                "product_id": 0xC693,
                "usage_page": LAMP_ARRAY_USAGE_PAGE,
                "usage": LAMP_ARRAY_USAGE,
                "product_string": "ITE LampArray",
                "path": b"hid://if1_24zone",
            }
        ]
        created: list[_FakeHidDevice] = []

        def make_locked() -> _FakeHidDevice:
            d = _FakeHidDevice(fail_feature_report=True)
            created.append(d)
            return d

        with (
            patch("hid.enumerate", return_value=fake_devs),
            patch("hid.device", side_effect=make_locked),
            patch("core.drivers.lamparray_24zone.promote_windows_lighting", return_value=False),
        ):
            drv = LampArray24ZoneDriver(auto_connect=True, min_write_interval=0.0)
            self.assertFalse(drv.is_connected)
            self.assertEqual(drv.last_error, DYNAMIC_LIGHTING_HINT)
            self.assertTrue(created[0].closed)
            drv.close()

    def test_promote_windows_lighting_swaps_root_and_device_providers(self) -> None:
        from core.drivers.lamparray_24zone import (
            LIGHTING_DEVICES_PATH,
            LIGHTING_PROVIDERS_PATH,
            WINDOWS_LIGHTING_PROVIDER,
            promote_windows_lighting,
        )

        store: dict[str, dict[str, tuple[str, int]]] = {
            LIGHTING_PROVIDERS_PATH: {"1": ("LegionLighting", 1), "2": (WINDOWS_LIGHTING_PROVIDER, 1)},
            f"{LIGHTING_DEVICES_PATH}\\devA\\Providers": {
                "1": ("LegionLighting", 1),
                "2": ("OtherApp", 1),
                "3": (WINDOWS_LIGHTING_PROVIDER, 1),
            },
        }
        tree: dict[str, list[str]] = {
            LIGHTING_DEVICES_PATH: ["devA"],
            f"{LIGHTING_DEVICES_PATH}\\devA": ["Providers"],
        }

        class _FakeKey:
            def __init__(self, path: str) -> None:
                self.path = path

            def __enter__(self) -> _FakeKey:
                return self

            def __exit__(self, *args) -> None:
                pass

        class _FakeWinreg:
            HKEY_CURRENT_USER = 1
            KEY_READ = 2
            KEY_SET_VALUE = 4

            @staticmethod
            def OpenKey(root, path, reserved, access):
                del root, reserved, access
                if path not in store and path not in tree:
                    raise OSError("missing key")
                return _FakeKey(path)

            @staticmethod
            def EnumValue(key: _FakeKey, idx: int):
                items = list(store[key.path].items())
                if idx >= len(items):
                    raise OSError("end")
                name, (val, rtype) = items[idx]
                return name, val, rtype

            @staticmethod
            def EnumKey(key: _FakeKey, idx: int) -> str:
                children = tree.get(key.path, [])
                if idx >= len(children):
                    raise OSError("end")
                return children[idx]

            @staticmethod
            def SetValueEx(key: _FakeKey, name: str, reserved: int, rtype: int, val: str) -> None:
                del reserved
                store[key.path][name] = (val, rtype)

        with patch.dict("sys.modules", {"winreg": _FakeWinreg()}):
            self.assertTrue(promote_windows_lighting())
            self.assertEqual(store[LIGHTING_PROVIDERS_PATH]["1"][0], WINDOWS_LIGHTING_PROVIDER)
            self.assertEqual(store[LIGHTING_PROVIDERS_PATH]["2"][0], "LegionLighting")
            dev_p = store[f"{LIGHTING_DEVICES_PATH}\\devA\\Providers"]
            self.assertEqual(dev_p["1"][0], WINDOWS_LIGHTING_PROVIDER)
            self.assertEqual(dev_p["3"][0], "LegionLighting")
            # Already #1 -> idempotent False
            self.assertFalse(promote_windows_lighting())

    def test_lamparray_force_connect_promotes_and_retries_once(self) -> None:
        fake_devs = [
            {
                "vendor_id": VENDOR_ID,
                "product_id": 0xC693,
                "usage_page": LAMP_ARRAY_USAGE_PAGE,
                "usage": LAMP_ARRAY_USAGE,
                "product_string": "ITE LampArray",
                "path": b"hid://if1_24zone",
            }
        ]
        attempts = {"count": 0}

        def make_dev() -> _FakeHidDevice:
            attempts["count"] += 1
            return _FakeHidDevice(fail_feature_report=(attempts["count"] == 1))

        with (
            patch("hid.enumerate", return_value=fake_devs),
            patch("hid.device", side_effect=make_dev),
            patch("core.drivers.lamparray_24zone.promote_windows_lighting", return_value=True) as mock_promote,
            patch("core.drivers.lamparray_24zone.time.sleep"),
        ):
            drv = LampArray24ZoneDriver(auto_connect=False, min_write_interval=0.0)
            self.assertFalse(drv.connect(force=False))
            mock_promote.assert_not_called()

            attempts["count"] = 0
            drv._last_connect_attempt = 0.0
            self.assertTrue(drv.connect(force=True))
            mock_promote.assert_called_once()
            self.assertEqual(attempts["count"], 2)
            drv.close()


class Engine24ZoneTests(unittest.TestCase):
    def test_frames_exceed_threshold_handles_24_zones_and_length_changes(self) -> None:
        base = ((10, 10, 10),) * 24
        same = ((11, 10, 10),) * 24
        changed = list(base)
        changed[23] = (15, 10, 10)
        self.assertFalse(frames_exceed_threshold(same, base, threshold=2))
        self.assertTrue(frames_exceed_threshold(tuple(changed), base, threshold=2))
        self.assertTrue(frames_exceed_threshold(((10, 10, 10),) * 4, base, threshold=2))

    def test_engine_sends_native_24_zones_to_24_zone_driver(self) -> None:
        driver = _Mock24ZoneDriver()
        engine = RGBEngine(driver, target_fps=60.0)
        mode = _Gradient24Mode()
        engine.register_modes([mode])
        engine.set_mode(mode.mode_id)
        engine.start()
        try:
            deadline = time.monotonic() + 1.5
            while not driver.frames and time.monotonic() < deadline:
                time.sleep(0.01)
            self.assertGreaterEqual(len(driver.frames), 1)
            sent = driver.frames[-1]
            self.assertEqual(len(sent), 24)
            self.assertEqual(sent[0], (0, 255, 0))
            self.assertEqual(sent[23], (230, 25, 115))
        finally:
            engine.stop(turn_off=False)

    def test_prerelease_upgrades_to_same_stable_version(self) -> None:
        from core.updater import is_newer_version

        self.assertTrue(is_newer_version("v2.0.0-beta.1", "v2.0.0"))
        self.assertFalse(is_newer_version("v2.0.0", "v2.0.0-beta.1"))
        self.assertFalse(is_newer_version("v2.0.0", "v2.0.0"))
        self.assertTrue(is_newer_version("v1.5.0", "v2.0.0"))


if __name__ == "__main__":
    unittest.main()
