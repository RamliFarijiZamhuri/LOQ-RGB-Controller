"""
Built-in RGB lighting mode plugins.

Explicitly importing the built-in mode modules here guarantees that PyInstaller's
static module analyzer detects and bundles every built-in mode and its dependencies
(psutil, pynput, mss) automatically without needing fragile hiddenimports.
"""

from modes import (
    aurora_rain,
    cyberpunk_wave,
    pulse_scanner,
    ripple_type,
    screen_ambilight,
    smooth_wave,
    static,
    system_monitor,
)
from modes.base import (
    PHYSICAL_ZONE_COUNT,
    VIRTUAL_ZONE_COUNT,
    BaseMode,
    RGB,
    RenderContext,
    ZoneColors,
)
from modes.loader import discover_modes

BUILTIN_MODE_MODULES = (
    static,
    smooth_wave,
    cyberpunk_wave,
    ripple_type,
    pulse_scanner,
    aurora_rain,
    screen_ambilight,
    system_monitor,
)

__all__ = [
    "BaseMode",
    "RGB",
    "RenderContext",
    "ZoneColors",
    "PHYSICAL_ZONE_COUNT",
    "VIRTUAL_ZONE_COUNT",
    "BUILTIN_MODE_MODULES",
    "discover_modes",
]
