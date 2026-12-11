"""Smooth Rainbow & Custom Palette Wave plugin on the Virtual 24-Zone Canvas."""

from __future__ import annotations

import threading
from typing import Any

from modes.base import VIRTUAL_ZONE_COUNT, BaseMode, RGB, RenderContext


class SmoothWaveMode(BaseMode):
    """
    Flowing 24-zone virtual wave supporting Rainbow, Cyberpunk, Vaporwave, and Pastel
    palettes with selectable Left/Right flow direction and constant luminance (zero flicker).
    """

    mode_id = "smooth_wave"
    name = "Smooth Wave"
    description = "Silky 24-zone virtual wave using the selected palette (Left or Right flow)."
    sort_order = 15
    supports_speed = True
    supports_palette = True
    is_animated = True

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._direction: str = "right"  # "right" | "left"
        self._phase: float = 0.0

    def configure(self, settings: dict[str, Any]) -> None:
        direction = settings.get("wave_direction")
        if direction in ("left", "right"):
            with self._lock:
                self._direction = direction

    def on_activate(self) -> None:
        self._phase = 0.0

    def render(self, ctx: RenderContext) -> list[RGB]:
        with self._lock:
            dir_sign = -1.0 if self._direction == "right" else 1.0

        # Smooth, continuous phase accumulation with constant brightness (no luminance flicker)
        self._phase = (self._phase + ctx.dt * 0.14 * ctx.speed) % 1.0

        canvas: list[RGB] = []
        for i in range(VIRTUAL_ZONE_COUNT):
            u = i / float(VIRTUAL_ZONE_COUNT)
            pos = (self._phase + dir_sign * u * 0.65) % 1.0
            canvas.append(ctx.sample_palette(pos))
        return canvas
