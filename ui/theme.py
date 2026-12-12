"""
LOQ RGB Controller v1.2.0 — Storm Grey Matte Theme (unslop-crafted).
Quiet neutral graphite ramp modeled on the Lenovo LOQ matte anodized chassis so the
real RGB keyboard preview and palette swatches carry the color without chrome clutter.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass

from PySide6.QtGui import QFontDatabase

from core.palettes import PALETTES
from core.paths import get_resource_path

logger = logging.getLogger(__name__)

# Lenovo LOQ Storm Grey Neutral Ramp (calm, readable, zero blue/purple surface tint)
BG_DEEPEST = "#131417"       # Keyboard key-well & recessed control tracks
BG_WINDOW = "#18191D"        # Main window canvas (matte Storm Grey, not pitch black)
BG_SURFACE = "#1F2126"       # Primary panels
BG_TILE = "#26282F"          # Mode cards & secondary controls
BG_TILE_HOVER = "#2E3139"    # Hover step
BG_TILE_ACTIVE = "#30343E"   # Active card surface step

# Quiet hairlines (primary text at 8% and 16% opacity)
BORDER_HAIRLINE = "rgba(238, 240, 244, 0.08)"
BORDER_STRONG = "rgba(238, 240, 244, 0.16)"

# Three text roles from the same neutral ramp
TEXT_PRIMARY = "#EEF0F4"
TEXT_SECONDARY = "#A1A6B2"
TEXT_MUTED = "#787D8A"

# One restrained accent + high-contrast off-white primary fill + muted semantic tones
ACCENT = "#3B82F6"
PRIMARY_FILL = "#ECEEF2"
PRIMARY_INK = "#131417"
SEMANTIC_OK = "#4CC38A"
SEMANTIC_WARN = "#E5A93C"
SEMANTIC_DANGER = "#E5484D"
STAR_ACTIVE = "#E5A93C"


@dataclass(frozen=True)
class LoadedFonts:
    ui_family: str = "Segoe UI"
    mono_family: str = "Consolas"


def load_local_fonts() -> LoadedFonts:
    """
    Load bundled `.ttf` UI fonts from `assets/fonts/` using PyInstaller-safe path resolution.
    Returns interface family (`Montserrat`, fallback `Segoe UI`) and tabular mono family.
    """
    fonts_dir = get_resource_path("assets", "fonts")
    ui_family = "Segoe UI"
    mono_family = "Consolas"

    if fonts_dir.is_dir():
        loaded_families: list[str] = []
        for ttf_path in sorted(fonts_dir.glob("*.ttf")):
            try:
                font_id = QFontDatabase.addApplicationFont(str(ttf_path))
                if font_id >= 0:
                    for fam in QFontDatabase.applicationFontFamilies(font_id):
                        if fam not in loaded_families:
                            loaded_families.append(fam)
            except Exception as exc:
                logger.warning("Error loading font %s: %s", ttf_path.name, exc)

        mont_matches = [f for f in loaded_families if "montserrat" in f.lower()]
        if mont_matches:
            mont_matches.sort(key=len)
            ui_family = mont_matches[0]

    # Pick crisp Windows monospace font for tabular numbers & keycaps
    available_lower = {f.lower(): f for f in QFontDatabase.families()}
    for candidate in ("cascadia mono", "jetbrains mono", "consolas", "courier new"):
        if candidate in available_lower:
            mono_family = available_lower[candidate]
            break

    logger.info("Loaded UI fonts -> ui='%s', mono='%s'", ui_family, mono_family)
    return LoadedFonts(ui_family=ui_family, mono_family=mono_family)


def build_palette_pill_style(palette_name: str, ui_family: str) -> str:
    """
    Color Palette moment: clean neutral button with a crisp horizontal spectrum swatch bar
    representing actual keyboard light colors. High-contrast legible text, zero glow slop.
    """
    colors = PALETTES.get(palette_name, [(59, 130, 246), (76, 195, 138)])
    stops_norm = []
    stops_chk = []
    stops_dis = []
    n = max(1, len(colors) - 1)
    for idx, (r, g, b) in enumerate(colors):
        pos = f"{idx / n:.2f}"
        stops_norm.append(f"stop:{pos} rgba({r},{g},{b},0.34)")
        stops_chk.append(f"stop:{pos} rgba({r},{g},{b},0.56)")
        stops_dis.append(f"stop:{pos} rgba({r},{g},{b},0.10)")

    grad_norm = ", ".join(stops_norm)
    grad_chk = ", ".join(stops_chk)
    grad_dis = ", ".join(stops_dis)
    return (
        f"QPushButton#PalettePill {{"
        f"  font-family: '{ui_family}', 'Segoe UI', sans-serif;"
        f"  font-size: 12px; font-weight: 500;"
        f"  background: qlineargradient(x1:0, y1:0, x2:1, y2:0, {grad_norm});"
        f"  color: {TEXT_PRIMARY};"
        f"  border: 1px solid {BORDER_HAIRLINE};"
        f"  border-radius: 8px;"
        f"  padding: 0px 12px;"
        f"}}"
        f"QPushButton#PalettePill:hover {{"
        f"  border: 1px solid rgba(238, 240, 244, 0.28);"
        f"}}"
        f"QPushButton#PalettePill:checked {{"
        f"  background: qlineargradient(x1:0, y1:0, x2:1, y2:0, {grad_chk});"
        f"  border: 1.5px solid {PRIMARY_FILL};"
        f"  color: #FFFFFF;"
        f"  font-weight: 600;"
        f"}}"
        f"QPushButton#PalettePill:disabled {{"
        f"  background: qlineargradient(x1:0, y1:0, x2:1, y2:0, {grad_dis});"
        f"  color: {TEXT_MUTED};"
        f"  border: 1px solid rgba(238, 240, 244, 0.05);"
        f"}}"
    )


def build_app_stylesheet(fonts: LoadedFonts) -> str:
    """Quiet Storm Grey matte stylesheet: 4px spacing scale, sentence case, hairline depth."""
    ui = fonts.ui_family
    mono = fonts.mono_family
    return f"""
