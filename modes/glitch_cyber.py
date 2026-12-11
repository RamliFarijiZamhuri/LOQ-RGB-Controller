"""
Glitch Cyber plugin — Calm low-intensity base interrupted by sudden, razor-fast
neon glitch bursts in random keyboard zones on the Virtual 24-Zone Canvas.
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass

from modes.base import VIRTUAL_ZONE_COUNT, BaseMode, RGB, RenderContext, clamp_rgb

GLITCH_NEON_ACCENTS: tuple[RGB, ...] = (
    (0, 245, 255),    # Electric cyan
    (255, 24, 175),   # Hot magenta
    (240, 250, 255),  # Static white flash
    (120, 255, 95),   # Acid cyber green
)


@dataclass
class _GlitchBurst:
    start: int
    end: int
    age: float
    duration: float
    color: RGB
    stutter: bool


class GlitchCyberMode(BaseMode):
    """Calm dimmed base punctuated by sudden high-speed neon cyber glitches."""

    mode_id = "glitch_cyber"
    name = "Glitch Cyber"
    description = "Calm base with sudden neon cyber glitch bursts."
    sort_order = 105
    supports_speed = True
    supports_palette = True
    is_animated = True

    _GAMMA = 2.2

    def __init__(self) -> None:
        self._time: float = 0.0
        self._glitches: list[_GlitchBurst] = []
        self._next_glitch: float = 0.35

    def on_activate(self) -> None:
        self._time = 0.0
        self._glitches.clear()
        self._next_glitch = 0.25

    def render(self, ctx: RenderContext) -> list[RGB]:
        speed = ctx.speed
        self._time += ctx.dt * speed

        # Schedule unpredictable short cyber glitch pulses scaled by speed (1..4)
        self._next_glitch -= ctx.dt * (0.55 + speed * 0.65)
        if self._next_glitch <= 0.0:
            zone = random.randint(0, 3)
            span = random.randint(4, 7)
            start = max(0, min(VIRTUAL_ZONE_COUNT - span, zone * 6 + random.randint(-1, 1)))
            end = min(VIRTUAL_ZONE_COUNT, start + span)

            if random.random() < 0.55:
                color = ctx.sample_palette(random.random())
            else:
                color = random.choice(GLITCH_NEON_ACCENTS)

            self._glitches.append(
                _GlitchBurst(
                    start=start,
                    end=end,
                    age=0.0,
                    duration=random.uniform(0.06, 0.16),
                    color=color,
                    stutter=(random.random() < 0.55),
                )
            )
            self._next_glitch = random.uniform(0.28, 1.45)

        alive: list[_GlitchBurst] = []
        for g in self._glitches:
            g.age += ctx.dt
            if g.age < g.duration:
                alive.append(g)
        self._glitches = alive

        # Calm gamma-smoothed low-intensity base tinted by active palette
        t = self._time * 0.45
        base_col = ctx.sample_palette((t * 0.06) % 1.0)
        canvas: list[RGB] = []
        for i in range(VIRTUAL_ZONE_COUNT):
            u = i / float(VIRTUAL_ZONE_COUNT - 1)
            hum = 0.36 + 0.10 * math.sin(u * 4.0 + t)
            level = pow(max(0.0, min(1.0, hum)), self._GAMMA)
            # Blend subtle midnight blue-violet base with dimmed active palette hue
            br = base_col[0] * level * 0.85 + 14.0 * level
            bg = base_col[1] * level * 0.70 + 18.0 * level
            bb = base_col[2] * level * 0.90 + 68.0 * level
            canvas.append(clamp_rgb(br, bg, bb))

        # Overlay crisp high-contrast neon glitches
        for g in self._glitches:
            prog = g.age / max(0.01, g.duration)
            if g.stutter and (0.38 <= prog <= 0.58):
                # Micro dropout frame inside a double-glitch stutter
                continue
            strength = pow(max(0.0, 1.0 - prog * 0.55), 1.4)
            gr, gg, gb = g.color
            for idx in range(g.start, g.end):
                canvas[idx] = clamp_rgb(gr * strength, gg * strength, gb * strength)

        return canvas
