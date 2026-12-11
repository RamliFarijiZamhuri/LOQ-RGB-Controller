"""
Party Burst plugin — High-energy rhythmic color explosions with dynamic flicker
across all 4 zones on the Virtual 24-Zone Canvas, paced by Speed (1..4).
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass

from modes.base import VIRTUAL_ZONE_COUNT, BaseMode, RGB, RenderContext, clamp_rgb


@dataclass
class _ZoneBurst:
    energy: float
    color: RGB
    flicker_phase: float


class PartyBurstMode(BaseMode):
    """Energetic random color bursts with rhythmic flicker synced to Speed."""

    mode_id = "party_burst"
    name = "Party Burst"
    description = "Energetic random color bursts with rhythmic flicker."
    sort_order = 110
    supports_speed = True
    supports_palette = True
    is_animated = True

    _GAMMA = 2.0

    def __init__(self) -> None:
        self._time: float = 0.0
        self._beat_accum: float = 0.0
        self._zones: list[_ZoneBurst] = [
            _ZoneBurst(energy=0.2, color=(0, 212, 255), flicker_phase=i * 1.3)
            for i in range(4)
        ]

    def on_activate(self) -> None:
        self._time = 0.0
        self._beat_accum = 1.0  # Trigger immediate energetic burst on start
        for idx, zb in enumerate(self._zones):
            zb.energy = 0.0
            zb.flicker_phase = idx * 1.7

    def render(self, ctx: RenderContext) -> list[RGB]:
        speed = ctx.speed
        self._time += ctx.dt * speed

        # Rhythmic burst rate scaled smoothly by Speed (1..4) -> ~2.5 to ~7.5 bursts/sec
        bursts_per_sec = 1.8 + speed * 2.8
        self._beat_accum += ctx.dt * bursts_per_sec
        while self._beat_accum >= 1.0:
            self._beat_accum -= 1.0
            # Ignite 1 or 2 zones per beat with punchy contrasting palette hues
            targets = random.sample(range(4), k=2 if random.random() < 0.45 else 1)
            for z_idx in targets:
                self._zones[z_idx].energy = random.uniform(0.85, 1.0)
                self._zones[z_idx].color = ctx.sample_palette(random.random())
                self._zones[z_idx].flicker_phase = random.uniform(0.0, math.tau)

        # Smooth exponential decay per zone
        decay = math.exp(-ctx.dt * (2.8 + speed * 2.1))
        for zb in self._zones:
            zb.energy *= decay

        # Map 4 bursting zones cleanly across 24 virtual LEDs with soft neighbor bleed
        canvas_f = [[0.0, 0.0, 0.0] for _ in range(VIRTUAL_ZONE_COUNT)]
        centers = (2.5, 8.5, 14.5, 20.5)
        sigma = 3.1

        for z_idx, zb in enumerate(self._zones):
            if zb.energy < 0.01:
                continue
            # Dynamic high-energy party shimmer flicker
            flicker = 0.78 + 0.22 * math.sin(self._time * 24.0 + zb.flicker_phase)
            amp = pow(max(0.0, min(1.0, zb.energy * flicker)), self._GAMMA)
            cr, cg, cb = zb.color
            cz = centers[z_idx]
            for i in range(VIRTUAL_ZONE_COUNT):
                d = i - cz
                w = math.exp(-(d * d) / (2.0 * sigma * sigma)) * amp
                if w > 0.005:
                    canvas_f[i][0] += cr * w
                    canvas_f[i][1] += cg * w
                    canvas_f[i][2] += cb * w

        # Subtle party floor glow so transitions stay lively and smooth
        floor_col = ctx.sample_palette((self._time * 0.14) % 1.0)
        out: list[RGB] = []
        for c in canvas_f:
            out.append(
                clamp_rgb(
                    c[0] + floor_col[0] * 0.08,
                    c[1] + floor_col[1] * 0.08,
                    c[2] + floor_col[2] * 0.08,
                )
            )
        return out