QMainWindow, QWidget#RootContainer {{
    background-color: {BG_WINDOW};
    color: {TEXT_PRIMARY};
    font-family: "{ui}", "Segoe UI", sans-serif;
    font-size: 13px;
}}

/* Matte Storm Grey Panels (depth from surface step + 8% hairline, zero glows) */
QFrame#SurfacePanel {{
    background-color: {BG_SURFACE};
    border: 1px solid {BORDER_HAIRLINE};
    border-radius: 12px;
}}
QFrame#OptionsStrip {{
    background-color: {BG_TILE};
    border: 1px solid {BORDER_HAIRLINE};
    border-radius: 8px;
}}

/* Typography — Sentence case, weights 400-600, size & color hierarchy */
QLabel#SectionLabel {{
    color: {TEXT_SECONDARY};
    font-size: 12px;
    font-weight: 500;
}}
QLabel#MetricValue {{
    font-family: "{mono}", "Consolas", monospace;
    font-size: 12px;
    font-weight: 500;
    color: {TEXT_PRIMARY};
}}
QLabel#HintText {{
    color: {TEXT_MUTED};
    font-size: 12px;
    font-weight: 400;
}}
QLabel#StatusTelemetry {{
    background-color: {BG_DEEPEST};
    border: 1px solid {BORDER_HAIRLINE};
    border-radius: 8px;
    padding: 6px 12px;
    color: {TEXT_SECONDARY};
    font-family: "{mono}", "Consolas", monospace;
    font-size: 12px;
    font-weight: 400;
}}
QLabel#OffTitle {{
    font-size: 18px;
    font-weight: 500;
    color: {TEXT_PRIMARY};
}}
QLabel#OffSubtitle {{
    color: {TEXT_SECONDARY};
    font-size: 13px;
    font-weight: 400;
}}

/* Mode Card Labels */
QFrame#ModeTile {{
    background-color: transparent;
    border: none;
}}
QLabel#ModeTileName {{
    color: {TEXT_PRIMARY};
    font-size: 13px;
    font-weight: 500;
    background: transparent;
}}
QLabel#ModeTileDesc {{
    color: {TEXT_MUTED};
    font-size: 12px;
    font-weight: 400;
    background: transparent;
}}
QPushButton#StarButton {{
    background-color: transparent;
    border: none;
    padding: 0px;
}}

