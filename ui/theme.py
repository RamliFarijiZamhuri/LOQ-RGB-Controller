"""
LOQ RGB Controller v1.1.0 — Luminous Aurora-Indigo Colorful Theme.
Brighter, vibrant midnight-indigo surfaces (never overly black), translucent glass
elevation, rich colorful palette swatches, and local Google Fonts (Montserrat & Rajdhani).
"""

from __future__ import annotations

import logging
from dataclasses import dataclass

from PySide6.QtGui import QFontDatabase

from core.palettes import PALETTES
from core.paths import get_resource_path

logger = logging.getLogger(__name__)

# Luminous Midnight-Indigo Surface Hierarchy (brighter, cleaner, more colorful than dark black)
BG_WINDOW = "#11192E"
BG_WINDOW_ALT = "#172240"
BG_SURFACE = "#1A2644"
BG_ELEVATED = "#223257"
BG_TILE = "#223154"
BG_TILE_HOVER = "#2B3E6B"
BG_TILE_ACTIVE = "#293E6E"
BG_INSET = "#141F3A"

ACCENT_BLUE = "#3B82F6"
ACCENT_CYAN = "#22D3EE"
ACCENT_VIOLET = "#8B5CF6"
ACCENT_MINT = "#34D399"
TEXT_PRIMARY = "#F8FAFC"
TEXT_SECONDARY = "#A9BAD6"
TEXT_MUTED = "#7B91B5"
STAR_GOLD = "#FBBF24"

# Signature luminous hue for each of the 16 modes so the grid feels vibrant & colorful
MODE_ACCENT_COLORS: dict[str, str] = {
    "static": "#38BDF8",
    "smooth_wave": "#22D3EE",
    "cyberpunk_wave": "#F43F9E",
    "ripple_type": "#06B6D4",
    "pulse_scanner": "#818CF8",
    "aurora_rain": "#34D399",
    "screen_ambilight": "#C084FC",
    "system_monitor": "#10B981",
    "breathing_glow": "#A78BFA",
    "wpm_heatmap": "#FB923C",
    "campfire": "#F97316",
    "lightning_storm": "#60A5FA",
    "heartbeat": "#FB7185",
    "matrix_pulse": "#4ADE80",
    "starlight": "#FDE047",
    "police_strobe": "#F43F5E",
}


@dataclass(frozen=True)
class LoadedFonts:
    ui_family: str = "Segoe UI"
    gaming_family: str = "Segoe UI"


def load_local_fonts() -> LoadedFonts:
    """
    Load local `.ttf` fonts from `assets/fonts/` using PyInstaller-safe path resolution.
    Returns resolved family names with guaranteed fallback to `Segoe UI`.
    """
    fonts_dir = get_resource_path("assets", "fonts")
    ui_family = "Segoe UI"
    gaming_family = "Segoe UI"

    if not fonts_dir.is_dir():
        logger.warning("Fonts directory not found at %s; falling back to Segoe UI.", fonts_dir)
        return LoadedFonts(ui_family=ui_family, gaming_family=gaming_family)

    loaded_families: list[str] = []
    for ttf_path in sorted(fonts_dir.glob("*.ttf")):
        try:
            font_id = QFontDatabase.addApplicationFont(str(ttf_path))
            if font_id >= 0:
                for fam in QFontDatabase.applicationFontFamilies(font_id):
                    if fam not in loaded_families:
                        loaded_families.append(fam)
            else:
                logger.warning("QFontDatabase failed to load font: %s", ttf_path.name)
        except Exception as exc:
            logger.warning("Error loading font %s: %s", ttf_path.name, exc)

    mont_matches = [f for f in loaded_families if "montserrat" in f.lower()]
    if mont_matches:
        mont_matches.sort(key=len)
        ui_family = mont_matches[0]

    gaming_matches = [
        f for f in loaded_families if "rajdhani" in f.lower() or "chakra petch" in f.lower()
    ]
    if gaming_matches:
        gaming_matches.sort(key=len)
        gaming_family = gaming_matches[0]

    logger.info("Loaded UI fonts -> body='%s', accent='%s'", ui_family, gaming_family)
    return LoadedFonts(ui_family=ui_family, gaming_family=gaming_family)


