"""Real-time CPU & RAM system telemetry lighting plugin via psutil."""

from __future__ import annotations

import math
import threading
import time

import psutil

from modes.base import BaseMode, RGB, RenderContext, clamp_rgb, lerp_rgb


def _gradient_sample(stops: list[tuple[float, RGB]], value: float) -> RGB:
    """Interpolate a multi-stop color ramp for value in [0.0, 100.0]."""
    v = max(0.0, min(100.0, float(value)))
    for i in range(len(stops) - 1):
        v0, c0 = stops[i]
        v1, c1 = stops[i + 1]
        if v <= v1:
            span = max(1e-6, v1 - v0)
            return lerp_rgb(c0, c1, (v - v0) / span)
    return stops[-1][1]


# Zones 1-2: CPU Load (Cool Green -> Lime -> Amber -> Crimson)
CPU_STOPS: list[tuple[float, RGB]] = [
    (0.0, (0, 230, 120)),
    (40.0, (130, 245, 20)),
    (70.0, (255, 165, 0)),
    (90.0, (255, 20, 20)),
    (100.0, (255, 0, 50)),
]

# Zones 3-4: RAM Load (Cool Cyan -> Royal Blue -> Violet -> Hot Red-Magenta)
RAM_STOPS: list[tuple[float, RGB]] = [
    (0.0, (0, 220, 255)),
    (50.0, (25, 120, 255)),
    (75.0, (175, 45, 255)),
    (90.0, (255, 20, 120)),
    (100.0, (255, 0, 40)),
]


class SystemMonitorMode(BaseMode):
    """
    Visualizes live CPU (Zones 1-2) and RAM (Zones 3-4) load using psutil.
    Samples telemetry at a low cadence (every 0.6s) and smoothly interpolates at 20 FPS
    so CPU overhead stays minimal.
    """

    mode_id = "system_monitor"
    name = "System Monitor"
    description = "Zones 1-2 track CPU load (Green→Red); Zones 3-4 track RAM load (Cyan→Magenta)."
    sort_order = 50
    supports_speed = True
    supports_palette = False
    is_animated = True

    def __init__(self, poll_interval: float = 0.6) -> None:
        self._poll_interval = max(0.25, float(poll_interval))
        self._last_poll: float = 0.0
        self._target_cpu: float = 0.0
        self._target_ram: float = 0.0
        self._smooth_cpu: float = 0.0
        self._smooth_ram: float = 0.0
        self._pulse_phase: float = 0.0
        self._lock = threading.Lock()
        self._status_text: str = "CPU: --%  |  RAM: --%"

    def on_activate(self) -> None:
        # Prime psutil's non-blocking CPU counter
        try:
            psutil.cpu_percent(interval=None)
            self._target_ram = float(psutil.virtual_memory().percent)
            self._smooth_ram = self._target_ram
        except Exception:
            pass
        # Space the first real CPU delta by >=150ms to avoid noisy ~1ms startup spikes
        self._last_poll = time.monotonic() - self._poll_interval + 0.15
        self._pulse_phase = 0.0

    def get_status_text(self) -> str:
        with self._lock:
            return self._status_text

    def _poll_metrics_if_due(self) -> None:
        now = time.monotonic()
        if (now - self._last_poll) < self._poll_interval:
            return
        self._last_poll = now
        try:
            cpu = float(psutil.cpu_percent(interval=None))
            ram = float(psutil.virtual_memory().percent)
            self._target_cpu = max(0.0, min(100.0, cpu))
            self._target_ram = max(0.0, min(100.0, ram))
            with self._lock:
                self._status_text = (
                    f"CPU (Z1-Z2): {self._target_cpu:4.1f}%   |   "
                    f"RAM (Z3-Z4): {self._target_ram:4.1f}%"
                )
        except Exception:
            pass

    def render(self, ctx: RenderContext) -> list[RGB]:
        self._poll_metrics_if_due()

        # Smooth exponential damping controlled lightly by speed slider
        alpha = min(1.0, ctx.dt * (2.5 + ctx.speed * 1.5))
        self._smooth_cpu += (self._target_cpu - self._smooth_cpu) * alpha
        self._smooth_ram += (self._target_ram - self._smooth_ram) * alpha
        self._pulse_phase = (self._pulse_phase + ctx.dt * 4.0 * max(0.5, ctx.speed)) % (2.0 * math.pi)

        cpu_primary = _gradient_sample(CPU_STOPS, self._smooth_cpu)
        # Zone 2 gives a subtle bar-meter depth for CPU load
        cpu_z2_scale = 0.45 + 0.55 * (self._smooth_cpu / 100.0)
        if self._smooth_cpu >= 85.0:
            alert = 0.65 + 0.35 * math.sin(self._pulse_phase)
            cpu_primary = clamp_rgb(cpu_primary[0] * alert, cpu_primary[1] * alert, cpu_primary[2] * alert)
        cpu_secondary = clamp_rgb(
            cpu_primary[0] * cpu_z2_scale,
            cpu_primary[1] * cpu_z2_scale,
            cpu_primary[2] * cpu_z2_scale,
        )

        ram_primary = _gradient_sample(RAM_STOPS, self._smooth_ram)
        ram_z4_scale = 0.45 + 0.55 * (self._smooth_ram / 100.0)
        if self._smooth_ram >= 88.0:
            alert = 0.65 + 0.35 * math.sin(self._pulse_phase + math.pi * 0.5)
            ram_primary = clamp_rgb(ram_primary[0] * alert, ram_primary[1] * alert, ram_primary[2] * alert)
        ram_secondary = clamp_rgb(
            ram_primary[0] * ram_z4_scale,
            ram_primary[1] * ram_z4_scale,
            ram_primary[2] * ram_z4_scale,
        )

        return [cpu_primary, cpu_secondary, ram_primary, ram_secondary]
