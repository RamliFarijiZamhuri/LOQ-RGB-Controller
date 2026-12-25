"""Color Cycle plugin — Classic whole-keyboard silky smooth spectrum fade."""

from __future__ import annotations

from modes.base import VIRTUAL_ZONE_COUNT, BaseMode, RGB, RenderContext, clamp_rgb


class ColorCycleMode(BaseMode):
    """Smoothly cycles the entire keyboard in unison through the active Color Palette."""

    mode_id = "color_cycle"
    name = "Color Cycle"
    description = "Whole keyboard fades smoothly in unison through the active palette."
    sort_order = 60
    supports_speed = True
    supports_palette = True
    is_animated = True

    def __init__(self) -> None:
        self._phase: float = 0.0

    def on_activate(self) -> None:
        self._phase = 0.0

    def render(self, ctx: RenderContext) -> list[RGB]:
        # Full cycle scales gently with Speed (1..4)
        self._phase = (self._phase + ctx.dt * (0.04 + ctx.speed * 0.065)) % 1.0
        r, g, b = ctx.sample_palette(self._phase)
        col = clamp_rgb(r, g, b)
        return [col] * VIRTUAL_ZONE_COUNT
