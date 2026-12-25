"""Step Ladder plugin — Climbing light steps rising and descending across the 24-zone canvas."""

from __future__ import annotations

import math

from modes.base import VIRTUAL_ZONE_COUNT, BaseMode, RGB, RenderContext, clamp_rgb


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
        self._phase: float = 0.0
        self._color_shift: float = 0.0

    def on_activate(self) -> None:
        self._phase = 0.0
        self._color_shift = 0.0

    def render(self, ctx: RenderContext) -> list[RGB]:
        step_rate = 0.24 + ctx.speed * 0.26
        prev = self._phase
        self._phase = (self._phase + ctx.dt * step_rate) % 1.0
        if self._phase < prev:
            self._color_shift = (self._color_shift + 0.18) % 1.0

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
                # Lit rung with bright leading top edge
                top_boost = math.exp(-((diff - 0.35) / 0.55) ** 2) * 0.35
                intensity = min(1.0, 0.72 + top_boost)
            elif diff > -0.7:
                # Smooth fade-in edge on the next rung
                intensity = 0.06 + 0.66 * ((1.0 + diff / 0.7) ** 2.0)
            else:
                intensity = 0.06

            pal_pos = (self._color_shift + (i / max_idx) * 0.65) % 1.0
            r, g, b = ctx.sample_palette(pal_pos)
            canvas.append(clamp_rgb(r * intensity, g * intensity, b * intensity))

        return canvas
