"""Mic Reactive plugin — Pulses across all 24 zones following live microphone volume."""

from __future__ import annotations

import math
import threading
from typing import Any

from core.audio_meter import AudioPeakMeter
from modes.base import VIRTUAL_ZONE_COUNT, BaseMode, RGB, RenderContext, clamp_rgb


class MicReactiveMode(BaseMode):
    """Reacts live to your microphone input level on the 24-zone virtual canvas."""

    mode_id = "mic_reactive"
    name = "Mic Reactive"
    description = "Pulses smoothly from center in sync with your microphone."
    sort_order = 54
    supports_speed = True
    supports_palette = True
    is_animated = True
    bypass_smoothing = True

    def __init__(self, meter: AudioPeakMeter | None = None) -> None:
        self._meter = meter or AudioPeakMeter(flow="capture")
        self._lock = threading.Lock()
        self._use_palette: bool = True
        self._accent_color: RGB = (0, 255, 160)
        self._style: str = "center_out"  # "center_out" | "left_right"
        self._env: float = 0.0
        self._phase: float = 0.0
        self._status: str = "Listening to microphone…"

    def configure(self, settings: dict[str, Any]) -> None:
        aup = settings.get("accent_use_palette")
        ac = settings.get("accent_colors")
        style = settings.get("mic_style")
        with self._lock:
            if isinstance(aup, dict) and self.mode_id in aup:
                self._use_palette = bool(aup[self.mode_id])
            if isinstance(ac, dict):
                col = ac.get(self.mode_id)
                if isinstance(col, (list, tuple)) and len(col) == 3:
                    self._accent_color = clamp_rgb(col[0], col[1], col[2])
            if style in ("center_out", "left_right"):
                self._style = style

    def on_activate(self) -> None:
        self._env = 0.0
        self._phase = 0.0

    def on_deactivate(self) -> None:
        self._meter.close()

    def get_status_text(self) -> str:
        return self._status

    def render(self, ctx: RenderContext) -> list[RGB]:
        master, _l, _r = self._meter.read()
        if not self._meter.available:
            self._status = "No active microphone detected"
        else:
            self._status = f"Mic input level: {int(master * 100)}%"

        # Low noise gate so quiet room stays dark, paired with higher gain +
        # perceptual curve so normal speaking volume lights up the keyboard easily.
        if master < 0.012:
            gated = 0.0
        else:
            boosted = (master - 0.012) * 3.8
            gated = min(1.0, boosted ** 0.72)
        attack = 1.0 - math.exp(-ctx.dt * 28.0)
        decay = 1.0 - math.exp(-ctx.dt * (4.5 + ctx.speed * 4.0))
        self._env += (gated - self._env) * (attack if gated > self._env else decay)
        self._phase = (self._phase + ctx.dt * (0.04 + self._env * 0.30)) % 1.0

        with self._lock:
            use_palette = self._use_palette
            accent = self._accent_color
            style = self._style

        center = (VIRTUAL_ZONE_COUNT - 1) / 2.0
        max_idx = float(VIRTUAL_ZONE_COUNT - 1)
        canvas: list[RGB] = []
        lit = self._env
        for i in range(VIRTUAL_ZONE_COUNT):
            dist = (i / max_idx) if style == "left_right" else (abs(i - center) / center)
            if lit <= 0.01:
                intensity = 0.03
            elif dist <= lit - 0.10:
                intensity = 0.78
            elif dist <= lit + 0.08:
                tip_t = 1.0 - max(0.0, (dist - (lit - 0.10)) / 0.18)
                intensity = 0.12 + 0.88 * (tip_t ** 1.35)
            elif dist <= lit + 0.24:
                fall = 1.0 - (dist - (lit + 0.08)) / 0.16
                intensity = 0.03 + 0.09 * (fall ** 2.0)
            else:
                intensity = 0.03

            if use_palette:
                pal_pos = (self._phase + dist * 0.45) % 1.0
                r, g, b = ctx.sample_palette(pal_pos)
            else:
                r, g, b = accent
            canvas.append(clamp_rgb(r * intensity, g * intensity, b * intensity))

        return canvas
