"""
Dual Clash plugin — Two contrasting orbs from the active Color Palette launch from
the left and right edges, collide at the center (Zones 2-3) in a bright flash, and
rebound smoothly back to the outer edges on the Virtual 24-Zone Canvas.
"""

from __future__ import annotations

import math
import threading
from typing import Any

from modes.base import VIRTUAL_ZONE_COUNT, BaseMode, RGB, RenderContext, clamp_rgb


class DualClashMode(BaseMode):
    """Contrasting left & right light orbs collide at center with a flash and rebound."""

    mode_id = "dual_clash"
    name = "Dual Clash"
    description = "Two light orbs collide at center and rebound."
    sort_order = 120
    supports_speed = True
    supports_palette = True
    is_animated = True

    _GAMMA = 2.2

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._use_palette: bool = True
        self._accent_color: RGB = (0, 210, 255)
        self._right_color: RGB = (255, 40, 180)
        self._phase: float = 0.0
        self._round: int = 0

    def configure(self, settings: dict[str, Any]) -> None:
        aup = settings.get("accent_use_palette")
        ac = settings.get("accent_colors")
        rc = settings.get("dual_clash_right_color")
        with self._lock:
            if isinstance(aup, dict) and self.mode_id in aup:
                self._use_palette = bool(aup[self.mode_id])
            if isinstance(ac, dict):
                col = ac.get(self.mode_id)
                if isinstance(col, (list, tuple)) and len(col) == 3:
                    self._accent_color = clamp_rgb(col[0], col[1], col[2])
            if isinstance(rc, (list, tuple)) and len(rc) == 3:
                self._right_color = clamp_rgb(rc[0], rc[1], rc[2])

    def on_activate(self) -> None:
        self._phase = 0.0
        self._round = 0

    def render(self, ctx: RenderContext) -> list[RGB]:
        # Full launch -> center clash -> rebound cycle paced by Speed (1..4)
        cycles_per_sec = 0.28 + ctx.speed * 0.34
        prev_phase = self._phase
        self._phase = (self._phase + ctx.dt * cycles_per_sec) % 1.0
        if self._phase < prev_phase:
            self._round = (self._round + 1) % 12

        with self._lock:
            use_palette = self._use_palette
            accent = self._accent_color
            right_accent = self._right_color

        if use_palette:
            base_offset = (self._round * 0.19) % 1.0
            left_col = ctx.sample_palette(base_offset)
            right_col = ctx.sample_palette((base_offset + 0.50) % 1.0)
        else:
            left_col = accent
            right_col = right_accent

        center = (VIRTUAL_ZONE_COUNT - 1) / 2.0  # 11.5 (between Zone 2 and Zone 3)
        p = self._phase

        if p < 0.5:
            # Accelerating approach toward the center (ease-in quadratic)
            u = p / 0.5
            travel = u * u
            left_pos = travel * center
            right_pos = (VIRTUAL_ZONE_COUNT - 1.0) - travel * center
            clash_flash = 0.0
        else:
            # Energetic rebound back to outer edges (ease-out cubic)
            u = (p - 0.5) / 0.5
            rebound = 1.0 - ((1.0 - u) ** 2.4)
            left_pos = center * (1.0 - rebound)
            right_pos = center + center * rebound
            # Impact flash peaks immediately at collision (p = 0.5) and decays smoothly
            clash_flash = math.exp(-u * 6.8)

        # Subtle dark ambient floor tinted weakly by both colors
        canvas_f = [
            [
                (left_col[0] + right_col[0]) * 0.03,
                (left_col[1] + right_col[1]) * 0.03,
                (left_col[2] + right_col[2]) * 0.03,
            ]
            for _ in range(VIRTUAL_ZONE_COUNT)
        ]

        orb_sigma = 2.35
        lr, lg, lb = left_col
        rr, rg, rb = right_col
        # Mixed collision hue brightened toward white
        mr = (lr + rr) * 0.5
        mg = (lg + rg) * 0.5
        mb = (lb + rb) * 0.5

        for i in range(VIRTUAL_ZONE_COUNT):
            dl = i - left_pos
            dr = i - right_pos
            gl = pow(math.exp(-(dl * dl) / (2.0 * orb_sigma * orb_sigma)), 1.25)
            gr = pow(math.exp(-(dr * dr) / (2.0 * orb_sigma * orb_sigma)), 1.25)

            canvas_f[i][0] += lr * gl + rr * gr
            canvas_f[i][1] += lg * gl + rg * gr
            canvas_f[i][2] += lb * gl + rb * gr

            if clash_flash > 0.01:
                dc = abs(i - center)
                # Expanding shockwave + dazzling bright center impact flash
                shock_sigma = 2.6 + (1.0 - clash_flash) * 5.2
                flash_w = math.exp(-(dc * dc) / (2.0 * shock_sigma * shock_sigma)) * clash_flash
                flash_gamma = pow(max(0.0, min(1.0, flash_w)), 1.35)
                canvas_f[i][0] += (mr * 0.45 + 255.0 * 0.55) * flash_gamma
                canvas_f[i][1] += (mg * 0.45 + 255.0 * 0.55) * flash_gamma
                canvas_f[i][2] += (mb * 0.45 + 255.0 * 0.55) * flash_gamma

        return [clamp_rgb(c[0], c[1], c[2]) for c in canvas_f]
