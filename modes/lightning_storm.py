"""Lightning Storm plugin — Deep midnight clouds punctuated by sudden cyan-white strikes."""

from __future__ import annotations

import math
import random
from dataclasses import dataclass

from modes.base import VIRTUAL_ZONE_COUNT, BaseMode, RGB, RenderContext, clamp_rgb


@dataclass
class _Bolt:
    center: float
    age: float
    strength: float
    double_flash: bool
    width: float


class LightningStormMode(BaseMode):
    """Dark blue-violet thunderclouds with rapid, dramatic white-cyan lightning flashes."""

    mode_id = "lightning_storm"
    name = "Lightning Storm"
    description = "Dark storm clouds pierced by random cyan-white lightning strikes."
    sort_order = 80
    supports_speed = True
    supports_palette = False
    is_animated = True

    def __init__(self) -> None:
        self._time = 0.0
        self._bolts: list[_Bolt] = []
        self._next_strike = 0.35

    def on_activate(self) -> None:
        self._time = 0.0
        self._bolts.clear()
        self._next_strike = 0.25

    def render(self, ctx: RenderContext) -> list[RGB]:
        speed = ctx.speed
        self._time += ctx.dt * speed

        # Schedule unpredictable thunderstorm strikes
        self._next_strike -= ctx.dt * (0.65 + speed * 0.55)
        if self._next_strike <= 0.0:
            self._bolts.append(
                _Bolt(
                    center=random.uniform(1.0, VIRTUAL_ZONE_COUNT - 2.0),
                    age=0.0,
                    strength=random.uniform(0.85, 1.0),
                    double_flash=(random.random() < 0.60),
                    width=random.uniform(2.6, 5.2),
                )
            )
            self._next_strike = random.uniform(0.55, 2.4)

        alive: list[_Bolt] = []
        for bolt in self._bolts:
            bolt.age += ctx.dt
            if bolt.age < 0.72:
                alive.append(bolt)
        self._bolts = alive

        # Moody drifting deep navy / indigo storm cloud base
        t = self._time * 0.75
        canvas_f: list[list[float]] = []
        for i in range(VIRTUAL_ZONE_COUNT):
            u = i / float(VIRTUAL_ZONE_COUNT - 1)
            cloud = 0.5 + 0.5 * math.sin(u * 4.4 + t * 0.9)
            violet = 0.5 + 0.5 * math.sin(u * 6.8 - t * 0.65 + 1.7)
            br = 10.0 + 30.0 * violet
            bg = 14.0 + 24.0 * cloud
            bb = 58.0 + 56.0 * (0.6 * cloud + 0.4 * violet)
            canvas_f.append([br, bg, bb])

        # Overlay sharp decaying lightning flashes
        for bolt in self._bolts:
            # Primary strike + optional secondary re-strike flicker
            flash1 = math.exp(-bolt.age * 11.5)
            flash2 = 0.0
            if bolt.double_flash and bolt.age >= 0.095:
                flash2 = 0.85 * math.exp(-(bolt.age - 0.095) * 14.0)
            env = min(1.0, (flash1 + flash2) * bolt.strength)
            if env <= 0.01:
                continue

            for i in range(VIRTUAL_ZONE_COUNT):
                d = (i - bolt.center) / bolt.width
                spatial = math.exp(-0.5 * d * d)
                power = env * spatial
                if power > 0.008:
                    # Bright icy white core + electric cyan glow on edges
                    core = power ** 1.35
                    canvas_f[i][0] += 235.0 * core + 55.0 * power
                    canvas_f[i][1] += 248.0 * core + 175.0 * power
                    canvas_f[i][2] += 255.0 * power * 1.15

        return [clamp_rgb(c[0], c[1], c[2]) for c in canvas_f]
