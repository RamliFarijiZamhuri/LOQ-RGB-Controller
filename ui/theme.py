"""
LOQ RGB Controller v1.1.0 — Minimalist Dark Surface Theme.
Loads local Google Fonts (Montserrat & Rajdhani) via PyInstaller-safe `sys._MEIPASS`
paths with automatic fallback to `Segoe UI`.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass

from PySide6.QtGui import QFontDatabase

from core.palettes import PALETTES
from core.paths import get_resource_path

logger = logging.getLogger(__name__)

# Minimalist Surface Elevation Hierarchy (calm dark slate, zero harsh borders)
BG_WINDOW = "#090D16"
BG_SURFACE = "#101726"
BG_ELEVATED = "#151F33"
BG_TILE = "#151F33"
BG_TILE_HOVER = "#1B2842"
BG_TILE_ACTIVE = "#182A4A"
BG_INSET = "#0C1220"

ACCENT_BLUE = "#2563EB"
ACCENT_BRIGHT = "#3B82F6"
ACCENT_MINT = "#34D399"
TEXT_PRIMARY = "#F1F5F9"
TEXT_SECONDARY = "#8B9BB4"
TEXT_MUTED = "#5A6B86"
STAR_GOLD = "#FBBF24"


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

    # Prefer base "Montserrat" over "Montserrat SemiBold" so weight hierarchy stays crisp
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
    """Clean, low-profile palette swatch with subtle translucent gradient and crisp active ring."""
    colors = PALETTES.get(palette_name, [(37, 99, 235), (52, 211, 153)])
    stops = []
    n = max(1, len(colors) - 1)
    for idx, (r, g, b) in enumerate(colors):
        stops.append(f"stop:{idx / n:.2f} rgba({r},{g},{b},0.30)")
    grad = ", ".join(stops)
    return (
        f"QPushButton#PalettePill {{"
        f"  font-family: '{ui_family}', 'Segoe UI', sans-serif;"
        f"  font-size: 11px; font-weight: 600;"
        f"  background: qlineargradient(x1:0, y1:0, x2:1, y2:0, {grad});"
        f"  color: {TEXT_PRIMARY};"
        f"  border: 1.5px solid rgba(255, 255, 255, 0.06);"
        f"  border-radius: 8px;"
        f"  padding: 0px 8px;"
        f"}}"
        f"QPushButton#PalettePill:hover {{"
        f"  border: 1.5px solid rgba(255, 255, 255, 0.32);"
        f"}}"
        f"QPushButton#PalettePill:checked {{"
        f"  border: 1.5px solid #FFFFFF;"
        f"  color: #FFFFFF;"
        f"}}"
        f"QPushButton#PalettePill:disabled {{"
        f"  background: #131B2C;"
        f"  color: #41506B;"
        f"  border: 1.5px solid transparent;"
        f"}}"
    )


def build_app_stylesheet(fonts: LoadedFonts) -> str:
    """Minimalist dark surface-elevation stylesheet with soft rounding and zero border noise."""
    ui = fonts.ui_family
    gm = fonts.gaming_family
    return f"""
QMainWindow, QWidget#RootContainer {{
    background-color: {BG_WINDOW};
    color: {TEXT_PRIMARY};
    font-family: "{ui}", "Segoe UI", sans-serif;
    font-size: 12px;
}}

/* Minimalist Elevated Surfaces */
QFrame#SurfacePanel {{
    background-color: {BG_SURFACE};
    border: none;
    border-radius: 14px;
}}
QFrame#OptionsStrip {{
    background-color: #131C2E;
    border: none;
    border-radius: 10px;
}}

