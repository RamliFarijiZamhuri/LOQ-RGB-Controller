"""
Built-in RGB lighting mode plugins (16 total).

Explicitly importing all built-in mode modules here guarantees that PyInstaller's
static module analyzer detects and bundles every built-in mode and its dependencies
(psutil, mss) automatically without needing fragile hiddenimports.
"""

from modes import (
    aurora_rain,
    breathing_glow,
    campfire,
    cyberpunk_wave,
    heartbeat,
    lightning_storm,
    matrix_pulse,
    police_strobe,
    pulse_scanner,
    ripple_type,
    screen_ambilight,
    smooth_wave,
    starlight,
    static,
    system_monitor,
    wpm_heatmap,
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
    breathing_glow,
    wpm_heatmap,
    campfire,
    lightning_storm,
    heartbeat,
    matrix_pulse,
    starlight,
    police_strobe,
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
