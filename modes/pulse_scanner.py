"""Pulse Center & Cylon Scanner plugin on the Virtual 24-Zone Canvas."""

from __future__ import annotations

import math
import threading
from typing import Any

from modes.base import VIRTUAL_ZONE_COUNT, BaseMode, RGB, RenderContext, clamp_rgb


class PulseScannerMode(BaseMode):
    """
    Two cinematic 24-zone virtual effects in one plugin:
    - Pulse Center: luminous color wave radiating from the keyboard center to both edges.
    - Cylon Scanner: iconic smooth back-and-forth scanning beam with glowing trail.
    """

    mode_id = "pulse_scanner"
    name = "Pulse & Scanner"
    description = "Pulse Center (radiates outward from center) or smooth Cylon Scanner sweep."
    sort_order = 35
    supports_speed = True
    supports_palette = True
    is_animated = True

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._submode: str = "pulse_center"  # "pulse_center" | "cylon_scanner"
        self._use_palette: bool = True
        self._accent_color: RGB = (0, 230, 255)
        self._phase: float = 0.0
        self._color_phase: float = 0.0
        self._trail: list[list[float]] = [[0.0, 0.0, 0.0] for _ in range(VIRTUAL_ZONE_COUNT)]

    def configure(self, settings: dict[str, Any]) -> None:
        sub = settings.get("pulse_submode")
        aup = settings.get("accent_use_palette")
        ac = settings.get("accent_colors")
        with self._lock:
            if sub in ("pulse_center", "cylon_scanner"):
                self._submode = sub
            if isinstance(aup, dict) and self.mode_id in aup:
                self._use_palette = bool(aup[self.mode_id])
            if isinstance(ac, dict):
                col = ac.get(self.mode_id)
                if isinstance(col, (list, tuple)) and len(col) == 3:
                    self._accent_color = clamp_rgb(col[0], col[1], col[2])

    def on_activate(self) -> None:
        self._phase = 0.0
        self._color_phase = 0.0
        self._trail = [[0.0, 0.0, 0.0] for _ in range(VIRTUAL_ZONE_COUNT)]

    def get_status_text(self) -> str:
        with self._lock:
            return (
                "Sub-mode: Pulse Center (Center → Edges)"
                if self._submode == "pulse_center"
                else "Sub-mode: Cylon Scanner (Back & Forth Sweep)"
            )

    def render(self, ctx: RenderContext) -> list[RGB]:
        with self._lock:
            submode = self._submode
            use_palette = self._use_palette
            accent = self._accent_color

        self._phase += ctx.dt * ctx.speed
        self._color_phase = (self._color_phase + ctx.dt * 0.08 * ctx.speed) % 1.0

        if submode == "cylon_scanner":
            return self._render_cylon(ctx, use_palette, accent)
        return self._render_pulse_center(ctx, use_palette, accent)

    def _render_pulse_center(self, ctx: RenderContext, use_palette: bool, accent: RGB) -> list[RGB]:
        center = (VIRTUAL_ZONE_COUNT - 1) / 2.0  # 11.5
        max_dist = center
        # Smooth continuous outward wave phase
        wave_t = self._phase * 2.1

        canvas: list[RGB] = []
        for i in range(VIRTUAL_ZONE_COUNT):
            norm_dist = abs(i - center) / max_dist  # 0.0 at center .. 1.0 at outer edges
            # Outward traveling cosine pulse (soft peaks & troughs, never harsh black blink)
            pulse = 0.5 + 0.5 * math.cos((norm_dist * 1.45 - wave_t * 0.45) * 2.0 * math.pi)
            # Gentle gamma shaping for luminous glow
            brightness = 0.14 + 0.86 * (pulse ** 1.65)
            if use_palette:
                col_pos = (self._color_phase + norm_dist * 0.42) % 1.0
                r, g, b = ctx.sample_palette(col_pos)
            else:
                r, g, b = accent
            canvas.append(clamp_rgb(r * brightness, g * brightness, b * brightness))
        return canvas

    def _render_cylon(self, ctx: RenderContext, use_palette: bool, accent: RGB) -> list[RGB]:
        # Smooth cosine pendulum across 0 .. 23 (slows naturally at endpoints)
        sweep = 0.5 - 0.5 * math.cos(self._phase * 2.1)
        head_pos = sweep * (VIRTUAL_ZONE_COUNT - 1)
        beam_color = ctx.sample_palette(self._color_phase) if use_palette else accent
        sigma = 2.4

        # Exponential phosphor persistence trail
        decay = math.exp(-ctx.dt * (2.4 + ctx.speed * 2.2))

        canvas: list[RGB] = []
        for i in range(VIRTUAL_ZONE_COUNT):
            # Decay existing trail
            self._trail[i][0] *= decay
            self._trail[i][1] *= decay
            self._trail[i][2] *= decay

            # Add Gaussian scanner eye
            dist = i - head_pos
            eye = math.exp(-(dist * dist) / (2.0 * sigma * sigma))
            if eye > 0.01:
                self._trail[i][0] = max(self._trail[i][0], beam_color[0] * eye)
                self._trail[i][1] = max(self._trail[i][1], beam_color[1] * eye)
                self._trail[i][2] = max(self._trail[i][2], beam_color[2] * eye)

            # Subtle dark ambient floor (5%) so idle zones stay sleek
            floor_r, floor_g, floor_b = beam_color[0] * 0.05, beam_color[1] * 0.05, beam_color[2] * 0.05
            canvas.append(
                clamp_rgb(
                    max(floor_r, self._trail[i][0]),
                    max(floor_g, self._trail[i][1]),
                    max(floor_b, self._trail[i][2]),
                )
            )
        return canvas
