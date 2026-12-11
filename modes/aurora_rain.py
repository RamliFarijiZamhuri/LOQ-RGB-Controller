"""Aurora Borealis & Raindrop ambient plugin on the Virtual 24-Zone Canvas."""

from __future__ import annotations

import math
import random
import threading
from dataclasses import dataclass
from typing import Any

from modes.base import VIRTUAL_ZONE_COUNT, BaseMode, RGB, RenderContext, clamp_rgb

# Signature organic Northern Lights colors blended with user palette
AURORA_GREEN: RGB = (10, 245, 145)
AURORA_TEAL: RGB = (0, 210, 225)
AURORA_VIOLET: RGB = (145, 50, 255)


@dataclass
class _Raindrop:
    pos: float
    intensity: float
    decay_rate: float
    color: RGB


class AuroraRainMode(BaseMode):
    """
    Tranquil 24-zone virtual lighting effects:
    - Aurora Borealis: slow organic multi-wave polar sky gradients.
    - Raindrop: gentle random luminous droplets with neighbor bloom and soft decay.
    """

    mode_id = "aurora_rain"
    name = "Aurora & Rain"
    description = "Organic slow Aurora Borealis ribbons or gentle shimmering Raindrops."
    sort_order = 40
    supports_speed = True
    supports_palette = True
    is_animated = True

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._submode: str = "aurora"  # "aurora" | "raindrop"
        self._time: float = 0.0
        self._drops: list[_Raindrop] = []
        self._spawn_accum: float = 0.0

    def configure(self, settings: dict[str, Any]) -> None:
        sub = settings.get("aurora_submode")
        if sub in ("aurora", "raindrop"):
            with self._lock:
                self._submode = sub

    def on_activate(self) -> None:
        self._time = 0.0
        self._drops.clear()
        self._spawn_accum = 0.0

    def get_status_text(self) -> str:
        with self._lock:
            return (
                "Sub-mode: Aurora Borealis (Organic Drift)"
                if self._submode == "aurora"
                else "Sub-mode: Raindrop (Soft Shimmer Decay)"
            )

    def render(self, ctx: RenderContext) -> list[RGB]:
        with self._lock:
            submode = self._submode

        self._time += ctx.dt * ctx.speed
        if submode == "raindrop":
            return self._render_raindrop(ctx)
        return self._render_aurora(ctx)

    def _render_aurora(self, ctx: RenderContext) -> list[RGB]:
        t = self._time * 0.55
        canvas: list[RGB] = []

        for i in range(VIRTUAL_ZONE_COUNT):
            u = i / float(VIRTUAL_ZONE_COUNT - 1)
            # Multi-octave organic interference waves (irrational frequency ratios)
            w1 = 0.5 + 0.5 * math.sin(u * 4.2 + t * 0.85)
            w2 = 0.5 + 0.5 * math.sin(u * 7.1 - t * 0.53 + 1.4)
            w3 = 0.5 + 0.5 * math.sin(u * 2.6 + t * 0.37 + 2.7)

            # Blend palette organically with polar aurora shimmer
            pal_pos = (u * 0.45 + t * 0.07 + 0.14 * w2) % 1.0
            pr, pg, pb = ctx.sample_palette(pal_pos)

            # Mix authentic aurora emerald/violet ribbon when using default palettes
            ribbon = 0.5 * w1 + 0.5 * w3
            ar = AURORA_GREEN[0] * (1.0 - w2) + AURORA_VIOLET[0] * w2
            ag = AURORA_GREEN[1] * (1.0 - w2) + AURORA_TEAL[1] * w2
            ab = AURORA_TEAL[2] * (1.0 - w2) + AURORA_VIOLET[2] * w2

            # 60% selected palette + 40% polar aurora character
            mix_r = pr * 0.60 + ar * 0.40
            mix_g = pg * 0.60 + ag * 0.40
            mix_b = pb * 0.60 + ab * 0.40

            # Gentle breathing curtain intensity (0.35 .. 1.0)
            curtain = 0.35 + 0.65 * (0.6 * ribbon + 0.4 * w2)
            canvas.append(clamp_rgb(mix_r * curtain, mix_g * curtain, mix_b * curtain))
        return canvas

    def _render_raindrop(self, ctx: RenderContext) -> list[RGB]:
        # Spawn gentle random droplets smoothly scaled by speed
        spawn_rate = 1.6 + ctx.speed * 2.2  # drops per second
        self._spawn_accum += ctx.dt * spawn_rate
        while self._spawn_accum >= 1.0:
            self._spawn_accum -= 1.0
            if len(self._drops) < 16:
                pos = random.uniform(0.0, VIRTUAL_ZONE_COUNT - 1.0)
                col = ctx.sample_palette(random.random())
                decay = random.uniform(0.65, 1.35) * (0.65 + 0.45 * ctx.speed)
                self._drops.append(
                    _Raindrop(pos=pos, intensity=random.uniform(0.75, 1.0), decay_rate=decay, color=col)
                )

        # Update droplets
        alive: list[_Raindrop] = []
        for drop in self._drops:
            drop.intensity *= math.exp(-ctx.dt * drop.decay_rate)
            if drop.intensity > 0.015:
                alive.append(drop)
        self._drops = alive

        # Soft moonlit ambient base
        base_col = ctx.sample_palette((self._time * 0.03) % 1.0)
        canvas_f = [
            [base_col[0] * 0.07, base_col[1] * 0.07, base_col[2] * 0.07]
            for _ in range(VIRTUAL_ZONE_COUNT)
        ]

        # Splash each droplet softly across neighboring virtual zones
        sigma = 2.1
        for drop in self._drops:
            cr, cg, cb = drop.color
            amp = drop.intensity
            for i in range(VIRTUAL_ZONE_COUNT):
                d = i - drop.pos
                glow = math.exp(-(d * d) / (2.0 * sigma * sigma)) * amp
                if glow > 0.005:
                    canvas_f[i][0] += cr * glow
                    canvas_f[i][1] += cg * glow
                    canvas_f[i][2] += cb * glow

        return [clamp_rgb(c[0], c[1], c[2]) for c in canvas_f]
