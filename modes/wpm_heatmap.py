"""
WPM Heatmap plugin — Measures live typing speed (Words Per Minute) using the shared
Win32 Raw Input `InternalKeyboardMonitor` (safe alongside `hotkeys.py` and `ripple_type.py`)
and smoothly transitions the keyboard thermal palette:
Cool Blue (Idle) -> Emerald Green -> Warm Orange -> Blazing Red (High WPM).
"""

from __future__ import annotations

import math
import threading
import time
from collections import deque

from core.internal_keyboard import (
    InternalKeyEvent,
    InternalKeyboardMonitor,
    get_internal_keyboard_monitor,
)
from modes.base import VIRTUAL_ZONE_COUNT, BaseMode, RGB, RenderContext, clamp_rgb, lerp_rgb

CTRL_VKS = {0x11, 0xA2, 0xA3}
ALT_VKS = {0x12, 0xA4, 0xA5}
IGNORED_MODIFIER_VKS = {
    0x10, 0xA0, 0xA1,  # Shift
    0x11, 0xA2, 0xA3,  # Ctrl
    0x12, 0xA4, 0xA5,  # Alt
    0x5B, 0x5C,        # Win
    0x14, 0x90, 0x91,  # Caps/Num/Scroll Lock
}

# Thermal color stops: (normalized heat 0..1, RGB)
HEATMAP_STOPS: tuple[tuple[float, RGB], ...] = (
    (0.00, (14, 58, 190)),    # Cool idle blue
    (0.32, (0, 215, 130)),    # Steady green
    (0.66, (255, 132, 0)),    # Fast warm orange
    (1.00, (255, 22, 18)),    # Blazing crimson red
)


def _sample_heatmap(heat: float) -> RGB:
    h = max(0.0, min(1.0, float(heat)))
    for i in range(len(HEATMAP_STOPS) - 1):
        h0, c0 = HEATMAP_STOPS[i]
        h1, c1 = HEATMAP_STOPS[i + 1]
        if h0 <= h <= h1:
            t = (h - h0) / max(1e-6, h1 - h0)
            return lerp_rgb(c0, c1, t)
    return HEATMAP_STOPS[-1][1]


class WPMHeatmapMode(BaseMode):
    """
    Real-time typing speed (WPM) thermal heatmap on the Virtual 24-Zone Canvas.
    Shares the app's non-blocking Win32 Raw Input keyboard monitor with zero hook conflicts.
    """

    mode_id = "wpm_heatmap"
    name = "WPM Heatmap"
    description = "Typing speed shifts keyboard color from cool blue to blazing red."
    sort_order = 70
    supports_speed = False
    supports_palette = False
    is_animated = True

    _WINDOW_SECONDS = 8.0
    _MAX_HEAT_WPM = 95.0

    def __init__(self, monitor: InternalKeyboardMonitor | None = None) -> None:
        self._monitor = monitor or get_internal_keyboard_monitor()
        self._lock = threading.Lock()
        self._subscribed = False
        self._keystrokes: deque[float] = deque()
        self._held_ctrl_ts = 0.0
        self._held_alt_ts = 0.0

        self._smoothed_wpm = 0.0
        self._pulse_energy = 0.0
        self._status_text = "Typing Speed: 0 WPM  •  Idle (Cool Blue)"

    def on_activate(self) -> None:
        with self._lock:
            self._keystrokes.clear()
            self._held_ctrl_ts = 0.0
            self._held_alt_ts = 0.0
            self._smoothed_wpm = 0.0
            self._pulse_energy = 0.0
            self._status_text = "Typing Speed: 0 WPM  •  Idle (Cool Blue)"
            already = self._subscribed
            self._subscribed = True

        if not already:
            self._monitor.subscribe(self._on_internal_key)

    def on_deactivate(self) -> None:
        with self._lock:
            was_sub = self._subscribed
            self._subscribed = False
            self._keystrokes.clear()

        if was_sub:
            self._monitor.unsubscribe(self._on_internal_key)

    def _on_internal_key(self, event: InternalKeyEvent) -> None:
        now = time.monotonic()
        vk = event.vk
        with self._lock:
            if vk in CTRL_VKS:
                self._held_ctrl_ts = now if event.is_down else 0.0
                return
            if vk in ALT_VKS:
                self._held_alt_ts = now if event.is_down else 0.0
                return
            if not event.is_down or vk in IGNORED_MODIFIER_VKS:
                return

            # Skip global shortcut combinations
            ctrl_held = self._held_ctrl_ts > 0.0 and (now - self._held_ctrl_ts) < 2.5
            alt_held = self._held_alt_ts > 0.0 and (now - self._held_alt_ts) < 2.5
            if ctrl_held and alt_held:
                return

            self._keystrokes.append(now)
            self._pulse_energy = min(1.0, self._pulse_energy + 0.35)

    def get_status_text(self) -> str:
        with self._lock:
            return self._status_text

    def render(self, ctx: RenderContext) -> list[RGB]:
        now = time.monotonic()
        cutoff = now - self._WINDOW_SECONDS

        with self._lock:
            while self._keystrokes and self._keystrokes[0] < cutoff:
                self._keystrokes.popleft()
            count = len(self._keystrokes)
            pulse = self._pulse_energy
            self._pulse_energy = max(0.0, self._pulse_energy - ctx.dt * 2.2)

        # Effective rolling WPM: 1 word = 5 keystrokes
        raw_wpm = (count / 5.0) * (60.0 / self._WINDOW_SECONDS)

        # Responsive rise, calm gradual cooldown
        tau = 0.45 if raw_wpm >= self._smoothed_wpm else 1.25
        alpha = 1.0 - math.exp(-max(0.001, ctx.dt) / tau)
        self._smoothed_wpm += (raw_wpm - self._smoothed_wpm) * alpha
        if self._smoothed_wpm < 0.4 and count == 0:
            self._smoothed_wpm = 0.0

        heat = min(1.0, self._smoothed_wpm / self._MAX_HEAT_WPM)

        if heat < 0.22:
            tier = "Cool Blue"
        elif heat < 0.52:
            tier = "Steady Green"
        elif heat < 0.80:
            tier = "Warm Orange"
        else:
            tier = "Blazing Red"
        with self._lock:
            self._status_text = f"Live Speed: {int(round(self._smoothed_wpm))} WPM  •  {tier}"

        # Subtle thermal wave across 24 virtual zones (warmer center when typing fast)
        canvas: list[RGB] = []
        t = ctx.elapsed * (1.2 + heat * 3.2)
        for i in range(VIRTUAL_ZONE_COUNT):
            u = i / float(VIRTUAL_ZONE_COUNT - 1)
            center_bias = (1.0 - abs(u - 0.48) * 1.4) * 0.12 * heat
            shimmer = 0.045 * math.sin(u * 5.2 - t) * (0.35 + heat)
            local_heat = max(0.0, min(1.0, heat + center_bias + shimmer))

            r, g, b = _sample_heatmap(local_heat)
            # Subtle brightness lift proportional to heat + live keystroke pulse
            bright = 0.42 + 0.58 * (0.25 + 0.75 * heat) + pulse * 0.14
            canvas.append(clamp_rgb(r * bright, g * bright, b * bright))

        return canvas
