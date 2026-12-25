"""
Breathing Glow plugin — Ultra-smooth classic whole-keyboard fade using a sine curve
combined with perceptual gamma correction (`pow(value, 2.2)`).
Automatically advances cleanly to the next color in the active Color Palette
at every dark trough of the breathing cycle.
"""

from __future__ import annotations

import math
import threading
from typing import Any

from modes.base import VIRTUAL_ZONE_COUNT, BaseMode, RGB, RenderContext, clamp_rgb


class BreathingGlowMode(BaseMode):
    """
    Smooth classic fade-in / fade-out across all zones with gamma 2.2 correction
    for silky low-brightness transitions, cycling through the active Color Palette
    at the darkest point of each breath.
    """

    mode_id = "breathing_glow"
    name = "Breathing Glow"
    description = "Smooth classic fade cycling through palette colors."
    sort_order = 65
    supports_speed = True
    supports_palette = True
    is_animated = True

    _GAMMA = 2.2

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._use_palette: bool = True
        self._accent_color: RGB = (37, 99, 235)
        self._phase: float = 0.0
        self._color_index: int = 0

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
        self._phase = 0.0
        self._color_index = 0

    def render(self, ctx: RenderContext) -> list[RGB]:
        # Breath frequency scales smoothly with Speed (1..4) -> ~0.18 to ~0.62 breaths/sec
        cycles_per_sec = 0.14 + ctx.speed * 0.24
        self._phase += ctx.dt * cycles_per_sec * math.tau

        # Switch cleanly to the next palette color right at the darkest trough (phase wraps)
        if self._phase >= math.tau:
            steps = int(self._phase // math.tau)
            self._phase %= math.tau
            palette_len = max(1, len(ctx.palette_colors))
            self._color_index = (self._color_index + steps) % palette_len

        # Smooth sine-based breathing curve in [0.0, 1.0]:
        # sin(phase / 2)^2 == 0.5 - 0.5 * cos(phase) starts at 0, peaks at pi, returns to 0 at 2*pi
        linear = 0.5 - 0.5 * math.cos(self._phase)
        # Apply perceptual gamma correction (pow(v, 2.2)) for silky low-level transitions
        intensity = pow(max(0.0, min(1.0, linear)), self._GAMMA)

        with self._lock:
            use_palette = self._use_palette
            accent = self._accent_color

        if not use_palette:
            r, g, b = accent
        else:
            colors = ctx.palette_colors
            if colors:
                r, g, b = colors[self._color_index % len(colors)]
            else:
                r, g, b = (37, 99, 235)

        rgb = clamp_rgb(r * intensity, g * intensity, b * intensity)
        return [rgb] * VIRTUAL_ZONE_COUNT