/* Physical Hardware Keycap Signature */
QLabel#Keycap {{
    background-color: {BG_TILE};
    color: {TEXT_SECONDARY};
    border: 1px solid {BORDER_STRONG};
    border-bottom: 2px solid #0E0F12;
    border-radius: 4px;
    padding: 2px 6px;
    font-family: "{mono}", "Consolas", monospace;
    font-size: 11px;
    font-weight: 500;
}}

/* Controls — consistent 8px radius, crisp surface steps, zero multi-hue gradients */
QPushButton {{
    background-color: {BG_TILE};
    color: {TEXT_PRIMARY};
    border: 1px solid {BORDER_HAIRLINE};
    border-radius: 8px;
    padding: 0px 12px;
    font-size: 12px;
    font-weight: 500;
}}
QPushButton:hover {{
    background-color: {BG_TILE_HOVER};
    border: 1px solid {BORDER_STRONG};
}}
QPushButton#SmallPill {{
    background-color: {BG_TILE};
    color: {TEXT_SECONDARY};
    border: 1px solid {BORDER_HAIRLINE};
    border-radius: 8px;
    padding: 0px 12px;
    font-size: 12px;
    font-weight: 500;
}}
QPushButton#SmallPill:hover {{
    background-color: {BG_TILE_HOVER};
    color: {TEXT_PRIMARY};
}}
QPushButton#SmallPill:checked {{
    background-color: {PRIMARY_FILL};
    border: 1px solid {PRIMARY_FILL};
    color: {PRIMARY_INK};
    font-weight: 600;
}}
QPushButton#HideAction {{
    background-color: {BG_TILE};
    color: {TEXT_PRIMARY};
    border: 1px solid {BORDER_HAIRLINE};
    border-radius: 8px;
    padding: 0px 16px;
    font-size: 12px;
    font-weight: 500;
}}
QPushButton#HideAction:hover {{
    background-color: {BG_TILE_HOVER};
    border: 1px solid {BORDER_STRONG};
}}
QPushButton#QuitAction {{
    background-color: rgba(229, 72, 77, 0.12);
    color: #F28B8E;
    border: 1px solid rgba(229, 72, 77, 0.24);
    border-radius: 8px;
    padding: 0px 16px;
    font-size: 12px;
    font-weight: 500;
}}
QPushButton#QuitAction:hover {{
    background-color: rgba(229, 72, 77, 0.22);
    border: 1px solid rgba(229, 72, 77, 0.42);
    color: #FFFFFF;
}}
QPushButton#PrimaryAction {{
    background-color: {PRIMARY_FILL};
    color: {PRIMARY_INK};
    border: none;
    border-radius: 8px;
    padding: 0px 20px;
    font-size: 13px;
    font-weight: 600;
}}
QPushButton#PrimaryAction:hover {{
    background-color: #FFFFFF;
}}

/* Single-Accent Tactile Slider (no rainbow/neon gradient) */
QSlider::groove:horizontal {{
    border: none;
    height: 4px;
    background: {BG_DEEPEST};
    border-radius: 2px;
}}
QSlider::sub-page:horizontal {{
    background: {ACCENT};
    border-radius: 2px;
}}
QSlider::handle:horizontal {{
    background: {PRIMARY_FILL};
    border: 1px solid rgba(19, 20, 23, 0.50);
    width: 14px;
    height: 14px;
    margin: -5px 0;
    border-radius: 7px;
}}
QSlider::handle:horizontal:hover {{
    background: #FFFFFF;
}}
QSlider::handle:horizontal:disabled {{
    background: #525661;
}}
QSlider::sub-page:horizontal:disabled {{
    background: #3A3D46;
}}

/* Quiet ScrollArea & Slim Scrollbar */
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
    margin: 4px 0;
}}
QScrollBar::handle:vertical {{
    background: rgba(238, 240, 244, 0.16);
    border-radius: 2px;
    min-height: 28px;
}}
QScrollBar::handle:vertical:hover {{
    background: rgba(238, 240, 244, 0.32);
}}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical,
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{
    background: none;
    height: 0px;
}}
"""
