"""Police Strobe plugin — Crisp alternating Red (Zones 1-2) and Blue (Zones 3-4) emergency strobe."""

from __future__ import annotations

from modes.base import VIRTUAL_ZONE_COUNT, BaseMode, RGB, RenderContext

RED_STROBE: RGB = (255, 8, 8)
BLUE_STROBE: RGB = (10, 50, 255)
OFF_RGB: RGB = (0, 0, 0)


class PoliceStrobeMode(BaseMode):
    """Sharp alternating double-flash emergency strobe: Zones 1-2 Red, Zones 3-4 Blue."""

    mode_id = "police_strobe"
    name = "Police Strobe"
    description = "Crisp alternating red and blue emergency lightbar strobe."
    sort_order = 100
    supports_speed = True
    supports_palette = False
    is_animated = True
    bypass_smoothing = True  # Keep emergency strobe flashes razor-sharp

    def __init__(self) -> None:
        self._phase = 0.0

    def on_activate(self) -> None:
        self._phase = 0.0

    def render(self, ctx: RenderContext) -> list[RGB]:
        # Full red-then-blue cycle rate (~1.0 .. 2.4 Hz scaled cleanly by speed 1..4)
        cycles_per_sec = 0.70 + ctx.speed * 0.72
        self._phase = (self._phase + ctx.dt * cycles_per_sec) % 1.0
        p = self._phase

        # Authentic lightbar double-strobe timing:
        # 0.00..0.14 Red flash 1 | 0.14..0.22 dark | 0.22..0.38 Red flash 2 | 0.38..0.50 dark
        # 0.50..0.64 Blue flash 1 | 0.64..0.72 dark | 0.72..0.88 Blue flash 2 | 0.88..1.00 dark
        red_on = (0.00 <= p < 0.14) or (0.22 <= p < 0.38)
        blue_on = (0.50 <= p < 0.64) or (0.72 <= p < 0.88)

        left_col = RED_STROBE if red_on else OFF_RGB
        right_col = BLUE_STROBE if blue_on else OFF_RGB

        half = VIRTUAL_ZONE_COUNT // 2
        return [left_col] * half + [right_col] * (VIRTUAL_ZONE_COUNT - half)