def build_palette_pill_style(palette_name: str, ui_family: str) -> str:
    """Vibrant, luminous gradient palette swatch with crisp white active highlight."""
    colors = PALETTES.get(palette_name, [(56, 189, 248), (139, 92, 246)])
    stops_normal = []
    stops_checked = []
    stops_disabled = []
    n = max(1, len(colors) - 1)
    for idx, (r, g, b) in enumerate(colors):
        pos = f"{idx / n:.2f}"
        stops_normal.append(f"stop:{pos} rgba({r},{g},{b},0.56)")
        stops_checked.append(f"stop:{pos} rgba({r},{g},{b},0.78)")
        stops_disabled.append(f"stop:{pos} rgba({r},{g},{b},0.16)")

    grad_norm = ", ".join(stops_normal)
    grad_chk = ", ".join(stops_checked)
    grad_dis = ", ".join(stops_disabled)
    return (
        f"QPushButton#PalettePill {{"
        f"  font-family: '{ui_family}', 'Segoe UI', sans-serif;"
        f"  font-size: 11.5px; font-weight: 700;"
        f"  background: qlineargradient(x1:0, y1:0, x2:1, y2:0, {grad_norm});"
        f"  color: #FFFFFF;"
        f"  border: 1.5px solid rgba(255, 255, 255, 0.16);"
        f"  border-radius: 9px;"
        f"  padding: 0px 8px;"
        f"}}"
        f"QPushButton#PalettePill:hover {{"
        f"  border: 1.5px solid rgba(255, 255, 255, 0.55);"
        f"}}"
        f"QPushButton#PalettePill:checked {{"
        f"  background: qlineargradient(x1:0, y1:0, x2:1, y2:0, {grad_chk});"
        f"  border: 2px solid #FFFFFF;"
        f"  color: #FFFFFF;"
        f"}}"
        f"QPushButton#PalettePill:disabled {{"
        f"  background: qlineargradient(x1:0, y1:0, x2:1, y2:0, {grad_dis});"
        f"  color: rgba(203, 213, 225, 0.48);"
        f"  border: 1.5px solid rgba(255, 255, 255, 0.06);"
        f"}}"
    )