/* Typography */
QLabel#HintText {{
    color: {TEXT_MUTED};
    font-size: 10.5px;
}}
QLabel#SectionLabel {{
    font-family: "{gm}", "{ui}", "Segoe UI", sans-serif;
    font-size: 11.5px;
    font-weight: 700;
    color: {TEXT_SECONDARY};
    letter-spacing: 0.9px;
}}
QLabel#MetricValue {{
    font-family: "{gm}", "{ui}", "Segoe UI", sans-serif;
    font-size: 13.5px;
    font-weight: 700;
    color: {ACCENT_MINT};
}}
QLabel#StatusTelemetry {{
    background-color: {BG_INSET};
    border: none;
    border-radius: 8px;
    padding: 5px 10px;
    color: #7DD3FC;
    font-family: "{gm}", "Consolas", sans-serif;
    font-size: 11.5px;
    font-weight: 600;
}}
QLabel#OffTitle {{
    font-family: "{gm}", "{ui}", sans-serif;
    font-size: 19px;
    font-weight: 700;
    color: {TEXT_PRIMARY};
}}
QLabel#OffSubtitle {{
    color: {TEXT_SECONDARY};
    font-size: 12px;
}}

/* Mode Card Labels */
QFrame#ModeTile {{
    background-color: transparent;
    border: none;
}}
QLabel#ModeTileName {{
    color: {TEXT_PRIMARY};
    font-size: 12.5px;
    font-weight: 600;
    background: transparent;
}}
QLabel#ModeTileDesc {{
    color: {TEXT_SECONDARY};
    font-size: 10.5px;
    background: transparent;
}}
QPushButton#StarButton {{
    background-color: transparent;
    border: none;
    padding: 0px;
}}

/* Buttons — clean pill & subtle fills */
QPushButton {{
    background-color: {BG_ELEVATED};
    color: {TEXT_PRIMARY};
    border: none;
    border-radius: 8px;
    padding: 5px 11px;
    font-weight: 600;
}}
QPushButton:hover {{
    background-color: {BG_TILE_HOVER};
}}
QPushButton#SmallPill {{
    background-color: {BG_ELEVATED};
    color: {TEXT_SECONDARY};
    border: none;
    border-radius: 8px;
    padding: 0px 10px;
    font-size: 11px;
    font-weight: 600;
}}
QPushButton#SmallPill:hover {{
    background-color: {BG_TILE_HOVER};
    color: {TEXT_PRIMARY};
}}
QPushButton#SmallPill:checked {{
    background-color: {ACCENT_BLUE};
    color: #FFFFFF;
}}
QPushButton#HideAction {{
    background-color: {BG_ELEVATED};
    color: {TEXT_SECONDARY};
    border: none;
    border-radius: 8px;
    padding: 0px 12px;
    font-size: 11.5px;
    font-weight: 600;
}}
QPushButton#HideAction:hover {{
    background-color: {BG_TILE_HOVER};
    color: {TEXT_PRIMARY};
}}
QPushButton#QuitAction {{
    background-color: rgba(239, 68, 68, 0.13);
    color: #FCA5A5;
    border: none;
    border-radius: 8px;
    padding: 0px 12px;
    font-size: 11.5px;
    font-weight: 600;
}}
QPushButton#QuitAction:hover {{
    background-color: rgba(239, 68, 68, 0.28);
    color: #FFFFFF;
}}
QPushButton#PrimaryAction {{
    background-color: {ACCENT_BLUE};
    color: #FFFFFF;
    border: none;
    border-radius: 9px;
    padding: 0px 18px;
    font-size: 12px;
    font-weight: 600;
}}
QPushButton#PrimaryAction:hover {{
    background-color: {ACCENT_BRIGHT};
}}

/* Slim Modern Slider */
QSlider::groove:horizontal {{
    border: none;
    height: 4px;
    background: #1A253B;
    border-radius: 2px;
}}
QSlider::sub-page:horizontal {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {ACCENT_BLUE}, stop:1 {ACCENT_MINT});
    border-radius: 2px;
}}
QSlider::handle:horizontal {{
    background: #FFFFFF;
    border: 2px solid {ACCENT_BLUE};
    width: 12px;
    height: 12px;
    margin: -5px 0;
    border-radius: 7px;
}}
QSlider::handle:horizontal:hover {{
    border-color: {ACCENT_MINT};
}}
QSlider::handle:horizontal:disabled {{
    background: #475569;
    border-color: #334155;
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
    width: 4px;
    margin: 2px 0;
}}
QScrollBar::handle:vertical {{
    background: #233352;
    border-radius: 2px;
    min-height: 24px;
}}
QScrollBar::handle:vertical:hover {{
    background: {ACCENT_BLUE};
}}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical,
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{
    background: none;
    height: 0px;
}}
"""
