from __future__ import annotations

import socket
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

from core import paths
from core.single_instance import SingleInstanceGuard, parse_ipc_command
from ui.widgets import LiveStatusIndicator


def _find_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


class TestIPCAndPackaging(unittest.TestCase):
    def test_single_instance_ipc_delivers_show_and_stops_cleanly(self) -> None:
        port = _find_free_port()
        shown = threading.Event()
        mutex_name = f"Local\\LOQ_RGB_Test_Mutex_{port}"

        primary = SingleInstanceGuard(
            on_show_requested=shown.set,
            mutex_name=mutex_name,
            port=port,
        )
        secondary = SingleInstanceGuard(mutex_name=mutex_name, port=port)

        self.assertTrue(primary.acquire())
        try:
            self.assertFalse(secondary.acquire())
            self.assertTrue(shown.wait(timeout=2.0))
        finally:
            primary.release()
            secondary.release()

        self.assertIsNone(primary._thread)

    def test_single_instance_ipc_routes_cli_commands_and_rejects_invalid(self) -> None:
        self.assertEqual(parse_ipc_command("toggle"), ("TOGGLE", ""))
        self.assertEqual(parse_ipc_command("profile:profile_2"), ("PROFILE", "profile_2"))
        self.assertEqual(parse_ipc_command("mode:breathing_glow"), ("MODE", "breathing_glow"))
        self.assertIsNone(parse_ipc_command("DROP TABLE"))
        self.assertIsNone(parse_ipc_command("MODE:"))

        port = _find_free_port()
        received: list[str] = []
        done = threading.Event()
        mutex_name = f"Local\\LOQ_RGB_Test_CLI_Mutex_{port}"

        def on_cmd(cmd: str) -> None:
            received.append(cmd)
            if len(received) >= 3:
                done.set()

        primary = SingleInstanceGuard(
            on_command_requested=on_cmd,
            mutex_name=mutex_name,
            port=port,
        )
        self.assertTrue(primary.acquire())
        try:
            client = SingleInstanceGuard(mutex_name=mutex_name, port=port)
            self.assertTrue(client.send_command("OFF"))
            self.assertTrue(client.send_command("PROFILE:profile_3"))
            self.assertTrue(client.send_command("MODE:campfire"))
            self.assertFalse(client.send_command("UNKNOWN_CMD"))
            self.assertTrue(done.wait(timeout=2.0))
            self.assertEqual(received, ["OFF", "PROFILE:profile_3", "MODE:campfire"])
        finally:
            primary.release()

    def test_resource_paths_dev_and_frozen_meipass(self) -> None:
        # Dev mode resolves real repository assets
        icon = paths.get_resource_path("assets", "app_icon.ico")
        fonts = paths.get_resource_path("assets", "fonts")
        self.assertTrue(icon.is_file())
        self.assertTrue(fonts.is_dir())
        self.assertTrue(any(fonts.glob("*.ttf")))

        # Frozen PyInstaller --onefile / --onedir 6+ simulation via sys._MEIPASS
        with tempfile.TemporaryDirectory() as fake_meipass:
            asset_dir = Path(fake_meipass) / "assets" / "fonts"
            asset_dir.mkdir(parents=True)
            font_file = asset_dir / "Montserrat-Regular.ttf"
            font_file.write_bytes(b"fake-ttf")

            with patch.object(sys, "frozen", True, create=True), patch.object(
                sys, "_MEIPASS", fake_meipass, create=True
            ):
                resolved = paths.get_resource_path("assets", "fonts", "Montserrat-Regular.ttf")
                self.assertEqual(resolved.resolve(), font_file.resolve())

    def test_status_indicator_short_device_text_does_not_hardcode_8295(self) -> None:
        self.assertEqual(
            LiveStatusIndicator._short_device_text("ITE Device(8295) (VID:0x048D PID:0xC993)"),
            "ITE 8295",
        )
        self.assertEqual(
            LiveStatusIndicator._short_device_text("ITE Device(8910) (VID:0x048D PID:0xC995)"),
            "ITE 8910",
        )
        self.assertEqual(
            LiveStatusIndicator._short_device_text("ITE RGB Controller (VID:0x048D PID:0xC995)"),
            "ITE 0xC995",
        )


if __name__ == "__main__":
    unittest.main()