def build_app_stylesheet(fonts: LoadedFonts) -> str:
    """Brighter, vibrant aurora-indigo stylesheet with translucent frosted surfaces."""
    ui = fonts.ui_family
    gm = fonts.gaming_family
    return f"""
QMainWindow {{
    background-color: {BG_WINDOW};
    color: {TEXT_PRIMARY};
    font-family: "{ui}", "Segoe UI", sans-serif;
    font-size: 12px;
}}
QWidget#RootContainer {{
    background: transparent;
    color: {TEXT_PRIMARY};
    font-family: "{ui}", "Segoe UI", sans-serif;
    font-size: 12px;
}}

/* Frosted Translucent Aurora-Indigo Surfaces */
QFrame#SurfacePanel {{
    background-color: rgba(26, 38, 68, 0.86);
    border: 1px solid rgba(148, 180, 240, 0.12);
    border-radius: 15px;
}}
QFrame#OptionsStrip {{
    background-color: rgba(34, 50, 88, 0.78);
    border: 1px solid rgba(148, 180, 240, 0.10);
    border-radius: 10px;
}}

/* Typography */
QLabel#HintText {{
    color: {TEXT_MUTED};
    font-size: 10.5px;
}}
QLabel#SectionLabel {{
    font-family: "{gm}", "{ui}", "Segoe UI", sans-serif;
    font-size: 12px;
    font-weight: 700;
    color: #CBD5E1;
    letter-spacing: 0.9px;
}}
QLabel#MetricValue {{
    font-family: "{gm}", "{ui}", "Segoe UI", sans-serif;
    font-size: 14px;
    font-weight: 700;
    color: {ACCENT_CYAN};
}}
QLabel#StatusTelemetry {{
    background-color: rgba(20, 31, 58, 0.88);
    border: 1px solid rgba(56, 189, 248, 0.22);
    border-radius: 9px;
    padding: 6px 11px;
    color: #7DD3FC;
    font-family: "{gm}", "Consolas", sans-serif;
    font-size: 12px;
    font-weight: 600;
}}
QLabel#OffTitle {{
    font-family: "{gm}", "{ui}", sans-serif;
    font-size: 20px;
    font-weight: 700;
    color: {TEXT_PRIMARY};
}}
QLabel#OffSubtitle {{
    color: {TEXT_SECONDARY};
    font-size: 12.5px;
}}

/* Mode Card Labels */
QFrame#ModeTile {{
    background-color: transparent;
    border: none;
}}
QLabel#ModeTileName {{
    color: {TEXT_PRIMARY};
    font-size: 13px;
    font-weight: 600;
    background: transparent;
}}
QLabel#ModeTileDesc {{
    color: {TEXT_SECONDARY};
    font-size: 10.8px;
    background: transparent;
}}
QPushButton#StarButton {{
    background-color: transparent;
    border: none;
    padding: 0px;
}}

/* Clean Bright Interactive Buttons */
QPushButton {{
    background-color: {BG_ELEVATED};
    color: {TEXT_PRIMARY};
    border: none;
    border-radius: 9px;
    padding: 5px 11px;
    font-weight: 600;
}}
QPushButton:hover {{
    background-color: {BG_TILE_HOVER};
}}
QPushButton#SmallPill {{
    background-color: rgba(34, 50, 88, 0.92);
    color: #CBD5E1;
    border: 1px solid rgba(148, 180, 240, 0.14);
    border-radius: 9px;
    padding: 0px 11px;
    font-size: 11px;
    font-weight: 600;
}}
QPushButton#SmallPill:hover {{
    background-color: #2E4373;
    color: #FFFFFF;
}}
QPushButton#SmallPill:checked {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #3B82F6, stop:1 #06B6D4);
    border: none;
    color: #FFFFFF;
}}
QPushButton#HideAction {{
    background-color: #24355C;
    color: #DCE6F7;
    border: 1px solid rgba(148, 180, 240, 0.14);
    border-radius: 9px;
    padding: 0px 12px;
    font-size: 12px;
    font-weight: 600;
}}
QPushButton#HideAction:hover {{
    background-color: #2F4575;
    color: #FFFFFF;
}}
QPushButton#QuitAction {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 rgba(244, 63, 94, 0.24), stop:1 rgba(239, 68, 68, 0.20));
    color: #FECDD3;
    border: 1px solid rgba(244, 63, 94, 0.28);
    border-radius: 9px;
    padding: 0px 12px;
    font-size: 12px;
    font-weight: 600;
}}
QPushButton#QuitAction:hover {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 rgba(244, 63, 94, 0.50), stop:1 rgba(239, 68, 68, 0.42));
    color: #FFFFFF;
}}
QPushButton#PrimaryAction {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #3B82F6, stop:1 #06B6D4);
    color: #FFFFFF;
    border: none;
    border-radius: 10px;
    padding: 0px 20px;
    font-size: 12.5px;
    font-weight: 600;
}}
QPushButton#PrimaryAction:hover {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #60A5FA, stop:1 #22D3EE);
}}

/* Vibrant Rainbow-Cyan Gradient Slider */
QSlider::groove:horizontal {{
    border: none;
    height: 5px;
    background: #1B2848;
    border-radius: 3px;
}}
QSlider::sub-page:horizontal {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #6366F1, stop:0.5 #3B82F6, stop:1 #22D3EE);
    border-radius: 3px;
}}
QSlider::handle:horizontal {{
    background: #FFFFFF;
    border: 2px solid #22D3EE;
    width: 13px;
    height: 13px;
    margin: -5px 0;
    border-radius: 7px;
}}
QSlider::handle:horizontal:hover {{
    border-color: #A78BFA;
}}
QSlider::handle:horizontal:disabled {{
    background: #64748B;
    border-color: #475569;
}}
QSlider::sub-page:horizontal:disabled {{
    background: #334155;
}}

/* Minimal ScrollArea */
QScrollArea#ModeScroll {{
    background: transparent;
    border: none;
}}
QScrollArea#ModeScroll > QWidget > QWidget {{
    background: transparent;
}}
QScrollBar:vertical {{
    background: transparent;
    width: 5px;
    margin: 2px 0;
}}
QScrollBar::handle:vertical {{
    background: rgba(129, 140, 248, 0.35);
    border-radius: 2px;
    min-height: 28px;
}}
QScrollBar::handle:vertical:hover {{
    background: {ACCENT_CYAN};
}}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical,
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{
    background: none;
    height: 0px;
}}
"""
