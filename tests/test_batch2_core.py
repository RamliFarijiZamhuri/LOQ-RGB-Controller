from __future__ import annotations

import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from core import autostart
from core.config import ConfigManager
from core.internal_keyboard import InternalKeyboardMonitor
from modes.base import RenderContext
from modes.system_monitor import SystemMonitorMode


class TestBatch2CoreHardening(unittest.TestCase):
    def test_autostart_xml_separates_command_and_arguments_with_spaces(self) -> None:
        xml_text = autostart._build_task_xml(
            r"C:\Users\Test User\AppData\Local\Programs\LOQ-RGB-Controller\LOQ-RGB-Controller.exe",
            "--minimized",
        )
        self.assertIn("<Command>C:\\Users\\Test User\\AppData\\Local\\Programs\\LOQ-RGB-Controller\\LOQ-RGB-Controller.exe</Command>", xml_text)
        self.assertIn("<Arguments>--minimized</Arguments>", xml_text)
        self.assertIn("<LogonTrigger>", xml_text)
        self.assertIn("<RunLevel>LeastPrivilege</RunLevel>", xml_text)

    def test_autostart_disable_does_not_mask_task_delete_failure(self) -> None:
        with (
            patch("core.autostart.sys.platform", "win32"),
            patch("core.autostart._is_task_enabled", return_value=True),
            patch("core.autostart._set_task", return_value=(False, "Access denied")),
            patch("core.autostart._set_registry", return_value=(True, "Disabled")),
        ):
            ok, msg = autostart.set_autostart(False)

        self.assertFalse(ok)
        self.assertIn("Access denied", msg)

    def test_internal_keyboard_transient_lookup_failure_is_not_permanently_cached(self) -> None:
        mon = InternalKeyboardMonitor()
        fake_user32 = MagicMock()
        # First call: GetRawInputDeviceInfoW returns (UINT)-1 (0xFFFFFFFF)
        fake_user32.GetRawInputDeviceInfoW.return_value = 0xFFFFFFFF

        is_int, path = mon._classify_device(fake_user32, 12345)
        self.assertFalse(is_int)
        self.assertEqual(path, "")
        # Must NOT permanently blacklist h_device=12345 on transient failure
        self.assertNotIn(12345, mon._device_cache)

    def test_config_save_is_thread_safe_and_leaves_no_tmp_files(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            cfg_path = Path(tmpdir) / "config.json"
            mgr = ConfigManager(cfg_path)
            errors: list[Exception] = []

            def _worker(idx: int) -> None:
                try:
                    for j in range(15):
                        mgr.set("brightness", (idx + j) % 4 + 1, autosave=True)
                except Exception as exc:
                    errors.append(exc)

            threads = [threading.Thread(target=_worker, args=(i,)) for i in range(4)]
            for t in threads:
                t.start()
            for t in threads:
                t.join()

            self.assertEqual(errors, [])
            self.assertTrue(cfg_path.is_file())
            leftover_tmps = list(Path(tmpdir).glob("*.tmp"))
            self.assertEqual(leftover_tmps, [])

    def test_system_monitor_does_not_immediately_double_poll_cpu_on_activate(self) -> None:
        mode = SystemMonitorMode(poll_interval=0.6)
        ctx = RenderContext(elapsed=0.0, dt=0.016, speed=2, speed_percent=50, brightness_scale=1.0)
        with patch("modes.system_monitor.psutil.cpu_percent", return_value=25.0) as mock_cpu:
            mode.on_activate()
            # Immediate first render (~0ms after on_activate) must NOT re-poll cpu_percent
            mode.render(ctx)
            self.assertEqual(mock_cpu.call_count, 1)


if __name__ == "__main__":
    unittest.main()
