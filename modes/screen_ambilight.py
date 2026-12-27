"""
Lightweight Screen Ambilight plugin using `mss` (Windows GDI).
Creates no GPU context, so in Hybrid/Optimus mode it does not wake the dGPU.
In dGPU-only/MUX mode or on external monitors wired to the dGPU, it reads the
active dGPU framebuffer. GDI limitations: primary monitor only, DRM or some
exclusive-fullscreen apps may capture black, and HDR is not tone-mapped.
"""

from __future__ import annotations

import colorsys
import logging
import threading
import time
from typing import Any

import mss

from modes.base import BaseMode, RGB, RenderContext, clamp_rgb

logger = logging.getLogger(__name__)


def _boost_saturation(r: float, g: float, b: float, factor: float) -> RGB:
    """Boost color vibrance so Ambilight pops vividly on backlit RGB LEDs."""
    h, s, v = colorsys.rgb_to_hsv(r / 255.0, g / 255.0, b / 255.0)
    s = min(1.0, s * factor)
    # Lift mid-dark scenes slightly for pleasant ambient legibility
    if v > 0.05:
        v = min(1.0, (v ** 0.85))
    rf, gf, bf = colorsys.hsv_to_rgb(h, s, v)
    return clamp_rgb(rf * 255.0, gf * 255.0, bf * 255.0)


class ScreenAmbilightMode(BaseMode):
    """
    Captures the primary display via `mss` (Windows GDI), splits horizontally into 4
    vertical slices, downscales via coarse strided sampling (~48x27 samples), and
    computes vibrance-weighted dominant RGB colors for Zones 1..4.
    """

    mode_id = "screen_ambilight"
    name = "Screen Ambilight"
    description = "Syncs 4 keyboard zones to 4 vertical screen slices via ultra-lightweight mss."
    sort_order = 45
    supports_speed = True
    supports_palette = False
    is_animated = True

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._last_capture: float = 0.0
        self._zones: list[RGB] = [(0, 0, 0)] * 4
        self._boost_percent: int = 135  # 100..180%
        self._status_text: str = "Initializing lightweight screen capture..."
        self._sct: Any = None
        self._sct_tid: int | None = None

    def _close_sct(self) -> None:
        sct = self._sct
        self._sct = None
        self._sct_tid = None
        if sct is not None:
            close_fn = getattr(sct, "close", None)
            if callable(close_fn):
                try:
                    close_fn()
                except Exception:
                    pass

    def _get_sct(self) -> Any:
        tid = threading.get_ident()
        if self._sct is None or self._sct_tid != tid:
            self._close_sct()
            self._sct = mss.mss()
            self._sct_tid = tid
        return self._sct

    def configure(self, settings: dict[str, Any]) -> None:
        boost = settings.get("ambilight_boost")
        if isinstance(boost, (int, float)):
            with self._lock:
                self._boost_percent = max(100, min(180, int(boost)))

    def on_activate(self) -> None:
        self._last_capture = 0.0
        self._last_error_log = 0.0
        self._consecutive_errors = 0
        with self._lock:
            self._status_text = "Screen Ambilight active"

    def on_deactivate(self) -> None:
        self._close_sct()
        with self._lock:
            self._status_text = "Screen Ambilight paused"

    def get_status_text(self) -> str:
        with self._lock:
            return self._status_text

    def _capture_4_slices(self, boost_factor: float) -> list[RGB]:
        """
        Capture primary monitor via a reused `mss` handle and compute vibrance-weighted
        dominant RGB for 4 vertical strips using strided memoryview sampling.
        """
        t0 = time.perf_counter()
        try:
            sct = self._get_sct()
            # monitors[1] is the primary display; fallback to monitors[0] (all monitors)
            monitor = sct.monitors[1] if len(sct.monitors) > 1 else sct.monitors[0]
            raw_shot = sct.grab(monitor)
        except Exception:
            self._close_sct()
            raise

        width = raw_shot.width
        height = raw_shot.height
        raw = memoryview(raw_shot.raw)  # BGRA 4 bytes/pixel
        if width < 4 or height < 2 or len(raw) < width * height * 4:
            return [(0, 0, 0)] * 4
        row_stride = width * 4

        # Downscale target: ~48 columns (12 per vertical slice) x ~24 rows = ~1,152 pixels
        cols_per_slice = 12
        total_cols = cols_per_slice * 4
        step_x = max(1, width // total_cols)
        step_y = max(1, height // 24)

        # Skip extreme top/bottom 6% (taskbar / window titlebars) for cleaner scene colors
        y_start = min(height - 1, int(height * 0.06))
        y_end = min(height, max(y_start + step_y, int(height * 0.94)))

        slice_w = max(1, width // 4)
        results: list[RGB] = []

        for s in range(4):
            x_start = min(width, s * slice_w)
            x_end = width if s == 3 else min(width, (s + 1) * slice_w)

            r_acc = 0.0
            g_acc = 0.0
            b_acc = 0.0
            w_acc = 0.0

            for y in range(y_start, y_end, step_y):
                row_off = y * row_stride
                for x in range(x_start, x_end, step_x):
                    idx = row_off + x * 4
                    b = raw[idx]
                    g = raw[idx + 1]
                    r = raw[idx + 2]

                    # Vibrance weight: prioritize colorful pixels over dull gray/black letterboxes
                    c_max = r if (r >= g and r >= b) else (g if g >= b else b)
                    c_min = r if (r <= g and r <= b) else (g if g <= b else b)
                    chroma = c_max - c_min
                    weight = 0.25 + (chroma / 255.0) * 1.75 + (c_max / 255.0) * 0.35

                    r_acc += r * weight
                    g_acc += g * weight
                    b_acc += b * weight
                    w_acc += weight

            if w_acc > 0.0:
                avg_r = r_acc / w_acc
                avg_g = g_acc / w_acc
                avg_b = b_acc / w_acc
                results.append(_boost_saturation(avg_r, avg_g, avg_b, boost_factor))
            else:
                results.append((0, 0, 0))

        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        with self._lock:
            self._status_text = (
                f"Ambilight 4-Slice ({width}x{height} → 48x24)  |  "
                f"Sample: {elapsed_ms:.1f} ms"
            )
        return results

    def render(self, ctx: RenderContext) -> list[RGB]:
        # Capture cadence scales gently with Speed slider: ~6 Hz (slow/light) .. ~14 Hz (snappy)
        # Engine's configurable 15–60 FPS exponential smoother interpolates between captures effortlessly.
        capture_hz = 5.5 + ctx.speed * 3.0
        interval = 1.0 / max(4.0, min(15.0, capture_hz))

        now = time.monotonic()
        if (now - self._last_capture) >= interval:
            self._last_capture = now
            with self._lock:
                boost_factor = self._boost_percent / 100.0
            try:
                self._zones = self._capture_4_slices(boost_factor)
                self._consecutive_errors = 0
            except Exception as exc:
                self._consecutive_errors = getattr(self, "_consecutive_errors", 0) + 1
                last_log = getattr(self, "_last_error_log", 0.0)
                if last_log == 0.0 or (now - last_log) >= 30.0:
                    logger.warning("Screen Ambilight capture error: %s", exc)
                    self._last_error_log = now
                with self._lock:
                    self._status_text = f"Capture error: {exc}"

        return list(self._zones)
