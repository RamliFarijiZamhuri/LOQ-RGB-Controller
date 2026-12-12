"""
Ripple Type plugin — Virtual 24-Zone Canvas reactive ripples triggered STRICTLY
by the laptop's INTERNAL Lenovo LOQ 15IRX9 keyboard (external USB/Bluetooth keyboards
are completely ignored via Win32 Raw Input).
"""

from __future__ import annotations

import logging
import math
import threading
import time
from dataclasses import dataclass
from typing import Any

from core.internal_keyboard import (
    InternalKeyEvent,
    InternalKeyboardMonitor,
    get_internal_keyboard_monitor,
)
from core.palettes import get_palette, sample_palette
from modes.base import VIRTUAL_ZONE_COUNT, BaseMode, RGB, RenderContext, clamp_rgb

logger = logging.getLogger(__name__)

# Virtual 24-zone centers for each physical LOQ 15IRX9 keyboard zone (0..3)
ZONE_VIRTUAL_CENTERS: tuple[float, ...] = (2.5, 8.5, 14.5, 20.5)

# Win32 Virtual-Key sets mapped left-to-right for Lenovo LOQ 15IRX9 (full-size + Numpad)
ZONE_0_VKS = {
    0x1B,  # Esc
    0x09,  # Tab
    0x14,  # Caps Lock
    0x5B,  # LWin
    0x70, 0x71, 0x72, 0x73,  # F1..F4
    0xC0,  # ` ~
    0x31, 0x32, 0x33, 0x34,  # 1..4
    0x51, 0x57, 0x45, 0x52,  # Q W E R
    0x41, 0x53, 0x44, 0x46,  # A S D F
    0x5A, 0x58, 0x43, 0x56,  # Z X C V
}

ZONE_1_VKS = {
    0x20,  # Space
    0x74, 0x75, 0x76, 0x77,  # F5..F8
    0x35, 0x36, 0x37, 0x38,  # 5..8
    0x54, 0x59, 0x55, 0x49,  # T Y U I
    0x47, 0x48, 0x4A, 0x4B,  # G H J K
    0x42, 0x4E, 0x4D,        # B N M
}

ZONE_2_VKS = {
    0x08,  # Backspace
    0x5C,  # RWin
    0x5D,  # Menu / Apps
    0x78, 0x79, 0x7A, 0x7B,  # F9..F12
    0x39, 0x30, 0xBD, 0xBB,  # 9 0 - =
    0x4F, 0x50, 0xDB, 0xDD, 0xDC,  # O P [ ] \
    0x4C, 0xBA, 0xDE,        # L ; '
    0xBC, 0xBE, 0xBF,        # , . /
}

ZONE_3_VKS = {
    # Arrow keys & navigation cluster
    0x25, 0x26, 0x27, 0x28,  # Left Up Right Down
    0x21, 0x22, 0x23, 0x24,  # PgUp PgDn End Home
    0x2D, 0x2E,              # Ins Del
    0x2C, 0x91, 0x13,        # PrtSc ScrollLock Pause
    # Numpad cluster
    0x90,                    # NumLock
    0x60, 0x61, 0x62, 0x63, 0x64, 0x65, 0x66, 0x67, 0x68, 0x69,  # Numpad 0..9
    0x6A, 0x6B, 0x6C, 0x6D, 0x6E, 0x6F,                          # * + Sep - . /
}

CTRL_VKS = {0x11, 0xA2, 0xA3}
ALT_VKS = {0x12, 0xA4, 0xA5}


