from __future__ import annotations

import unittest

from core.internal_keyboard import InternalKeyEvent
from modes.base import RenderContext
from modes.ripple_type import RippleTypeMode


class _FakeKeyboardMonitor:
    def __init__(self) -> None:
        self.callbacks = []

    def subscribe(self, cb) -> None:
        self.callbacks.append(cb)

    def unsubscribe(self, cb) -> None:
        if cb in self.callbacks:
            self.callbacks.remove(cb)

    def emit(self, event: InternalKeyEvent) -> None:
        for cb in list(self.callbacks):
            cb(event)


def _any_lit(frame) -> bool:
    return any((r > 0 or g > 0 or b > 0) for r, g, b in frame)


class TestRippleModifierKeys(unittest.TestCase):
    def setUp(self) -> None:
        self.monitor = _FakeKeyboardMonitor()
        self.mode = RippleTypeMode(monitor=self.monitor)  # type: ignore[arg-type]
        self.mode.configure({"reactive_base_glow": False})
        self.mode.on_activate()
        self.ctx = RenderContext(
            dt=1.0 / 60.0,
            elapsed=0.1,
            speed=1.0,
            speed_percent=50,
            brightness_scale=1.0,
        )

    def tearDown(self) -> None:
        self.mode.on_deactivate()

    def test_solo_ctrl_and_alt_ignite_ripples_in_expected_zones(self) -> None:
        # Pitch-black when idle
        self.assertFalse(_any_lit(self.mode.render(self.ctx)))

        # Left Ctrl (VK 0x11, is_e0=False) -> Z1 Left (virtual indices 0..5)
        self.monitor.emit(InternalKeyEvent(vk=0x11, make_code=0x1D, is_down=True, is_e0=False, device_path="HID\\VID_048D"))
        frame_ctrl = self.mode.render(self.ctx)
        self.assertTrue(_any_lit(frame_ctrl[:6]))
        self.monitor.emit(InternalKeyEvent(vk=0x11, make_code=0x1D, is_down=False, is_e0=False, device_path="HID\\VID_048D"))

        # Fresh mode for Right Alt (VK 0x12, is_e0=True) -> Z3 Mid-R (virtual indices 12..17)
        self.mode.on_activate()
        self.monitor.emit(InternalKeyEvent(vk=0x12, make_code=0x38, is_down=True, is_e0=True, device_path="HID\\VID_048D"))
        frame_alt = self.mode.render(self.ctx)
        self.assertTrue(_any_lit(frame_alt[12:18]))

    def test_ctrl_alt_space_global_shortcut_is_ignored(self) -> None:
        # Hold Ctrl then hold Alt, then press Space: Space must NOT ignite a ripple
        self.monitor.emit(InternalKeyEvent(vk=0x11, make_code=0x1D, is_down=True, is_e0=False, device_path="HID\\VID_048D"))
        # Clear the initial solo Ctrl ripple so we strictly observe Alt & Space suppression
        self.mode._ripples.clear()
        self.monitor.emit(InternalKeyEvent(vk=0x12, make_code=0x38, is_down=True, is_e0=False, device_path="HID\\VID_048D"))
        self.monitor.emit(InternalKeyEvent(vk=0x20, make_code=0x39, is_down=True, is_e0=False, device_path="HID\\VID_048D"))

        self.assertFalse(_any_lit(self.mode.render(self.ctx)))


if __name__ == "__main__":
    unittest.main()
