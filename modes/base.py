"""Abstract BaseMode contract supporting both 4-Zone physical and 24-Zone virtual canvases."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Sequence

from core.palettes import get_palette, sample_palette

RGB = tuple[int, int, int]
ZoneColors = tuple[RGB, RGB, RGB, RGB]

PHYSICAL_ZONE_COUNT = 4
VIRTUAL_ZONE_COUNT = 24


def clamp_rgb(r: float, g: float, b: float) -> RGB:
    """Clamp float or int RGB channels safely into 0..255 integers."""
    return (
        max(0, min(255, int(round(r)))),
        max(0, min(255, int(round(g)))),
        max(0, min(255, int(round(b)))),
    )


def lerp_rgb(a: RGB, b: RGB, t: float) -> RGB:
    """Linearly interpolate between two RGB colors with t in [0.0, 1.0]."""
    t = max(0.0, min(1.0, t))
    return (
        int(round(a[0] + (b[0] - a[0]) * t)),
        int(round(a[1] + (b[1] - a[1]) * t)),
        int(round(a[2] + (b[2] - a[2]) * t)),
    )


def parse_accent(
    mode_id: str,
    settings: dict[str, Any],
    use_palette: bool,
    accent_color: RGB,
) -> tuple[bool, RGB]:
    """Read per-mode Palette toggle and custom Accent RGB safely from settings."""
    aup = settings.get("accent_use_palette")
    ac = settings.get("accent_colors")
    if isinstance(aup, dict) and mode_id in aup:
        use_palette = bool(aup[mode_id])
    if isinstance(ac, dict):
        col = ac.get(mode_id)
        if isinstance(col, (list, tuple)) and len(col) == 3:
            accent_color = clamp_rgb(col[0], col[1], col[2])
    return use_palette, accent_color


@dataclass
class RenderContext:
    """Shared per-frame state passed from the RGB engine to the active mode."""

    dt: float                           # Delta time since previous frame (seconds)
    elapsed: float                      # Total seconds since mode activation
    speed: float                        # Normalized speed multiplier (0.2 .. 3.0)
    speed_percent: int                  # Raw UI speed slider (1 .. 100)
    brightness_scale: float             # Normalized brightness (0.0 .. 1.0)
    smoothness_percent: int = 65        # Raw UI smoothness slider (0 .. 100)
    palette_name: str = "Cyberpunk"     # Active color palette name
    palette_colors: list[RGB] = field(default_factory=lambda: get_palette("Cyberpunk"))
    extra: dict[str, Any] = field(default_factory=dict)

    def sample_palette(self, position: float) -> RGB:
        """Sample the currently active color palette smoothly at position in [0, 1)."""
        return sample_palette(self.palette_colors, position)


class BaseMode(ABC):
    """
    Plugin interface (Strategy Pattern) for Lenovo LOQ RGB lighting modes.

    A plugin's `render(ctx)` method may return either:
    - 24 RGB tuples (Virtual 24-Zone Canvas — automatically downsampled 6->1 by RGBEngine)
    - 4 RGB tuples (Direct 4-Zone physical output for legacy/static modes)
    """

    mode_id: str = ""
    name: str = "Unnamed Mode"
    description: str = ""
    sort_order: int = 100
    supports_speed: bool = True
    supports_palette: bool = False
    is_animated: bool = True
    bypass_smoothing: bool = False

    def on_activate(self) -> None:
        """Called once when this mode becomes active (start listeners/timers here)."""

    def on_deactivate(self) -> None:
        """Called once when switching away or shutting down (clean up resources here)."""

    def configure(self, settings: dict[str, Any]) -> None:
        """Update mode-specific parameters thread-safely from the GUI or config."""

    def get_status_text(self) -> str:
        """Optional short live telemetry string shown in the UI."""
        return ""

    def is_idle(self) -> bool:
        """Return True when an animated/reactive mode has nothing active to draw (enables adaptive sleep)."""
        return False

    def set_wake_callback(self, callback) -> None:
        """Optional hook supplied by RGBEngine so reactive modes can wake adaptive sleep instantly."""

    @abstractmethod
    def render(self, ctx: RenderContext) -> Sequence[RGB]:
        """Compute and return either 24 (Virtual Canvas) or 4 (Physical) RGB tuples."""
