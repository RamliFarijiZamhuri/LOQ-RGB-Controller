"""Audio / Music Visualizer plugin — Live Windows stereo audio level visualizer on 24 zones."""

from __future__ import annotations

import math

from core.audio_meter import AudioPeakMeter
from modes.base import VIRTUAL_ZONE_COUNT, BaseMode, RGB, RenderContext, clamp_rgb


class AudioVisualizerMode(BaseMode):
    """Reacts to live Windows system audio (stereo peaks) across all 24 zones."""

    mode_id = "audio_visualizer"
    name = "Music Visualizer"
    description = "Reacts live to system audio output (stereo VU & center pulse)."
    sort_order = 52
    supports_speed = True
    supports_palette = True
    is_animated = True
    bypass_smoothing = True

    def __init__(self, meter: AudioPeakMeter | None = None) -> None:
        self._meter = meter or AudioPeakMeter(flow="render")
        self._env_l: float = 0.0
        self._env_r: float = 0.0
        self._phase: float = 0.0
        self._status: str = "Listening to system audio…"

    def on_activate(self) -> None:
        self._env_l = 0.0
        self._env_r = 0.0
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

        # Fast attack, smooth exponential decay controlled by Speed
        attack = 1.0 - math.exp(-ctx.dt * 28.0)
        decay = 1.0 - math.exp(-ctx.dt * (4.5 + ctx.speed * 4.5))
        self._env_l += (left - self._env_l) * (attack if left > self._env_l else decay)
        self._env_r += (right - self._env_r) * (attack if right > self._env_r else decay)
        self._phase = (self._phase + ctx.dt * (0.05 + master * 0.25)) % 1.0

        half = VIRTUAL_ZONE_COUNT / 2.0  # 12.0
        canvas: list[RGB] = []
        for i in range(VIRTUAL_ZONE_COUNT):
            # Symmetrical stereo bars radiating outward from center (11.5)
            if i < 12:
                dist = (11.0 - i) / (half - 1.0)
                level = self._env_l
            else:
                dist = (i - 12.0) / (half - 1.0)
                level = self._env_r

            # Gentle boost so normal listening volumes fill nicely
            lit = max(0.0, min(1.0, level * 1.35))
            if dist <= lit:
                intensity = 0.55 + 0.45 * (1.0 - dist * 0.4)
            elif dist <= lit + 0.14:
                fall = 1.0 - (dist - lit) / 0.14
                intensity = 0.04 + 0.51 * (fall ** 2.0)
            else:
                intensity = 0.04

            pal_pos = (self._phase + dist * 0.55) % 1.0
            r, g, b = ctx.sample_palette(pal_pos)
            canvas.append(clamp_rgb(r * intensity, g * intensity, b * intensity))

        return canvas
