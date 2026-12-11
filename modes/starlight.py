"""Starlight plugin — Deep cosmos dark backdrop with soft twinkling random stars."""

from __future__ import annotations

import math
import random
from dataclasses import dataclass

from modes.base import VIRTUAL_ZONE_COUNT, BaseMode, RGB, RenderContext, clamp_rgb


@dataclass
class _Star:
    pos: float
    age: float
    duration: float
    peak: float
    color: RGB


class StarlightMode(BaseMode):
    """Dark night sky backdrop illuminated by gentle, randomly twinkling stars."""

    mode_id = "starlight"
    name = "Starlight"
    description = "Dark night backdrop with gentle twinkling stars fading smoothly."
    sort_order = 95
    supports_speed = True
    supports_palette = True
    is_animated = True

    def __init__(self) -> None:
        self._stars: list[_Star] = []
        self._spawn_accum = 0.0

    def on_activate(self) -> None:
        self._stars.clear()
        self._spawn_accum = 0.0

    def render(self, ctx: RenderContext) -> list[RGB]:
        speed = ctx.speed
        spawn_rate = 1.8 + speed * 2.6
        self._spawn_accum += ctx.dt * spawn_rate
        while self._spawn_accum >= 1.0:
            self._spawn_accum -= 1.0
            if len(self._stars) < 14:
                pr, pg, pb = ctx.sample_palette(random.random())
                # Blend palette tint with crisp silvery starlight white
                star_col = clamp_rgb(
                    pr * 0.52 + 255.0 * 0.48,
                    pg * 0.52 + 255.0 * 0.48,
                    pb * 0.52 + 255.0 * 0.48,
                )
                dur = random.uniform(1.1, 2.3) / max(0.55, 0.5 + 0.45 * speed)
                self._stars.append(
                    _Star(
                        pos=random.uniform(0.0, VIRTUAL_ZONE_COUNT - 1.0),
                        age=0.0,
                        duration=dur,
                        peak=random.uniform(0.65, 1.0),
                        color=star_col,
                    )
                )

        alive: list[_Star] = []
        for st in self._stars:
            st.age += ctx.dt
            if st.age < st.duration:
                alive.append(st)
        self._stars = alive

        # Deep tranquil midnight-cosmos floor
        canvas_f = [[4.0, 7.0, 18.0] for _ in range(VIRTUAL_ZONE_COUNT)]

        sigma = 1.55
        for st in self._stars:
            u = st.age / st.duration
            # Smooth symmetrical twinkle rise & soft cosmic decay
            twinkle = (math.sin(u * math.pi) ** 1.45) * st.peak
            if twinkle <= 0.008:
                continue
            sr, sg, sb = st.color
            for i in range(VIRTUAL_ZONE_COUNT):
                d = i - st.pos
                glow = math.exp(-(d * d) / (2.0 * sigma * sigma)) * twinkle
                if glow > 0.006:
                    canvas_f[i][0] += sr * glow
                    canvas_f[i][1] += sg * glow
                    canvas_f[i][2] += sb * glow

        return [clamp_rgb(c[0], c[1], c[2]) for c in canvas_f]
