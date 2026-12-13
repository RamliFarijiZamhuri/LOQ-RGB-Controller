r"""
Reproducible hardware benchmark & compatibility report tool for Lenovo LOQ 4-Zone RGB Controller.

Measures real USB HID Feature Report throughput, latency (avg/p95/max), idle Hardware Off
keep-alive + wake transition, and `force_reconnect()` recovery on the connected ITE controller.

Usage:
    .\.venv\Scripts\python.exe benchmark_hardware.py
    .\.venv\Scripts\python.exe benchmark_hardware.py --frames 120 --fps 60 --idle-sec 3.6
"""

from __future__ import annotations

import argparse
import math
import platform
import statistics
import subprocess
import sys
import threading
import time
from dataclasses import dataclass
from typing import Any, Sequence

from core.engine import RGBEngine
from core.hid_driver import ITEKeyboardDriver, RGB
from modes.base import BaseMode, RenderContext


@dataclass(frozen=True)
class BenchmarkResult:
    connected: bool
    device_label: str
    system_model: str
    os_version: str
    python_version: str
    target_fps: float
    frames_requested: int
    frames_ok: int
    frames_err: int
    achieved_fps: float
    avg_ms: float
    p95_ms: float
    max_ms: float
    idle_sec: float
    off_ok: bool
    keepalive_ok: bool
    engine_keepalive_count: int
    wake_ok: bool
    wake_ms: float
    reconnect_ok: bool
    post_reconnect_ok: bool
    reconnect_ms: float
    error: str | None = None


class _IdleThenWakeMode(BaseMode):
    """Minimal mode used to test RGBEngine's real idle keep-alive loop and instant wake."""

    mode_id = "_bench_idle_wake"
    display_name = "Benchmark Idle/Wake"
    description = "Internal benchmark mode for RGBEngine idle keep-alive verification."
    uses_virtual_24 = True

    def __init__(self) -> None:
        super().__init__()
        self._awake = False

    def trigger_wake(self) -> None:
        self._awake = True

    def render(self, ctx: RenderContext) -> list[RGB]:
        if self._awake:
            return [(0, 210, 255)] * 24
        return [(0, 0, 0)] * 24


class _SpyDriverProxy:
    """Transparent proxy around a HID driver to observe real RGBEngine keep-alive & wake frames."""

    def __init__(self, driver: Any) -> None:
        self._driver = driver
        self._lock = threading.Lock()
        self.initial_black_event = threading.Event()
        self.initial_black_ok = False
        self.keepalive_ok_count = 0
        self.keepalive_err_count = 0
        self._wake_armed_at: float | None = None
        self.wake_event = threading.Event()
        self.wake_ok = False
        self.wake_ms = 0.0

    def arm_wake(self) -> None:
        with self._lock:
            self._wake_armed_at = time.perf_counter()

    def close(self) -> None:
        # Caller owns the underlying HID driver handle; keep it open for subsequent benchmark stages.
        return None

    def __getattr__(self, name: str) -> Any:
        return getattr(self._driver, name)

    def send_frame(
        self,
        zones: Sequence[RGB],
        brightness_level: int = 4,
        speed: int = 4,
        auto_reconnect: bool = True,
        force: bool = False,
    ) -> bool:
        ok = bool(
            self._driver.send_frame(
                zones,
                brightness_level=brightness_level,
                speed=speed,
                auto_reconnect=auto_reconnect,
                force=force,
            )
        )
        is_all_black = all(r == 0 and g == 0 and b == 0 for r, g, b in zones)
        with self._lock:
            if is_all_black:
                if not self.initial_black_event.is_set():
                    self.initial_black_ok = ok
                    self.initial_black_event.set()
                elif force and self._wake_armed_at is None:
                    if ok:
                        self.keepalive_ok_count += 1
                    else:
                        self.keepalive_err_count += 1
            elif self._wake_armed_at is not None and not self.wake_event.is_set():
                self.wake_ms = (time.perf_counter() - self._wake_armed_at) * 1000.0
                self.wake_ok = ok
                self.wake_event.set()
        return ok


