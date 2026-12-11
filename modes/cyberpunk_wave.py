"""Cyberpunk Wave neon animation plugin (Virtual 24-Zone Canvas, constant luminance)."""

from __future__ import annotations

from core.palettes import PALETTES, sample_palette
from modes.base import VIRTUAL_ZONE_COUNT, BaseMode, RGB, RenderContext

CYBERPUNK_PALETTE = PALETTES["Cyberpunk"]


class CyberpunkWaveMode(BaseMode):
    """Flowing signature cyan-violet-magenta neon wave rendered on the 24-zone virtual canvas."""

    mode_id = "cyberpunk_wave"
    name = "Cyberpunk Wave"
    description = "Signature neon cyan, ultraviolet, and hot magenta wave across 24 virtual zones."
    sort_order = 20
    supports_speed = True
    supports_palette = False
    is_animated = True

    def __init__(self) -> None:
        self._phase: float = 0.0

    def on_activate(self) -> None:
        self._phase = 0.0

    def render(self, ctx: RenderContext) -> list[RGB]:
        self._phase = (self._phase + ctx.dt * 0.15 * ctx.speed) % 1.0

        canvas: list[RGB] = []
        for i in range(VIRTUAL_ZONE_COUNT):
            u = i / float(VIRTUAL_ZONE_COUNT)
            pos = (self._phase - u * 0.60) % 1.0
            canvas.append(sample_palette(CYBERPUNK_PALETTE, pos))
        return canvas
