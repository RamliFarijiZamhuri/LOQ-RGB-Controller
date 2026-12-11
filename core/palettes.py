"""Curated RGB color palettes and smooth cosine-interpolated sampling."""

from __future__ import annotations

import math
from typing import Sequence

RGB = tuple[int, int, int]

PALETTES: dict[str, list[RGB]] = {
    "Rainbow": [
        (255, 0, 50),
        (255, 115, 0),
        (255, 230, 0),
        (0, 245, 90),
        (0, 215, 255),
        (60, 80, 255),
        (190, 0, 255),
    ],
    "Cyberpunk": [
        (0, 245, 255),    # Electric Cyan
        (0, 120, 255),    # Synth Blue
        (138, 43, 255),   # Ultraviolet
        (255, 0, 175),    # Hot Magenta
        (255, 25, 95),    # Neon Crimson
        (95, 0, 255),     # Electric Indigo
    ],
    "Vaporwave": [
        (255, 105, 180),  # Hot Bubblegum Pink
        (255, 145, 110),  # Sunset Peach
        (185, 103, 255),  # Vapor Lavender
        (1, 205, 254),    # Retro Aqua
        (5, 255, 161),    # Mint Neon
        (130, 80, 255),   # Deep Synth Violet
    ],
    "Pastel": [
        (255, 165, 195),  # Soft Rose
        (255, 210, 155),  # Peach Cream
        (240, 245, 160),  # Butter Yellow
        (155, 245, 200),  # Soft Mint
        (155, 220, 255),  # Baby Sky
        (205, 175, 255),  # Soft Lilac
    ],
}

PALETTE_NAMES: tuple[str, ...] = tuple(PALETTES.keys())


def get_palette(name: str) -> list[RGB]:
    """Return palette color stops by name (defaults to Rainbow)."""
    return PALETTES.get(name, PALETTES["Rainbow"])


def sample_palette(colors: Sequence[RGB], position: float) -> RGB:
    """Smoothly sample a cyclic RGB palette at position in [0.0, 1.0)."""
    if not colors:
        return (255, 255, 255)
    n = len(colors)
    if n == 1:
        return colors[0]
    scaled = (position % 1.0) * n
    idx = int(math.floor(scaled)) % n
    next_idx = (idx + 1) % n
    frac = scaled - math.floor(scaled)
    # Cosine ease for silky, band-free interpolation
    t = 0.5 - 0.5 * math.cos(frac * math.pi)
    c0 = colors[idx]
    c1 = colors[next_idx]
    return (
        int(round(c0[0] + (c1[0] - c0[0]) * t)),
        int(round(c0[1] + (c1[1] - c0[1]) * t)),
        int(round(c0[2] + (c1[2] - c0[2]) * t)),
    )