def run_engine_keepalive_check(
    driver: Any,
    target_fps: float = 60.0,
    idle_sec: float = 4.0,
    keepalive_interval_sec: float | None = None,
) -> tuple[bool, bool, int, bool, float]:
    """Run the real RGBEngine background loop to verify idle keep-alive and wake latency."""
    spy = _SpyDriverProxy(driver)
    engine = RGBEngine(spy, target_fps=float(target_fps))
    if keepalive_interval_sec is not None:
        engine._idle_keepalive_sec = max(0.005, float(keepalive_interval_sec))
    engine.set_smoothness(0.0)
    mode = _IdleThenWakeMode()
    engine.register_modes([mode])

    engine.start()
    try:
        engine.set_mode(mode.mode_id)
        spy.initial_black_event.wait(timeout=1.0)
        if idle_sec > 0.0:
            time.sleep(float(idle_sec))
        spy.arm_wake()
        mode.trigger_wake()
        spy.wake_event.wait(timeout=1.5)
    finally:
        engine.stop()

    off_ok = spy.initial_black_ok
    keepalive_count = spy.keepalive_ok_count
    keepalive_ok = keepalive_count >= 1 and spy.keepalive_err_count == 0
    return off_ok, keepalive_ok, keepalive_count, spy.wake_ok, spy.wake_ms


def detect_system_model() -> str:
    """Best-effort laptop model detection on Windows via WMI/PowerShell."""
    if sys.platform != "win32":
        return platform.node() or "Unknown"
    try:
        proc = subprocess.run(
            [
                "powershell.exe",
                "-NoProfile",
                "-Command",
                "(Get-CimInstance Win32_ComputerSystem | Select-Object -ExpandProperty Model)",
            ],
            capture_output=True,
            text=True,
            timeout=4.0,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000),
        )
        model = (proc.stdout or "").strip()
        return model or "Windows PC"
    except Exception:
        return "Windows PC"


def detect_os_version() -> str:
    """Return a concise OS version string including Windows build number."""
    return f"{platform.system()} {platform.release()} (Build {platform.version()})"


def run_benchmark(
    driver: Any,
    frames: int = 120,
    target_fps: float = 60.0,
    idle_sec: float = 4.0,
    engine_keepalive_sec: float | None = None,
    system_model: str | None = None,
    os_version: str | None = None,
) -> BenchmarkResult:
    """Execute reproducible HID throughput, RGBEngine idle keep-alive/wake, and reconnect checks."""
    model = system_model if system_model is not None else detect_system_model()
    os_ver = os_version if os_version is not None else detect_os_version()
    py_ver = platform.python_version()

    if not getattr(driver, "is_connected", False) or getattr(driver, "device_info", None) is None:
        return BenchmarkResult(
            connected=False,
            device_label="None",
            system_model=model,
            os_version=os_ver,
            python_version=py_ver,
            target_fps=float(target_fps),
            frames_requested=int(frames),
            frames_ok=0,
            frames_err=0,
            achieved_fps=0.0,
            avg_ms=0.0,
            p95_ms=0.0,
            max_ms=0.0,
            idle_sec=float(idle_sec),
            off_ok=False,
            keepalive_ok=False,
            engine_keepalive_count=0,
            wake_ok=False,
            wake_ms=0.0,
            reconnect_ok=False,
            post_reconnect_ok=False,
            reconnect_ms=0.0,
            error=getattr(driver, "last_error", None) or "HID device not connected",
        )

    info = driver.device_info
    latencies_ms: list[float] = []
    frames_err = 0
    interval = 1.0 / max(1.0, float(target_fps))
    t_loop_start = time.perf_counter()

    for i in range(int(frames)):
        phase = i * 0.12
        r = int(127 + 127 * math.sin(phase))
        g = int(127 + 127 * math.sin(phase + 2.094))
        b = int(127 + 127 * math.sin(phase + 4.188))
        zones = ((r, g, b), (g, b, r), (b, r, g), (r, b, g))

        t0 = time.perf_counter()
        ok = driver.send_frame(zones, brightness_level=4, speed=4)
        dt_ms = (time.perf_counter() - t0) * 1000.0
        if ok:
            latencies_ms.append(dt_ms)
        else:
            frames_err += 1

        next_t = t_loop_start + (i + 1) * interval
        rem = next_t - time.perf_counter()
        if rem > 0.001:
            time.sleep(rem)

    total_sec = max(1e-6, time.perf_counter() - t_loop_start)
    achieved_fps = len(latencies_ms) / total_sec
    if latencies_ms:
        lat_sorted = sorted(latencies_ms)
        avg_ms = statistics.mean(lat_sorted)
        p95_ms = lat_sorted[int(0.95 * (len(lat_sorted) - 1))]
        max_ms = lat_sorted[-1]
    else:
        avg_ms = p95_ms = max_ms = 0.0

    off_ok, keepalive_ok, engine_keepalive_count, wake_ok, wake_ms = run_engine_keepalive_check(
        driver=driver,
        target_fps=target_fps,
        idle_sec=idle_sec,
        keepalive_interval_sec=engine_keepalive_sec,
    )

    t_rec = time.perf_counter()
    reconnect_ok = bool(driver.force_reconnect())
    post_reconnect_ok = bool(
        driver.send_frame(((0, 220, 140),) * 4, brightness_level=4, speed=4, force=True)
    )
    reconnect_ms = (time.perf_counter() - t_rec) * 1000.0

    return BenchmarkResult(
        connected=True,
        device_label=info.display_label,
        system_model=model,
        os_version=os_ver,
        python_version=py_ver,
        target_fps=float(target_fps),
        frames_requested=int(frames),
        frames_ok=len(latencies_ms),
        frames_err=frames_err,
        achieved_fps=achieved_fps,
        avg_ms=avg_ms,
        p95_ms=p95_ms,
        max_ms=max_ms,
        idle_sec=float(idle_sec),
        off_ok=off_ok,
        keepalive_ok=keepalive_ok,
        engine_keepalive_count=engine_keepalive_count,
        wake_ok=wake_ok,
        wake_ms=wake_ms,
        reconnect_ok=reconnect_ok,
        post_reconnect_ok=post_reconnect_ok,
        reconnect_ms=reconnect_ms,
        error=None if frames_err == 0 else getattr(driver, "last_error", None),
    )


