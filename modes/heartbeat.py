"""Heartbeat plugin — Organic double-pulse (lub-dub) rhythm across the 24-zone canvas."""

from __future__ import annotations

import math

from modes.base import VIRTUAL_ZONE_COUNT, BaseMode, RGB, RenderContext, clamp_rgb


class HeartbeatMode(BaseMode):
    """Smooth double-pulse heartbeat radiating from the center using the active palette."""

    mode_id = "heartbeat"
    name = "Heartbeat"
    description = "Rhythmic double-pulse heartbeat glowing in your active palette."
    sort_order = 85
    supports_speed = True
    supports_palette = True
    is_animated = True

    def __init__(self) -> None:
        self._phase = 0.0
        self._palette_offset = 0.0

    def on_activate(self) -> None:
        self._phase = 0.0
        self._palette_offset = 0.0

    def render(self, ctx: RenderContext) -> list[RGB]:
        # Beat rate ~55..110 BPM scaled smoothly by speed level (1..4)
        beats_per_sec = 0.72 + ctx.speed * 0.42
        prev_phase = self._phase
        self._phase = (self._phase + ctx.dt * beats_per_sec) % 1.0
        if self._phase < prev_phase:
            self._palette_offset = (self._palette_offset + 0.12) % 1.0

        center = (VIRTUAL_ZONE_COUNT - 1) / 2.0
        canvas: list[RGB] = []

        for i in range(VIRTUAL_ZONE_COUNT):
            dist_norm = abs(i - center) / center  # 0.0 at center -> 1.0 at edges
            # Slight outward phase delay makes the beat radiate softly from center to edges
            local_p = (self._phase - dist_norm * 0.065) % 1.0

            # Authentic double-pulse ("lub-dub") gaussian envelope
            lub = math.exp(-((local_p - 0.14) / 0.048) ** 2)
            dub = 0.78 * math.exp(-((local_p - 0.30) / 0.060) ** 2)
            pulse = min(1.0, lub + dub)

            # Calm resting baseline so keyboard never feels harshly cut off
            intensity = 0.10 + 0.90 * pulse * (1.0 - 0.18 * dist_norm)

            pal_pos = (self._palette_offset + dist_norm * 0.28) % 1.0
            pr, pg, pb = ctx.sample_palette(pal_pos)
            canvas.append(clamp_rgb(pr * intensity, pg * intensity, pb * intensity))

        return canvas
