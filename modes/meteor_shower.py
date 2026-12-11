"""
Meteor Shower plugin — Bright luminous meteors streaking rapidly across the
Virtual 24-Zone Canvas with silky exponentially decaying gamma-corrected trails.
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass

from modes.base import VIRTUAL_ZONE_COUNT, BaseMode, RGB, RenderContext, clamp_rgb


@dataclass
class _Meteor:
    pos: float
    velocity: float
    tail_len: float
    color: RGB
    brightness: float


class MeteorShowerMode(BaseMode):
    """Fast luminous meteors gliding across 24 zones with exponential fading trails."""

    mode_id = "meteor_shower"
    name = "Meteor Shower"
    description = "Streaking meteors with smooth exponential fading trails."
    sort_order = 115
    supports_speed = True
    supports_palette = True
    is_animated = True

    _GAMMA = 2.2

    def __init__(self) -> None:
        self._meteors: list[_Meteor] = []
        self._spawn_accum: float = 0.0
        self._palette_cursor: float = 0.0

    def on_activate(self) -> None:
        self._meteors = [
            _Meteor(
                pos=-1.0,
                velocity=24.0,
                tail_len=7.5,
                color=(0, 225, 255),
                brightness=1.0,
            )
        ]
        self._spawn_accum = 0.0
        self._palette_cursor = 0.0

    def render(self, ctx: RenderContext) -> list[RGB]:
        speed = ctx.speed

        # Spawn streaking meteors steadily paced by Speed (1..4)
        spawn_rate = 0.75 + speed * 0.85
        self._spawn_accum += ctx.dt * spawn_rate
        while self._spawn_accum >= 1.0:
            self._spawn_accum -= 1.0
            if len(self._meteors) < 5:
                self._palette_cursor = (self._palette_cursor + random.uniform(0.17, 0.34)) % 1.0
                col = ctx.sample_palette(self._palette_cursor)
                left_to_right = random.random() < 0.80
                vel = random.uniform(16.0, 26.0) * (0.55 + 0.55 * speed)
                self._meteors.append(
                    _Meteor(
                        pos=-2.0 if left_to_right else float(VIRTUAL_ZONE_COUNT + 1),
                        velocity=vel if left_to_right else -vel,
                        tail_len=random.uniform(5.5, 9.5),
                        color=col,
                        brightness=random.uniform(0.82, 1.0),
                    )
                )

        alive: list[_Meteor] = []
        for m in self._meteors:
            m.pos += m.velocity * ctx.dt
            if -14.0 <= m.pos <= VIRTUAL_ZONE_COUNT + 14.0:
                alive.append(m)
        self._meteors = alive

        # Deep calm twilight backdrop
        canvas_f = [[4.0, 6.0, 14.0] for _ in range(VIRTUAL_ZONE_COUNT)]

        for m in self._meteors:
            direction = 1.0 if m.velocity >= 0.0 else -1.0
            mr, mg, mb = m.color
            for i in range(VIRTUAL_ZONE_COUNT):
                behind = (m.pos - i) * direction
                if -1.5 <= behind <= m.tail_len * 1.4:
                    if behind < 0.0:
                        # Soft leading bow glow
                        head = math.exp(-(behind * behind) / 0.45) * m.brightness
                        tail = 0.0
                    else:
                        head = math.exp(-(behind * behind) / 0.70) * m.brightness
                        # Smooth exponential tail with perceptual gamma falloff
                        raw_tail = math.exp(-behind / (m.tail_len * 0.48)) * m.brightness
                        tail = pow(max(0.0, min(1.0, raw_tail)), self._GAMMA * 0.72)

                    # Blazing near-white core head transitioning into vivid palette tail
                    core_white = head * 155.0
                    trail_amp = max(head, tail)
                    canvas_f[i][0] += mr * trail_amp + core_white
                    canvas_f[i][1] += mg * trail_amp + core_white
                    canvas_f[i][2] += mb * trail_amp + core_white

        return [clamp_rgb(c[0], c[1], c[2]) for c in canvas_f]
