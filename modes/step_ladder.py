"""Step Ladder plugin — Climbing light steps rising and descending across the 24-zone canvas."""

from __future__ import annotations

import math
import threading
from typing import Any

from core.palettes import sample_palette
from modes.base import VIRTUAL_ZONE_COUNT, BaseMode, RGB, RenderContext, clamp_rgb, parse_accent


class StepLadderMode(BaseMode):
    """Distinct glowing steps climbing up and back down across the 24-zone canvas."""

    mode_id = "step_ladder"
    name = "Step Ladder"
    description = "Light steps rising and falling smoothly across all zones."
    sort_order = 130
    supports_speed = True
    supports_palette = True
    is_animated = True

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._use_palette: bool = True
        self._accent_color: RGB = (0, 212, 255)
        self._zone_colors: list[RGB] = [
            (0, 212, 255),
            (0, 150, 255),
            (130, 80, 255),
            (255, 40, 180),
        ]
        self._phase: float = 0.0
        self._color_shift: float = 0.0

    def configure(self, settings: dict[str, Any]) -> None:
        zcols = settings.get("step_ladder_zone_colors")
        with self._lock:
            self._use_palette, self._accent_color = parse_accent(
                self.mode_id, settings, self._use_palette, self._accent_color
            )
            if isinstance(zcols, (list, tuple)) and len(zcols) == 4:
                self._zone_colors = [clamp_rgb(c[0], c[1], c[2]) for c in zcols]

    def on_activate(self) -> None:
        self._phase = 0.0
        self._color_shift = 0.0

    def render(self, ctx: RenderContext) -> list[RGB]:
        step_rate = 0.24 + ctx.speed * 0.26
        prev = self._phase
        self._phase = (self._phase + ctx.dt * step_rate) % 1.0
        if self._phase < prev:
            self._color_shift = (self._color_shift + 0.18) % 1.0

        with self._lock:
            use_palette = self._use_palette
            zone_colors = list(self._zone_colors)

        # Ping-pong ladder level: 0..1..0 with 8 crisp virtual rungs
        tri = self._phase * 2.0 if self._phase < 0.5 else (1.0 - self._phase) * 2.0
        rungs = 8
        active_level = tri * rungs  # 0.0 .. 8.0

        canvas: list[RGB] = []
        max_idx = float(VIRTUAL_ZONE_COUNT - 1)
        for i in range(VIRTUAL_ZONE_COUNT):
            rung_idx = (i * rungs) / float(VIRTUAL_ZONE_COUNT)
            diff = active_level - rung_idx
            if diff >= 0.0:
                # Lit rung with gentle top highlight (smooth across native 24-Zone LEDs)
                top_boost = math.exp(-((diff - 0.35) / 0.65) ** 2) * 0.28
                intensity = min(1.0, 0.72 + top_boost)
            elif diff > -1.1:
                # Smoothstep S-curve fade-in on the approaching rung
                t = max(0.0, min(1.0, 1.0 + diff / 1.1))
                s = t * t * (3.0 - 2.0 * t)
                intensity = 0.06 + 0.66 * s
            else:
                intensity = 0.06

            if use_palette:
                pal_pos = (self._color_shift + (i / max_idx) * 0.65) % 1.0
                r, g, b = ctx.sample_palette(pal_pos)
            else:
                r, g, b = sample_palette(zone_colors, i / max_idx)
            canvas.append(clamp_rgb(r * intensity, g * intensity, b * intensity))

        return canvas
