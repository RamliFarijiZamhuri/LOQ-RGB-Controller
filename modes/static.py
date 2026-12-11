"""Static 4-Zone RGB color mode plugin."""

from __future__ import annotations

import threading
from typing import Any

from modes.base import BaseMode, RGB, RenderContext, clamp_rgb

STATIC_PRESETS: dict[str, list[RGB]] = {
    "LOQ Cyan": [(0, 220, 255), (0, 180, 255), (0, 140, 255), (0, 220, 255)],
    "Cyberpunk": [(0, 240, 255), (110, 40, 255), (255, 0, 180), (255, 20, 120)],
    "Warm White": [(255, 220, 170), (255, 220, 170), (255, 220, 170), (255, 220, 170)],
    "Inferno": [(255, 20, 0), (255, 90, 0), (255, 160, 0), (255, 220, 40)],
    "Emerald": [(0, 255, 120), (0, 230, 160), (0, 200, 140), (0, 255, 100)],
    "Sunset": [(255, 60, 90), (255, 110, 50), (210, 50, 180), (90, 40, 255)],
}


class StaticMode(BaseMode):
    """Display user-chosen static colors across the 4 keyboard zones."""

    mode_id = "static"
    name = "Static"
    description = "Set custom fixed colors independently for each of the 4 zones."
    sort_order = 10
    supports_speed = False
    supports_palette = True
    is_animated = False

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._colors: list[RGB] = list(STATIC_PRESETS["Cyberpunk"])

    def configure(self, settings: dict[str, Any]) -> None:
        colors = settings.get("static_colors")
        if isinstance(colors, (list, tuple)) and len(colors) == 4:
            parsed: list[RGB] = []
            for item in colors:
                if isinstance(item, (list, tuple)) and len(item) == 3:
                    parsed.append(clamp_rgb(item[0], item[1], item[2]))
            if len(parsed) == 4:
                with self._lock:
                    self._colors = parsed

    def set_zone_color(self, zone_index: int, color: RGB) -> None:
        if 0 <= zone_index < 4:
            with self._lock:
                self._colors[zone_index] = clamp_rgb(*color)

    def set_all_colors(self, colors: list[RGB]) -> None:
        if len(colors) == 4:
            with self._lock:
                self._colors = [clamp_rgb(*c) for c in colors]

    def get_colors(self) -> list[RGB]:
        with self._lock:
            return list(self._colors)

    def render(self, ctx: RenderContext) -> list[RGB]:
        with self._lock:
            return list(self._colors)