def map_raw_key_to_loq_zone(vk: int, make_code: int = 0, is_e0: bool = False) -> int:
    """
    Map a Windows Raw Input (VKey, MakeCode, E0 flag) to Lenovo LOQ 15IRX9 physical zone (0..3):
    - Zone 0 (Z1): Left side (Esc, QWER, ASDF, ZXCV, LShift, LCtrl, LAlt)
    - Zone 1 (Z2): Center-left (5-8, TYUI, GHJK, BNM, Space)
    - Zone 2 (Z3): Center-right (9-0, OP[], L;', Main Enter, Backspace, RShift, RCtrl, RAlt)
    - Zone 3 (Z4): Right side (Arrows, Navigation, Numpad 0-9, Numpad Enter)
    """
    # Disambiguate Left vs Right Shift via hardware scancode (0x2A=LShift, 0x36=RShift)
    if vk == 0x10:
        return 2 if make_code == 0x36 else 0
    if vk == 0xA0:  # VK_LSHIFT
        return 0
    if vk == 0xA1:  # VK_RSHIFT
        return 2

    # Disambiguate Left vs Right Ctrl / Alt via E0 extended flag
    if vk == 0x11:
        return 2 if is_e0 else 0
    if vk == 0xA2:
        return 0
    if vk == 0xA3:
        return 2
    if vk == 0x12:
        return 2 if is_e0 else 0
    if vk == 0xA4:
        return 0
    if vk == 0xA5:
        return 2

    # Disambiguate Main Enter (Zone 2) vs Numpad Enter (Zone 3, E0 set)
    if vk == 0x0D:
        return 3 if is_e0 else 2

    if vk in ZONE_0_VKS:
        return 0
    if vk in ZONE_1_VKS:
        return 1
    if vk in ZONE_2_VKS:
        return 2
    if vk in ZONE_3_VKS:
        return 3
    return 1


@dataclass
class _RippleWave:
    origin: float     # Virtual index (0..23)
    age: float        # Seconds since keypress
    color: RGB


