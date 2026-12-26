"""Audio / Music Visualizer plugin — Live Windows stereo audio level visualizer on 24 zones."""

from __future__ import annotations

import math
import threading
from typing import Any

from core.audio_meter import AudioPeakMeter
from core.palettes import sample_palette
from modes.base import VIRTUAL_ZONE_COUNT, BaseMode, RGB, RenderContext, clamp_rgb, parse_accent


class AudioVisualizerMode(BaseMode):
    """Reacts to live Windows system audio (stereo peaks) with auto-gain across all 24 zones."""

    mode_id = "audio_visualizer"
    name = "Music Visualizer"
    description = "Reacts live to system audio output (auto-gain stereo VU & beat pulse)."
    sort_order = 52
    supports_speed = True
    supports_palette = True
    is_animated = True
    bypass_smoothing = True

    def __init__(self, meter: AudioPeakMeter | None = None) -> None:
        self._meter = meter or AudioPeakMeter()
        self._lock = threading.Lock()
        self._use_palette: bool = True
        self._accent_color: RGB = (0, 230, 255)
        self._zone_colors: list[RGB] = [
            (0, 212, 255),
            (0, 150, 255),
            (130, 80, 255),
            (255, 40, 180),
        ]
        self._style: str = "center_out"  # "center_out" | "left_right"
        self._env_l: float = 0.0
        self._env_r: float = 0.0
        self._slow_avg: float = 0.0
        self._peak_ref: float = 0.35
        self._phase: float = 0.0
        self._status: str = "Listening to system audio…"

    def configure(self, settings: dict[str, Any]) -> None:
        style = settings.get("audio_style")
        zcols = settings.get("audio_zone_colors")
        with self._lock:
            self._use_palette, self._accent_color = parse_accent(
                self.mode_id, settings, self._use_palette, self._accent_color
            )
            if style in ("center_out", "left_right"):
                self._style = style
            if isinstance(zcols, (list, tuple)) and len(zcols) == 4:
                self._zone_colors = [
                    clamp_rgb(c[0], c[1], c[2]) for c in zcols
                ]

    def on_activate(self) -> None:
        self._env_l = 0.0
        self._env_r = 0.0
        self._slow_avg = 0.0
        self._peak_ref = 0.35
        self._phase = 0.0

    def on_deactivate(self) -> None:
        self._meter.close()

    def get_status_text(self) -> str:
        return self._status

    def render(self, ctx: RenderContext) -> list[RGB]:
        master, left, right = self._meter.read()
        if not self._meter.available:
            self._status = "No active audio output detected"
        else:
            self._status = f"System audio level: {int(master * 100)}%"

        # Rolling auto-gain peak reference: prevents loud songs from clipping at 100%
        # while still letting quiet tracks animate across the whole keyboard.
        loud = max(master, left, right)
        if loud > self._peak_ref:
            self._peak_ref += (loud - self._peak_ref) * (1.0 - math.exp(-ctx.dt * 12.0))
        else:
            decay_ref = 1.0 - math.exp(-ctx.dt * 0.45)
            self._peak_ref = max(0.18, self._peak_ref + (loud - self._peak_ref) * decay_ref)

        norm_l = max(0.0, min(1.0, left / self._peak_ref))
        norm_r = max(0.0, min(1.0, right / self._peak_ref))

        # Slow moving average used to isolate beat transients (keeps center zones dynamic!)
        avg_in = (norm_l + norm_r) * 0.5
        self._slow_avg += (avg_in - self._slow_avg) * (1.0 - math.exp(-ctx.dt * 3.0))
        beat = max(0.0, min(1.0, (avg_in - self._slow_avg * 0.72) * 2.4))

        # Fast attack, snappy decay scaled by Speed
        attack = 1.0 - math.exp(-ctx.dt * 30.0)
        decay = 1.0 - math.exp(-ctx.dt * (5.5 + ctx.speed * 5.0))
        self._env_l += (norm_l - self._env_l) * (attack if norm_l > self._env_l else decay)
        self._env_r += (norm_r - self._env_r) * (attack if norm_r > self._env_r else decay)
        self._phase = (self._phase + ctx.dt * (0.04 + beat * 0.32 + avg_in * 0.10)) % 1.0

        # Non-linear curve (power > 1) keeps the bar dancing across inner & outer zones
        # instead of reaching the edges constantly.
        lit_l = (self._env_l ** 1.85) * 0.70 + beat * 0.12
        lit_r = (self._env_r ** 1.85) * 0.70 + beat * 0.12

        with self._lock:
            use_palette = self._use_palette
            zone_colors = list(self._zone_colors)
            style = self._style

        half = VIRTUAL_ZONE_COUNT / 2.0  # 12.0
        max_idx = float(VIRTUAL_ZONE_COUNT - 1)
        canvas: list[RGB] = []
        for i in range(VIRTUAL_ZONE_COUNT):
            if style == "left_right":
                dist = i / max_idx
                lit = (lit_l + lit_r) * 0.5
            elif i < 12:
                dist = (11.0 - i) / (half - 1.0)
                lit = lit_l
            else:
                dist = (i - 12.0) / (half - 1.0)
                lit = lit_r

            if dist <= lit - 0.10:
                # Filled body stays smooth and steady (no flickering)
                intensity = 0.78
            elif dist <= lit + 0.08:
                # Only the active leading tip reacts softly to the level/beat
                tip_t = 1.0 - max(0.0, (dist - (lit - 0.10)) / 0.18)
                intensity = 0.12 + 0.88 * (tip_t ** 1.35)
            elif dist <= lit + 0.24:
                # Slight spillover dims smoothly instead of blinking
                fall = 1.0 - (dist - (lit + 0.08)) / 0.16
                intensity = 0.03 + 0.09 * (fall ** 2.0)
            else:
                intensity = 0.03

            if use_palette:
                pal_pos = (self._phase + dist * 0.58) % 1.0
                r, g, b = ctx.sample_palette(pal_pos)
            else:
                r, g, b = sample_palette(zone_colors, dist)
            canvas.append(clamp_rgb(r * intensity, g * intensity, b * intensity))

        return canvas