def format_markdown_report(result: BenchmarkResult) -> str:
    """Format a copy-pasteable Markdown hardware report for GitHub Issues / Releases."""
    if not result.connected:
        return (
            "### Hardware Benchmark Report — NOT CONNECTED\n"
            f"- **System:** `{result.system_model}`\n"
            f"- **OS:** `{result.os_version}` | **Python:** `{result.python_version}`\n"
            f"- **Error:** `{result.error or 'Unknown HID error'}`\n"
        )

    return (
        "### Hardware Benchmark Report\n"
        f"- **System:** `{result.system_model}`\n"
        f"- **OS:** `{result.os_version}` | **Python:** `{result.python_version}`\n"
        f"- **HID Controller:** `{result.device_label}`\n"
        f"- **Throughput ({result.target_fps:.0f} FPS target):** "
        f"`{result.frames_ok}/{result.frames_requested}` OK (`{result.frames_err}` errors) | "
        f"achieved `{result.achieved_fps:.1f} FPS` | "
        f"end-to-end `send_frame` latency `avg {result.avg_ms:.2f} ms`, `p95 {result.p95_ms:.2f} ms`, `max {result.max_ms:.2f} ms`\n"
        f"- **RGBEngine Idle Keep-Alive & Wake ({result.idle_sec:.1f}s idle):** "
        f"`off={result.off_ok}`, `keepalive={result.keepalive_ok}` (`{result.engine_keepalive_count}` engine packets), "
        f"`wake={result.wake_ok}` (`{result.wake_ms:.2f} ms`)\n"
        f"- **Force Reconnect:** `reconnect={result.reconnect_ok}`, "
        f"`post_write={result.post_reconnect_ok}` (`{result.reconnect_ms:.2f} ms`)\n"
        "- **Methodology:** `achieved_fps = frames_ok / wall_elapsed_sec` over distinct 4-zone RGB frames; "
        "`send_frame` latency covers 33-byte Feature Report encoding + `hidapi.send_feature_report` + driver pacing; "
        "idle keep-alive & wake runs the real `RGBEngine` background loop against the HID driver.\n"
    )


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Reproducible USB HID hardware benchmark for LOQ 4-Zone RGB Controller."
    )
    parser.add_argument("--frames", type=int, default=120, help="Distinct frames to measure (default: 120).")
    parser.add_argument("--fps", type=float, default=60.0, help="Target refresh rate in FPS (default: 60).")
    parser.add_argument(
        "--idle-sec",
        type=float,
        default=4.0,
        help="Idle duration in seconds for real RGBEngine keep-alive & wake verification (default: 4.0).",
    )
    args = parser.parse_args()

    print("Ensure LOQ-RGB-Controller.exe / Lenovo Vantage RGB are paused to avoid HID contention.\n")
    driver = ITEKeyboardDriver(reconnect_cooldown=0.5, auto_connect=True, min_write_interval=0.014)
    try:
        result = run_benchmark(
            driver=driver,
            frames=max(1, args.frames),
            target_fps=max(10.0, min(60.0, args.fps)),
            idle_sec=max(0.0, args.idle_sec),
        )
        print(format_markdown_report(result))
        ok = (
            result.connected
            and result.frames_err == 0
            and result.off_ok
            and result.keepalive_ok
            and result.wake_ok
            and result.reconnect_ok
            and result.post_reconnect_ok
        )
        return 0 if ok else 1
    finally:
        driver.close()


if __name__ == "__main__":
    raise SystemExit(main())
