"""Matrix Pulse plugin — Flowing cyber-green digital pulses across the 24-zone canvas."""

from __future__ import annotations

import math
import random
import threading
from dataclasses import dataclass
from typing import Any

from modes.base import VIRTUAL_ZONE_COUNT, BaseMode, RGB, RenderContext, clamp_rgb


@dataclass
class _MatrixStream:
    pos: float
    velocity: float
    tail_len: float
    brightness: float


class MatrixPulseMode(BaseMode):
    """Cyber-green Matrix digital pulse streams flowing across the 24-zone canvas."""

    mode_id = "matrix_pulse"
    name = "Matrix Pulse"
    description = "Digital pulse streams flowing across your keyboard."
    sort_order = 90
    supports_speed = True
    supports_palette = True
    is_animated = True

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._use_palette: bool = False
        self._accent_color: RGB = (0, 255, 85)
        self._time = 0.0
        self._streams: list[_MatrixStream] = []
        self._spawn_accum = 0.0

    def configure(self, settings: dict[str, Any]) -> None:
        aup = settings.get("accent_use_palette")
        ac = settings.get("accent_colors")
        with self._lock:
            if isinstance(aup, dict) and self.mode_id in aup:
                self._use_palette = bool(aup[self.mode_id])
            if isinstance(ac, dict):
                col = ac.get(self.mode_id)
                if isinstance(col, (list, tuple)) and len(col) == 3:
                    self._accent_color = clamp_rgb(col[0], col[1], col[2])

    def on_activate(self) -> None:
        self._time = 0.0
        self._streams = [
            _MatrixStream(pos=3.0, velocity=11.0, tail_len=6.5, brightness=1.0),
            _MatrixStream(pos=15.0, velocity=9.5, tail_len=5.8, brightness=0.85),
        ]
        self._spawn_accum = 0.0

    def render(self, ctx: RenderContext) -> list[RGB]:
        speed = ctx.speed
        self._time += ctx.dt * speed

        # Spawn new phosphor green data packets
        self._spawn_accum += ctx.dt * (1.1 + speed * 1.15)
        while self._spawn_accum >= 1.0:
            self._spawn_accum -= 1.0
            if len(self._streams) < 7:
                from_left = random.random() < 0.78
                vel = random.uniform(8.5, 16.5) * (0.65 + 0.55 * speed)
                self._streams.append(
                    _MatrixStream(
                        pos=-2.0 if from_left else float(VIRTUAL_ZONE_COUNT + 1),
                        velocity=vel if from_left else -vel,
                        tail_len=random.uniform(4.5, 8.5),
                        brightness=random.uniform(0.75, 1.0),
                    )
                )

        alive: list[_MatrixStream] = []
        for s in self._streams:
            s.pos += s.velocity * ctx.dt
            if -10.0 <= s.pos <= VIRTUAL_ZONE_COUNT + 10.0:
                alive.append(s)
        self._streams = alive

        with self._lock:
            use_palette = self._use_palette
            accent = self._accent_color

        # Deep obsidian digital grid bed tinted by accent/palette
        t = self._time
        canvas_f: list[list[float]] = []
        for i in range(VIRTUAL_ZONE_COUNT):
            u = i / float(VIRTUAL_ZONE_COUNT - 1)
            hum = 0.5 + 0.5 * math.sin(u * 9.0 + t * 2.1)
            base_col = ctx.sample_palette((u * 0.45 + t * 0.06) % 1.0) if use_palette else accent
            bed = 0.055 + 0.07 * hum
            canvas_f.append([base_col[0] * bed, base_col[1] * bed, base_col[2] * bed])

        # Paint bright leading heads and trailing digital tails
        for s in self._streams:
            direction = 1.0 if s.velocity >= 0.0 else -1.0
            stream_col = ctx.sample_palette((s.pos / float(VIRTUAL_ZONE_COUNT) + t * 0.08) % 1.0) if use_palette else accent
            sr, sg, sb = stream_col
            for i in range(VIRTUAL_ZONE_COUNT):
                behind = (s.pos - i) * direction
                if -1.1 <= behind <= s.tail_len:
                    if behind < 0.0:
                        head = math.exp(-(behind * behind) / 0.35) * s.brightness
                        tail = 0.0
                    else:
                        head = math.exp(-(behind * behind) / 0.55) * s.brightness
                        tail = math.exp(-behind / (s.tail_len * 0.42)) * s.brightness

                    # Leading head flashes bright white-tinted accent; tail carries accent/palette color
                    glow = max(head, tail)
                    canvas_f[i][0] += sr * glow + (255.0 - sr) * 0.48 * head
                    canvas_f[i][1] += sg * glow + (255.0 - sg) * 0.48 * head
                    canvas_f[i][2] += sb * glow + (255.0 - sb) * 0.48 * head

        return [clamp_rgb(c[0], c[1], c[2]) for c in canvas_f]
