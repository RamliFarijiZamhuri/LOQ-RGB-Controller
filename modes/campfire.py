"""Campfire plugin — Organic glowing embers and warm flickering flames on the 24-zone canvas."""

from __future__ import annotations

import math
import random

from modes.base import VIRTUAL_ZONE_COUNT, BaseMode, RGB, RenderContext, clamp_rgb, lerp_rgb

FIRE_STOPS: tuple[tuple[float, RGB], ...] = (
    (0.00, (55, 6, 0)),       # Deep smoldering charcoal ember
    (0.32, (195, 28, 0)),     # Rich ember red
    (0.68, (255, 98, 6)),     # Warm crackling orange
    (0.92, (255, 190, 32)),   # Bright golden flame
    (1.00, (255, 238, 120)),  # Hot yellow spark
)


def _sample_fire(v: float) -> RGB:
    v = max(0.0, min(1.0, v))
    for i in range(len(FIRE_STOPS) - 1):
        p0, c0 = FIRE_STOPS[i]
        p1, c1 = FIRE_STOPS[i + 1]
        if p0 <= v <= p1:
            t = (v - p0) / max(1e-6, p1 - p0)
            return lerp_rgb(c0, c1, t)
    return FIRE_STOPS[-1][1]


class CampfireMode(BaseMode):
    """Organic cozy campfire with warm red, orange, and yellow ember flickers."""

    mode_id = "campfire"
    name = "Campfire"
    description = "Warm organic fire embers with red, orange, and golden flickers."
    sort_order = 75
    supports_speed = True
    supports_palette = False
    is_animated = True

    def __init__(self) -> None:
        self._time = 0.0
        self._heat = [0.35 for _ in range(VIRTUAL_ZONE_COUNT)]
        self._spark_accum = 0.0

    def on_activate(self) -> None:
        self._time = 0.0
        self._heat = [0.35 for _ in range(VIRTUAL_ZONE_COUNT)]
        self._spark_accum = 0.0

    def render(self, ctx: RenderContext) -> list[RGB]:
        speed = ctx.speed
        self._time += ctx.dt * speed

        # Gently cool embers and diffuse warmth to neighboring virtual LEDs
        cool_factor = math.exp(-ctx.dt * (2.6 + speed * 1.4))
        next_heat = [0.0] * VIRTUAL_ZONE_COUNT
        for i in range(VIRTUAL_ZONE_COUNT):
            left = self._heat[max(0, i - 1)]
            right = self._heat[min(VIRTUAL_ZONE_COUNT - 1, i + 1)]
            blended = self._heat[i] * 0.56 + (left + right) * 0.22
            next_heat[i] = blended * cool_factor
        self._heat = next_heat

        # Spawn organic crackling sparks mostly toward the warm center hearth
        self._spark_accum += ctx.dt * (6.0 + speed * 8.5)
        while self._spark_accum >= 1.0:
            self._spark_accum -= 1.0
            center = int(round(random.triangular(0, VIRTUAL_ZONE_COUNT - 1, VIRTUAL_ZONE_COUNT * 0.48)))
            center = max(0, min(VIRTUAL_ZONE_COUNT - 1, center))
            burst = random.uniform(0.55, 1.0)
            for offset in (-1, 0, 1):
                idx = center + offset
                if 0 <= idx < VIRTUAL_ZONE_COUNT:
                    falloff = 1.0 if offset == 0 else 0.62
                    self._heat[idx] = min(1.0, max(self._heat[idx], burst * falloff))

        # Blend organic fire bed wave with live sparks
        t = self._time
        canvas: list[RGB] = []
        for i in range(VIRTUAL_ZONE_COUNT):
            u = i / float(VIRTUAL_ZONE_COUNT - 1)
            hearth_shape = 0.72 + 0.28 * math.sin(u * math.pi)
            wave = (
                0.38
                + 0.18 * math.sin(u * 5.7 + t * 2.4)
                + 0.14 * math.sin(u * 11.3 - t * 3.9 + 1.1)
                + 0.08 * math.sin(u * 17.0 + t * 5.2)
            )
            energy = max(0.08, min(1.0, (wave * 0.55 + self._heat[i] * 0.65) * hearth_shape))
            r, g, b = _sample_fire(energy)
            canvas.append(clamp_rgb(r, g, b))

        return canvas
