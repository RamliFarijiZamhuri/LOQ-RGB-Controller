from __future__ import annotations

import tempfile
import threading
import time
import unittest
from pathlib import Path
from typing import Sequence
from urllib.error import URLError

from core.engine import RGBEngine
from core.hid_driver import DeviceInfo, RGB
from core.updater import check_latest_release_with_status
from modes.base import BaseMode, RenderContext
from modes.loader import discover_modes
from modes.ripple_type import RippleTypeMode


class _StubDriver:
    def __init__(self) -> None:
        self.is_connected = True
        self.device_info = DeviceInfo(0x048D, 0xC993, "ITE Device(8295)", b"fake")
        self.last_error = None
        self.min_write_interval = 0.014

    def set_min_write_interval(self, seconds: float) -> None:
        self.min_write_interval = seconds

    def connect(self, force: bool = False) -> bool:
        return True

    def send_frame(self, zones: Sequence[RGB], brightness_level: int = 4, speed: int = 4, auto_reconnect: bool = True, force: bool = False) -> bool:
        return True

    def turn_off(self, auto_reconnect: bool = True) -> bool:
        return True

    def close(self) -> None:
        return None


class _AlwaysBrokenMode(BaseMode):
    mode_id = "always_broken"
    name = "Always Broken"

    def render(self, ctx: RenderContext) -> list[RGB]:
        raise RuntimeError("fatal plugin crash")


class _StubStaticMode(BaseMode):
    mode_id = "static"
    name = "Static"
    is_animated = False

    def render(self, ctx: RenderContext) -> list[RGB]:
        return [(0, 120, 255)] * 4


class TestV150Hardening(unittest.TestCase):
    def test_ast_guard_blocks_dangerous_imports_and_exec_in_external_plugins(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            p_sub = Path(tmpdir) / "bad_subproc.py"
            p_sub.write_text(
                "import subprocess\n"
                "from modes.base import BaseMode\n"
                "class BadSub(BaseMode):\n"
                "    mode_id = 'bad_sub'\n"
                "    def render(self, ctx): return [(0,0,0)]*4\n",
                encoding="utf-8",
            )
            p_eval = Path(tmpdir) / "bad_eval.py"
            p_eval.write_text(
                "from modes.base import BaseMode\n"
                "class BadEval(BaseMode):\n"
                "    mode_id = 'bad_eval'\n"
                "    def render(self, ctx):\n"
                "        eval('1+1')\n"
                "        return [(0,0,0)]*4\n",
                encoding="utf-8",
            )
            errors: list[str] = []
            modes = discover_modes(search_dirs=[Path(tmpdir)], errors=errors)
            ids = {m.mode_id for m in modes}

            self.assertNotIn("bad_sub", ids)
            self.assertNotIn("bad_eval", ids)
            self.assertTrue(any("Blocked import 'subprocess'" in e for e in errors))
            self.assertTrue(any("Blocked call 'eval()'" in e for e in errors))

    def test_engine_falls_back_to_static_after_5_consecutive_render_errors(self) -> None:
        drv = _StubDriver()
        engine = RGBEngine(drv, target_fps=60.0)
        engine.register_modes([_StubStaticMode(), _AlwaysBrokenMode()])
        engine.start()
        try:
            engine.set_mode("always_broken")
            deadline = time.monotonic() + 2.0
            while time.monotonic() < deadline:
                if engine.active_mode is not None and engine.active_mode.mode_id == "static":
                    break
                time.sleep(0.02)
            self.assertIsNotNone(engine.active_mode)
            self.assertEqual(engine.active_mode.mode_id, "static")
        finally:
            engine.stop()

    def test_ripple_type_reports_idle_and_wakes_callback_on_keypress(self) -> None:
        from core.internal_keyboard import InternalKeyEvent

        class _DummyMonitor:
            def subscribe(self, cb): pass
            def unsubscribe(self, cb): pass

        mode = RippleTypeMode(monitor=_DummyMonitor())
        woke = threading.Event()
        mode.set_wake_callback(woke.set)

        self.assertTrue(mode.is_idle())
        mode._on_internal_key(InternalKeyEvent(vk=0x41, make_code=0x1E, is_down=True, is_e0=False, device_path="VID_048D"))
        self.assertTrue(woke.is_set())
        self.assertFalse(mode.is_idle())

    def test_check_latest_release_with_status_distinguishes_offline_from_up_to_date(self) -> None:
        def _offline(req, timeout=4.0):
            raise URLError("no wifi")

        info, ok = check_latest_release_with_status("v1.5.0", opener=_offline)
        self.assertIsNone(info)
        self.assertFalse(ok)


if __name__ == "__main__":
    unittest.main()
