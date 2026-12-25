"""Quantum Ripple plugin — Harmonic interference ripples bouncing across the 24-zone canvas."""

from __future__ import annotations

import math

from modes.base import VIRTUAL_ZONE_COUNT, BaseMode, RGB, RenderContext, clamp_rgb


class QuantumRippleMode(BaseMode):
    """Two harmonic wave packets interfere and bounce softly across all 24 zones."""

    mode_id = "quantum_ripple"
    name = "Quantum Ripple"
    description = "Interference ripples with smooth energy bounce across all zones."
    sort_order = 125
    supports_speed = True
    supports_palette = True
    is_animated = True

    def __init__(self) -> None:
        self._phase: float = 0.0

    def on_activate(self) -> None:
        self._phase = 0.0

    def render(self, ctx: RenderContext) -> list[RGB]:
        self._phase += ctx.dt * (0.65 + ctx.speed * 0.65)
        t = self._phase
        max_idx = float(VIRTUAL_ZONE_COUNT - 1)

        # Two oscillators moving at coprime speeds create evolving quantum interference
        s1 = (0.5 + 0.5 * math.sin(t * 0.92)) * max_idx
        s2 = (0.5 + 0.5 * math.sin(t * 1.41 + 1.9)) * max_idx

        canvas: list[RGB] = []
        for i in range(VIRTUAL_ZONE_COUNT):
            d1 = abs(i - s1)
            d2 = abs(i - s2)
            # Superposition of decaying cosine wave packets
            w1 = math.cos(d1 * 0.95 - t * 3.8) * math.exp(-d1 * 0.14)
            w2 = math.cos(d2 * 1.05 - t * 4.4) * math.exp(-d2 * 0.14)
            amp = (w1 + w2) * 0.5
            # Map constructive peaks to bright luminous crests, subtle troughs
            intensity = 0.10 + 0.90 * (max(0.0, (amp + 0.35) / 1.35) ** 1.45)

            pal_pos = ((i / max_idx) * 0.45 + t * 0.10 + amp * 0.12) % 1.0
            r, g, b = ctx.sample_palette(pal_pos)
            canvas.append(clamp_rgb(r * intensity, g * intensity, b * intensity))

        return canvas