class RippleTypeMode(BaseMode):
    """
    Reactive Typing upgraded to traveling Ripple waves across the 24-zone virtual canvas.
    Reacts ONLY to the laptop's internal built-in keyboard (external keyboards ignored)
    and drops cleanly to true Hardware Off (0, 0, 0) when idle.
    """

    mode_id = "ripple_type"
    name = "Ripple Type"
    description = "Internal keyboard only: keypresses ignite your LOQ zone and ripple smoothly outward."
    sort_order = 30
    supports_speed = True
    supports_palette = True
    is_animated = True
    bypass_smoothing = True

    def __init__(self, monitor: InternalKeyboardMonitor | None = None) -> None:
        self._monitor = monitor or get_internal_keyboard_monitor()
        self._lock = threading.Lock()
        self._subscribed: bool = False
        self._ripples: list[_RippleWave] = []
        self._palette_phase: float = 0.0
        self._palette_name: str = "Cyberpunk"

        self._base_glow: bool = False  # True pitch-black (0, 0, 0) until internal keypress
        self._use_palette: bool = True
        self._accent_color: RGB = (0, 230, 255)
        self._key_count: int = 0
        self._held_ctrl_ts: float = 0.0
        self._held_alt_ts: float = 0.0
        self._status_text: str = "Internal keyboard only — start typing!"

    def configure(self, settings: dict[str, Any]) -> None:
        with self._lock:
            if "reactive_base_glow" in settings:
                self._base_glow = bool(settings["reactive_base_glow"])
            if "reactive_use_palette" in settings:
                self._use_palette = bool(settings["reactive_use_palette"])
            elif "reactive_rainbow" in settings:
                self._use_palette = bool(settings["reactive_rainbow"])
            if "palette" in settings and isinstance(settings["palette"], str):
                self._palette_name = settings["palette"]
            color = settings.get("reactive_color")
            if isinstance(color, (list, tuple)) and len(color) == 3:
                self._accent_color = clamp_rgb(color[0], color[1], color[2])

    def on_activate(self) -> None:
        with self._lock:
            self._ripples.clear()
            self._held_ctrl_ts = 0.0
            self._held_alt_ts = 0.0
            self._status_text = "Internal keyboard only — start typing!"
            already = self._subscribed
            self._subscribed = True

        if not already:
            self._monitor.subscribe(self._on_internal_key)

    def on_deactivate(self) -> None:
        with self._lock:
            was_sub = self._subscribed
            self._subscribed = False
            self._ripples.clear()

        if was_sub:
            self._monitor.unsubscribe(self._on_internal_key)

    def get_status_text(self) -> str:
        with self._lock:
            return self._status_text

    def _on_internal_key(self, event: InternalKeyEvent) -> None:
        now = time.monotonic()
        vk = event.vk

        with self._lock:
            if vk in CTRL_VKS:
                self._held_ctrl_ts = now if event.is_down else 0.0
                if not event.is_down:
                    return
                # Only suppress Ctrl if Alt is also held (global hotkey combo Ctrl+Alt+...)
                alt_held = self._held_alt_ts > 0.0 and (now - self._held_alt_ts) < 2.5
                if alt_held:
                    return
            elif vk in ALT_VKS:
                self._held_alt_ts = now if event.is_down else 0.0
                if not event.is_down:
                    return
                # Only suppress Alt if Ctrl is also held (global hotkey combo Ctrl+Alt+...)
                ctrl_held = self._held_ctrl_ts > 0.0 and (now - self._held_ctrl_ts) < 2.5
                if ctrl_held:
                    return
            else:
                if not event.is_down:
                    return
                # Ignore global hotkey combos (Ctrl+Alt+Space / Ctrl+Alt+Up / Down)
                ctrl_held = self._held_ctrl_ts > 0.0 and (now - self._held_ctrl_ts) < 2.5
                alt_held = self._held_alt_ts > 0.0 and (now - self._held_alt_ts) < 2.5
                if ctrl_held and alt_held:
                    return

        zone = map_raw_key_to_loq_zone(vk, event.make_code, event.is_e0)
        origin = ZONE_VIRTUAL_CENTERS[zone]

        with self._lock:
            self._key_count += 1
            if self._use_palette:
                self._palette_phase = (self._palette_phase + 0.11) % 1.0
                hit_color = sample_palette(get_palette(self._palette_name), self._palette_phase)
            else:
                hit_color = self._accent_color

            if len(self._ripples) >= 14:
                self._ripples.pop(0)
            self._ripples.append(_RippleWave(origin=origin, age=0.0, color=hit_color))

            zone_labels = ("Z1 Left", "Z2 Mid-L", "Z3 Mid-R", "Z4 Numpad/Arrows")
            self._status_text = (
                f"Internal KBD • {zone_labels[zone]}  |  Keystrokes: {self._key_count}"
            )

    def render(self, ctx: RenderContext) -> list[RGB]:
        wave_speed = 11.0 + ctx.speed * 13.0
        max_age = max(0.55, 1.9 / max(0.45, ctx.speed))
        ring_sigma = 3.2

        with self._lock:
            self._palette_name = ctx.palette_name
            base_glow = self._base_glow
            accent = self._accent_color
            use_palette = self._use_palette

            alive: list[_RippleWave] = []
            for rip in self._ripples:
                rip.age += ctx.dt
                if rip.age < max_age:
                    alive.append(rip)
            self._ripples = alive
            active_ripples = list(alive)

        # True pitch-black shortcut when idle and idle glow is disabled
        if not base_glow and not active_ripples:
            return [(0, 0, 0)] * VIRTUAL_ZONE_COUNT

        canvas_f: list[list[float]] = []
        for i in range(VIRTUAL_ZONE_COUNT):
            if base_glow:
                if use_palette:
                    bg = ctx.sample_palette((i / float(VIRTUAL_ZONE_COUNT) + ctx.elapsed * 0.04) % 1.0)
                else:
                    bg = accent
                canvas_f.append([bg[0] * 0.08, bg[1] * 0.08, bg[2] * 0.08])
            else:
                canvas_f.append([0.0, 0.0, 0.0])

        for rip in active_ripples:
            radius = rip.age * wave_speed
            progress = rip.age / max_age
            envelope = (1.0 - progress) ** 1.65
            core_env = math.exp(-rip.age * (3.5 + ctx.speed * 2.5))

            cr, cg, cb = rip.color
            for i in range(VIRTUAL_ZONE_COUNT):
                dist = abs(i - rip.origin)
                ring_dist = dist - radius
                ring_val = math.exp(-(ring_dist * ring_dist) / (2.0 * ring_sigma * ring_sigma)) * envelope
                core_val = math.exp(-(dist * dist) / 14.0) * core_env * 0.9
                intensity = min(1.25, ring_val + core_val)
                if intensity > 0.005:
                    canvas_f[i][0] += cr * intensity
                    canvas_f[i][1] += cg * intensity
                    canvas_f[i][2] += cb * intensity

        out: list[RGB] = []
        for c in canvas_f:
            rgb = clamp_rgb(c[0], c[1], c[2])
            if not base_glow and rgb[0] < 6 and rgb[1] < 6 and rgb[2] < 6:
                out.append((0, 0, 0))
            else:
                out.append(rgb)
        return out
