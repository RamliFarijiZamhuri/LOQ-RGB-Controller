"""
Anti-flicker background lighting engine (default 60 FPS / configurable 15–60 FPS) with:
- Discrete Speed (1..4, default 4) and Brightness (1..4, default 4)
- Hardware-safe RGB brightness scaling via `core.hid_driver` (byte[4] locked to 2 High)
- Virtual 24-Zone Canvas automatic 6->1 downsampling to 4 physical zones
- Frame-rate independent exponential smoothing (lerp) with clean true-blackout snap
- Hardware frame-diffing (skips HID writes when per-channel delta < MIN_CHANNEL_DIFF)
- Strict mode thread isolation (stops & joins previous mode loop before switching)
"""

from __future__ import annotations

import logging
import math
import threading
import time
from typing import Callable, Sequence

from core.drivers.base import BaseRGBDriver
from core.hid_driver import (
    DeviceInfo,
    ITEKeyboardDriver,
    RGB,
    ZoneColors,
    brightness_level_to_scale,
    clamp_level,
)
from core.palettes import PALETTES, get_palette
from modes.base import (
    PHYSICAL_ZONE_COUNT,
    VIRTUAL_ZONE_COUNT,
    BaseMode,
    RenderContext,
    clamp_rgb,
)

logger = logging.getLogger(__name__)

DEFAULT_HARDWARE_FPS = 60.0   # Default target refresh rate (~16.7 ms/frame; configurable 15–60 FPS)
MIN_CHANNEL_DIFF = 2          # Skip HID report if max RGB channel delta < 2 (4 at < 30 FPS)
PALETTE_CROSSFADE_SEC = 0.35  # Smooth blend duration when user switches Color Palette
SLEEP_GAP_THRESHOLD_SEC = 1.0 # Tick gap > 1s indicates wake from Windows Sleep/Modern Standby
HID_IDLE_KEEPALIVE_SEC = 3.5  # Prevent Windows USB D3 Selective Suspend while a mode is armed/idle

# Discrete Speed Level (1..4) -> Animation speed multiplier (independent of HID refresh rate)
SPEED_LEVEL_MULTIPLIERS: dict[int, float] = {
    1: 0.45,
    2: 0.90,
    3: 1.40,
    4: 2.00,
}

FrameCallback = Callable[[ZoneColors], None]
VirtualFrameCallback = Callable[[tuple[RGB, ...]], None]
ConnectionCallback = Callable[[bool, DeviceInfo | None, str | None], None]
StatusCallback = Callable[[str], None]


def downsample_24_to_4(virtual_zones: Sequence[RGB]) -> ZoneColors:
    """
    Downsample a 24-zone virtual RGB canvas into 4 physical hardware zones
    by averaging each contiguous group of 6 virtual LEDs.
    """
    if len(virtual_zones) != VIRTUAL_ZONE_COUNT:
        raise ValueError(f"Expected {VIRTUAL_ZONE_COUNT} virtual zones, got {len(virtual_zones)}.")

    physical: list[RGB] = []
    for z in range(PHYSICAL_ZONE_COUNT):
        start = z * 6
        r_sum = 0
        g_sum = 0
        b_sum = 0
        for i in range(start, start + 6):
            r, g, b = virtual_zones[i]
            r_sum += r
            g_sum += g
            b_sum += b
        physical.append(clamp_rgb(r_sum / 6.0, g_sum / 6.0, b_sum / 6.0))
    return (physical[0], physical[1], physical[2], physical[3])


def upsample_4_to_24(physical_zones: Sequence[RGB]) -> tuple[RGB, ...]:
    """Expand 4 physical zones to a 24-zone strip for consistent UI visualization."""
    out: list[RGB] = []
    for rgb in physical_zones[:4]:
        out.extend([rgb] * 6)
    return tuple(out)


def frames_exceed_threshold(
    current: Sequence[RGB],
    previous: Sequence[RGB] | None,
    threshold: int = MIN_CHANNEL_DIFF,
) -> bool:
    """
    Return True if `current` differs from `previous` by at least `threshold`
    on any RGB channel across all active hardware zones (or settles cleanly to pure 0).
    """
    if previous is None or len(current) != len(previous):
        return True
    for c_zone, p_zone in zip(current, previous):
        for ch in range(3):
            c_val = c_zone[ch]
            p_val = p_zone[ch]
            if abs(c_val - p_val) >= threshold:
                return True
            if c_val == 0 and p_val != 0:
                return True
    return False


class RGBEngine:
    """
    Anti-flicker background lighting engine driving BaseMode plugins safely.
    - Uses discrete Speed (1..4, default 4) and Brightness (1..4, default 4).
    - Paces hardware HID writes cleanly at the configured refresh rate (default 60 FPS; 15–60 FPS).
    - Stops and joins the previous mode worker thread cleanly before switching modes.
    """

    def __init__(
        self,
        driver: BaseRGBDriver | ITEKeyboardDriver,
        target_fps: float = DEFAULT_HARDWARE_FPS,
        min_channel_diff: int = MIN_CHANNEL_DIFF,
        idle_keepalive_sec: float = HID_IDLE_KEEPALIVE_SEC,
    ) -> None:
        self._driver = driver
        self._target_fps = max(10.0, min(60.0, float(target_fps)))
        self._frame_interval = 1.0 / self._target_fps
        self._driver.set_min_write_interval(self._frame_interval * 0.85)
        self._min_channel_diff = max(1, int(min_channel_diff))
        self._idle_keepalive_sec = max(0.0, float(idle_keepalive_sec))

        self._lifecycle_lock = threading.Lock()
        self._state_lock = threading.Lock()

        self._running: bool = False
        self._worker_stop_event: threading.Event | None = None
        self._wake_event = threading.Event()
        self._thread: threading.Thread | None = None

        self._modes: dict[str, BaseMode] = {}
        self._active_mode: BaseMode | None = None

        self._brightness_level: int = 4   # 1..4 (25%, 50%, 75%, 100%)
        self._speed_level: int = 4        # 1..4 (default max = 4)
        self._smoothness_percent: int = 55
        self._palette_name: str = "Cyberpunk"
        self._lights_enabled: bool = True

        # Float-space exponential smoothing buffers (unscaled RGB 0..255)
        self._smooth_physical: list[list[float]] = [[0.0, 0.0, 0.0] for _ in range(PHYSICAL_ZONE_COUNT)]
        self._smooth_virtual: list[list[float]] = [[0.0, 0.0, 0.0] for _ in range(VIRTUAL_ZONE_COUNT)]
        self._smooth_initialized: bool = False

        # Hardware anti-flicker tracking (stores final brightness-scaled RGB sent to device)
        self._force_send: bool = True
        self._palette_crossfade_until: float = 0.0
        self._last_sent_zones: tuple[RGB, ...] | None = None
        self._last_sent_speed: int | None = None
        self._last_hw_write_time: float = 0.0

        # UI preview tracking
        self._last_preview_zones: ZoneColors = ((0, 0, 0), (0, 0, 0), (0, 0, 0), (0, 0, 0))
        self._last_virtual_zones: tuple[RGB, ...] = tuple((0, 0, 0) for _ in range(VIRTUAL_ZONE_COUNT))
        self._last_connected_state: bool | None = None
        self._last_notified_error: str | None = None
        self._last_status_text: str = ""

        self._on_frame: FrameCallback | None = None
        self._on_virtual_frame: VirtualFrameCallback | None = None
        self._on_connection_changed: ConnectionCallback | None = None
        self._on_status_changed: StatusCallback | None = None

    def register_modes(self, modes: list[BaseMode]) -> None:
        with self._state_lock:
            self._modes = {m.mode_id: m for m in modes}

    def get_modes(self) -> list[BaseMode]:
        with self._state_lock:
            return list(self._modes.values())

    def get_mode(self, mode_id: str) -> BaseMode | None:
        with self._state_lock:
            return self._modes.get(mode_id)

    @property
    def active_mode(self) -> BaseMode | None:
        with self._state_lock:
            return self._active_mode

    @property
    def is_running(self) -> bool:
        return self._running and self._thread is not None and self._thread.is_alive()

    @property
    def lights_enabled(self) -> bool:
        with self._state_lock:
            return self._lights_enabled

    @property
    def hardware_zone_count(self) -> int:
        return int(getattr(self._driver, "zone_count", PHYSICAL_ZONE_COUNT))

    def set_callbacks(
        self,
        on_frame: FrameCallback | None = None,
        on_connection_changed: ConnectionCallback | None = None,
        on_status_changed: StatusCallback | None = None,
        on_virtual_frame: VirtualFrameCallback | None = None,
    ) -> None:
        with self._state_lock:
            self._on_frame = on_frame
            self._on_virtual_frame = on_virtual_frame
            self._on_connection_changed = on_connection_changed
            self._on_status_changed = on_status_changed

    # -------------------------------------------------------- Thread Lifecycle

    def _stop_worker_locked(self, timeout: float = 3.0) -> None:
        stop_ev = self._worker_stop_event
        if stop_ev is not None:
            stop_ev.set()
        self._wake_event.set()

        thread = self._thread
        if thread is not None and thread.is_alive():
            thread.join(timeout=timeout)
            if thread.is_alive():
                logger.warning("Worker thread '%s' did not stop within %.1fs.", thread.name, timeout)
        self._thread = None
        self._worker_stop_event = None

    def _spawn_worker_locked(self, mode: BaseMode) -> None:
        stop_ev = threading.Event()
        self._worker_stop_event = stop_ev
        self._wake_event.clear()

        thread = threading.Thread(
            target=self._run_mode_loop,
            args=(mode, stop_ev),
            name=f"LOQ-RGB-{mode.mode_id}",
            daemon=False,
        )
        self._thread = thread
        thread.start()

    def set_mode(self, mode_id: str) -> bool:
        """
        Stop & join previous mode thread completely, then activate and start new mode.
        If lights were paused/Off, switching to a mode automatically resumes lights ON.
        """
        with self._lifecycle_lock:
            with self._state_lock:
                next_mode = self._modes.get(mode_id)
                if next_mode is None:
                    logger.warning("Requested unknown mode '%s'.", mode_id)
                    return False

                old_mode = self._active_mode
                was_lights_on = self._lights_enabled
                if old_mode is next_mode and was_lights_on and self.is_running:
                    self._force_send = True
                    if not next_mode.is_animated:
                        self._wake_event.set()
                    return True

            self._stop_worker_locked()

            if old_mode is not None and was_lights_on:
                try:
                    old_mode.on_deactivate()
                except Exception as exc:
                    logger.error("Error deactivating mode '%s': %s", old_mode.mode_id, exc)

            try:
                next_mode.on_activate()
            except Exception as exc:
                logger.error("Error activating mode '%s': %s", next_mode.mode_id, exc)

            with self._state_lock:
                self._lights_enabled = True
                self._active_mode = next_mode
                if next_mode.mode_id == "ripple_type":
                    self._smooth_initialized = False
                # Clear frame-diff cache so the newly selected mode always writes immediately
                self._last_sent_zones = None
                self._last_sent_speed = None
                self._force_send = True
                self._last_status_text = ""

            if self._running:
                self._spawn_worker_locked(next_mode)

            logger.info("Activated mode: %s (%s)", next_mode.name, next_mode.mode_id)
            return True

    def start(self) -> None:
        with self._lifecycle_lock:
            if self._running:
                return
            self._running = True
            self._driver.connect(force=False)
            self._notify_connection(force=True)

            with self._state_lock:
                mode = self._active_mode
                lights_on = self._lights_enabled

            if mode is not None and lights_on:
                self._spawn_worker_locked(mode)
            logger.info(
                "RGBEngine started at %.1f FPS (%.0f ms/frame) | Speed=%d/4, Brightness=%d/4.",
                self._target_fps,
                self._frame_interval * 1000,
                self._speed_level,
                self._brightness_level,
            )

    def stop(self, turn_off: bool = False, timeout: float = 3.0) -> None:
        with self._lifecycle_lock:
            self._running = False
            self._stop_worker_locked(timeout=timeout)

            with self._state_lock:
                active = self._active_mode
                was_lights_on = self._lights_enabled
                self._active_mode = None

            if active is not None and was_lights_on:
                try:
                    active.on_deactivate()
                except Exception as exc:
                    logger.error("Error deactivating mode on shutdown: %s", exc)

            if turn_off and self._driver.is_connected:
                try:
                    if not self._driver.turn_off(auto_reconnect=False):
                        logger.warning(
                            "Failed to turn off LEDs on shutdown: %s",
                            self._driver.last_error or "HID write failed",
                        )
                except Exception as exc:
                    logger.warning("Failed to turn off LEDs on shutdown: %s", exc)

            self._driver.close()
            logger.info("RGBEngine stopped cleanly.")

    # -------------------------------------------------------- Runtime Controls

    @property
    def target_fps(self) -> float:
        with self._state_lock:
            return self._target_fps

    def set_fps(self, fps: float) -> None:
        """Dynamically adjust engine refresh rate (10..60 FPS) and sync driver pacing."""
        clamped = max(10.0, min(60.0, float(fps)))
        interval = 1.0 / clamped
        with self._state_lock:
            self._target_fps = clamped
            self._frame_interval = interval
            # Tighten diff threshold slightly at higher FPS for buttery gradients
            self._min_channel_diff = 2 if clamped >= 30.0 else 4
        self._driver.set_min_write_interval(interval * 0.85)
        logger.info("Refresh rate updated to %.0f FPS (%.1f ms/frame).", clamped, interval * 1000.0)

    def set_brightness(self, level: int) -> None:
        """Set discrete Brightness level 1..4 (25%, 50%, 75%, 100%)."""
        with self._state_lock:
            clamped = clamp_level(level, 1, 4)
            if clamped != self._brightness_level:
                self._brightness_level = clamped
                self._force_send = True
                if self._active_mode is not None and not self._active_mode.is_animated:
                    self._wake_event.set()

    def set_speed(self, level: int) -> None:
        """Set discrete Speed level 1..4 (default 4 = highest animation speed)."""
        with self._state_lock:
            clamped = clamp_level(level, 1, 4)
            if clamped != self._speed_level:
                self._speed_level = clamped
                if self._active_mode is not None and not self._active_mode.is_animated:
                    self._wake_event.set()

    def set_smoothness(self, percent: int) -> None:
        with self._state_lock:
            self._smoothness_percent = max(0, min(100, int(percent)))

    def set_palette(self, palette_name: str) -> None:
        if palette_name not in PALETTES:
            return
        with self._state_lock:
            if palette_name != self._palette_name:
                self._palette_name = palette_name
                self._palette_crossfade_until = time.perf_counter() + PALETTE_CROSSFADE_SEC
                self._force_send = True
                if self._active_mode is not None and not self._active_mode.is_animated:
                    self._wake_event.set()

    def set_lights_enabled(self, enabled: bool) -> None:
        """
        Toggle LEDs ON / OFF cleanly:
        - When OFF: pause the engine worker thread, deactivate the active mode (zero CPU),
          send RGB (0, 0, 0) to hardware, and clear GUI preview.
        - When ON: re-activate the active mode and resume the worker thread.
        """
        want_on = bool(enabled)
        with self._lifecycle_lock:
            with self._state_lock:
                if self._lights_enabled == want_on:
                    return
                self._lights_enabled = want_on
                active = self._active_mode
                on_frame = self._on_frame
                on_virtual = self._on_virtual_frame
                on_status = self._on_status_changed

            if not want_on:
                # Pause engine worker completely and deactivate mode listeners/hooks
                self._stop_worker_locked()
                if active is not None:
                    try:
                        active.on_deactivate()
                    except Exception as exc:
                        logger.error("Error deactivating mode on Off: %s", exc)

                # Send true Hardware Off report (byte[2]=0x00, byte[4]=0x00, RGB=0)
                black_phys: ZoneColors = ((0, 0, 0), (0, 0, 0), (0, 0, 0), (0, 0, 0))
                black_virt = tuple((0, 0, 0) for _ in range(VIRTUAL_ZONE_COUNT))
                turned_off = self._driver.turn_off(auto_reconnect=True)
                self._last_hw_write_time = time.perf_counter()

                if turned_off:
                    status_msg = "LEDs Off (Engine Paused)"
                    logger.info("Engine paused — LEDs turned OFF (0, 0, 0).")
                else:
                    err_detail = self._driver.last_error or "HID write failed"
                    status_msg = f"LEDs Off failed ({err_detail})"
                    logger.warning("Engine paused, but HID Hardware Off failed: %s", err_detail)

                with self._state_lock:
                    hw_black = black_virt if self.hardware_zone_count == VIRTUAL_ZONE_COUNT else black_phys
                    self._last_sent_zones = hw_black if turned_off else None
                    self._last_sent_speed = None
                    self._last_preview_zones = black_phys
                    self._last_virtual_zones = black_virt
                    self._smooth_initialized = False
                    self._last_status_text = status_msg

                self._notify_connection(force=not turned_off)

                if on_frame is not None:
                    try:
                        on_frame(black_phys)
                    except Exception:
                        pass
                if on_virtual is not None:
                    try:
                        on_virtual(black_virt)
                    except Exception:
                        pass
                if on_status is not None:
                    try:
                        on_status(status_msg)
                    except Exception:
                        pass
            else:
                # Resume active mode cleanly
                if active is not None:
                    try:
                        active.on_activate()
                    except Exception as exc:
                        logger.error("Error reactivating mode on Resume: %s", exc)
                    with self._state_lock:
                        self._last_sent_zones = None
                        self._last_sent_speed = None
                        self._force_send = True
                        self._last_status_text = ""
                    if self._running:
                        self._spawn_worker_locked(active)
                logger.info("Engine resumed — LEDs turned ON.")

    def request_refresh(self) -> None:
        with self._state_lock:
            self._force_send = True
            if self._active_mode is not None and not self._active_mode.is_animated:
                self._wake_event.set()

    def trigger_reconnect(self) -> None:
        connected = self._driver.force_reconnect()
        with self._state_lock:
            self._force_send = True
            self._last_sent_zones = None
            self._last_sent_speed = None
            self._wake_event.set()
        self._notify_connection(force=True)
        logger.info("Manual reconnect result: %s", connected)

    def handle_system_resume(self) -> None:
        """
        Called when Windows wakes from Sleep / Modern Standby (WM_POWERBROADCAST).
        Forces HID reconnect, clears frame-diffing cache, and re-applies the current
        lighting state (or re-sends Hardware Off if lights are turned Off).
        """
        with self._lifecycle_lock:
            if not self._running:
                return
            logger.info("System resume detected — reconnecting ITE HID handle & refreshing state.")
            connected = self._driver.force_reconnect()
            with self._state_lock:
                lights_on = self._lights_enabled
                self._last_sent_zones = None
                self._last_sent_speed = None
                self._force_send = True
                self._wake_event.set()

            if not lights_on and connected:
                turned_off = self._driver.turn_off(auto_reconnect=True)
                if turned_off:
                    with self._state_lock:
                        self._last_sent_zones = ((0, 0, 0),) * self.hardware_zone_count
                else:
                    logger.warning(
                        "System resume Hardware Off write failed: %s",
                        self._driver.last_error or "HID write failed",
                    )

            self._notify_connection(force=True)

    # -------------------------------------------------------- Math & Smoothing

    @staticmethod
    def _compute_speed_multiplier(speed_level: int) -> float:
        return SPEED_LEVEL_MULTIPLIERS[clamp_level(speed_level, 1, 4)]

    @staticmethod
    def _compute_smoothing_alpha(dt: float, smoothness_percent: int) -> float:
        if smoothness_percent <= 0:
            return 1.0
        norm = smoothness_percent / 100.0
        tau = 0.015 + (norm ** 1.65) * 0.44
        return 1.0 - math.exp(-max(0.001, dt) / tau)

    def _apply_exponential_smoothing(
        self,
        target_physical: ZoneColors,
        target_virtual: tuple[RGB, ...],
        dt: float,
        smoothness_percent: int,
        snap_immediately: bool = False,
    ) -> tuple[ZoneColors, tuple[RGB, ...], bool]:
        if snap_immediately or not self._smooth_initialized or smoothness_percent <= 0:
            self._smooth_initialized = True
            for i in range(PHYSICAL_ZONE_COUNT):
                self._smooth_physical[i] = [
                    float(target_physical[i][0]),
                    float(target_physical[i][1]),
                    float(target_physical[i][2]),
                ]
            for i in range(VIRTUAL_ZONE_COUNT):
                self._smooth_virtual[i] = [
                    float(target_virtual[i][0]),
                    float(target_virtual[i][1]),
                    float(target_virtual[i][2]),
                ]
            return target_physical, target_virtual, True

        alpha = self._compute_smoothing_alpha(dt, smoothness_percent)
        max_delta = 0.0

        phys_out: list[RGB] = []
        for i in range(PHYSICAL_ZONE_COUNT):
            cur = self._smooth_physical[i]
            tgt = target_physical[i]
            for c in range(3):
                diff = tgt[c] - cur[c]
                if (tgt[c] == 0 and cur[c] < 2.0) or abs(diff) < 0.4:
                    cur[c] = float(tgt[c])
                else:
                    cur[c] += diff * alpha
                    if abs(diff) > max_delta:
                        max_delta = abs(diff)
            phys_out.append(clamp_rgb(cur[0], cur[1], cur[2]))

        virt_out: list[RGB] = []
        for i in range(VIRTUAL_ZONE_COUNT):
            cur = self._smooth_virtual[i]
            tgt = target_virtual[i]
            for c in range(3):
                diff = tgt[c] - cur[c]
                if (tgt[c] == 0 and cur[c] < 2.0) or abs(diff) < 0.4:
                    cur[c] = float(tgt[c])
                else:
                    cur[c] += diff * alpha
            virt_out.append(clamp_rgb(cur[0], cur[1], cur[2]))

        settled = max_delta < 0.4
        return (phys_out[0], phys_out[1], phys_out[2], phys_out[3]), tuple(virt_out), settled

    def _notify_connection(self, force: bool = False) -> None:
        connected = self._driver.is_connected
        err = self._driver.last_error
        if not force and connected == self._last_connected_state and err == self._last_notified_error:
            return
        self._last_connected_state = connected
        self._last_notified_error = err
        cb = self._on_connection_changed
        if cb is not None:
            try:
                cb(connected, self._driver.device_info, err)
            except Exception as exc:
                logger.debug("Connection callback error: %s", exc)

    # -------------------------------------------------------- Mode Worker Loop

    def _run_mode_loop(self, mode: BaseMode, stop_event: threading.Event) -> None:
        mode_start = time.perf_counter()
        prev_time = mode_start
        next_tick = mode_start
        last_render_err_msg: str | None = None
        last_render_err_log_time: float = 0.0
        consecutive_render_errors = 0
        fallback_mode_id: str | None = None
        mode.set_wake_callback(self._wake_event.set)

        while not stop_event.is_set():
            frame_start = time.perf_counter()
            raw_gap = frame_start - prev_time
            dt = max(0.0, min(0.25, raw_gap))
            prev_time = frame_start

            # Sleep/Wake recovery: loop gap > 1 second means the laptop just resumed from Sleep
            woke_from_sleep = raw_gap > SLEEP_GAP_THRESHOLD_SEC
            if woke_from_sleep:
                logger.info(
                    "Wake from Sleep detected (loop gap %.1fs) — forcing HID reconnect & cache reset.",
                    raw_gap,
                )
                self._driver.force_reconnect()
                with self._state_lock:
                    self._last_sent_zones = None
                    self._last_sent_speed = None
                    self._force_send = True
                self._notify_connection(force=True)
                next_tick = time.perf_counter()

            with self._state_lock:
                frame_interval = self._frame_interval
                min_diff = self._min_channel_diff
                brightness_level = self._brightness_level
                speed_level = self._speed_level
                smoothness_pct = self._smoothness_percent
                palette_name = self._palette_name
                lights_on = self._lights_enabled
                force_send = self._force_send
                self._force_send = False
                crossfade_active = frame_start < self._palette_crossfade_until
                on_frame = self._on_frame
                on_virtual = self._on_virtual_frame
                on_status = self._on_status_changed

            brightness_scale = brightness_level_to_scale(brightness_level) if lights_on else 0.0
            speed_percent = speed_level * 25

            ctx = RenderContext(
                dt=dt,
                elapsed=max(0.0, frame_start - mode_start),
                speed=self._compute_speed_multiplier(speed_level),
                speed_percent=speed_percent,
                brightness_scale=brightness_scale,
                smoothness_percent=smoothness_pct,
                palette_name=palette_name,
                palette_colors=get_palette(palette_name),
            )

            render_error_text: str | None = None
            if lights_on:
                try:
                    raw_output = mode.render(ctx)
                    n_zones = len(raw_output)
                    if n_zones == VIRTUAL_ZONE_COUNT:
                        unscaled_virtual = tuple(clamp_rgb(r, g, b) for r, g, b in raw_output)
                        unscaled_physical = downsample_24_to_4(unscaled_virtual)
                    elif n_zones == PHYSICAL_ZONE_COUNT:
                        unscaled_physical = tuple(  # type: ignore[assignment]
                            clamp_rgb(r, g, b) for r, g, b in raw_output
                        )
                        unscaled_virtual = upsample_4_to_24(unscaled_physical)
                    else:
                        raise ValueError(f"Mode render() must return 4 or 24 RGB tuples, got {n_zones}.")
                    if last_render_err_msg is not None:
                        logger.info("Mode '%s' render recovered.", mode.mode_id)
                        last_render_err_msg = None
                    consecutive_render_errors = 0
                except Exception as exc:
                    consecutive_render_errors += 1
                    err_str = f"{type(exc).__name__}: {exc}"
                    now_err = time.perf_counter()
                    if err_str != last_render_err_msg or (now_err - last_render_err_log_time) >= 5.0:
                        logger.error("Mode '%s' render failed: %s", mode.mode_id, err_str)
                        last_render_err_msg = err_str
                        last_render_err_log_time = now_err
                    render_error_text = f"Mode error ({mode.name}): {exc}"
                    unscaled_physical = ((0, 0, 0), (0, 0, 0), (0, 0, 0), (0, 0, 0))
                    unscaled_virtual = tuple((0, 0, 0) for _ in range(VIRTUAL_ZONE_COUNT))
                    if (
                        consecutive_render_errors >= 5
                        and mode.mode_id != "static"
                        and "static" in self._modes
                    ):
                        logger.error(
                            "Mode '%s' failed %d times consecutively; falling back to 'static'.",
                            mode.mode_id,
                            consecutive_render_errors,
                        )
                        fallback_mode_id = "static"
                        if on_status is not None:
                            try:
                                on_status(f"Mode '{mode.name}' disabled after repeated errors — switched to Static")
                            except Exception:
                                pass
                        break
            else:
                unscaled_physical = ((0, 0, 0), (0, 0, 0), (0, 0, 0), (0, 0, 0))
                unscaled_virtual = tuple((0, 0, 0) for _ in range(VIRTUAL_ZONE_COUNT))

            if render_error_text is not None:
                status_text = render_error_text
            else:
                try:
                    status_text = mode.get_status_text()
                except Exception as exc:
                    logger.debug("Mode '%s' get_status_text failed: %s", mode.mode_id, exc)
                    status_text = ""
            if status_text != self._last_status_text:
                self._last_status_text = status_text
                if on_status is not None:
                    try:
                        on_status(status_text)
                    except Exception:
                        pass

            effective_smoothness = (
                max(smoothness_pct, 55) if (mode.is_animated and crossfade_active) else smoothness_pct
            )
            smoothed_unscaled_phys, smoothed_unscaled_virt, settled = self._apply_exponential_smoothing(
                unscaled_physical,
                unscaled_virtual,
                dt=dt,
                smoothness_percent=effective_smoothness,
                snap_immediately=(not mode.is_animated or not lights_on or mode.bypass_smoothing),
            )

            # Compute brightness-scaled preview & diff target (matches hid_driver's RGB scaling)
            scaled_physical: ZoneColors = tuple(  # type: ignore[assignment]
                clamp_rgb(r * brightness_scale, g * brightness_scale, b * brightness_scale)
                for r, g, b in smoothed_unscaled_phys
            )
            scaled_virtual = tuple(
                clamp_rgb(r * brightness_scale, g * brightness_scale, b * brightness_scale)
                for r, g, b in smoothed_unscaled_virt
            )

            if on_frame is not None and (force_send or scaled_physical != self._last_preview_zones):
                self._last_preview_zones = scaled_physical
                try:
                    on_frame(scaled_physical)
                except Exception as exc:
                    logger.debug("Frame callback error: %s", exc)

            if on_virtual is not None and (force_send or scaled_virtual != self._last_virtual_zones):
                self._last_virtual_zones = scaled_virtual
                try:
                    on_virtual(scaled_virtual)
                except Exception as exc:
                    logger.debug("Virtual frame callback error: %s", exc)

            # Anti-flicker Frame-Diffing & Hardware Pacing Gate (4-Zone or native 24-Zone)
            is_24_zone = self.hardware_zone_count == VIRTUAL_ZONE_COUNT
            scaled_hw_target: tuple[RGB, ...] = scaled_virtual if is_24_zone else scaled_physical
            unscaled_hw_target: tuple[RGB, ...] = (
                smoothed_unscaled_virt if is_24_zone else smoothed_unscaled_phys
            )
            diff_threshold = 1 if (not mode.is_animated) else min_diff
            color_changed = frames_exceed_threshold(
                scaled_hw_target,
                self._last_sent_zones,
                threshold=diff_threshold,
            )
            was_connected = self._driver.is_connected
            now_check = time.perf_counter()
            keepalive_due = (
                lights_on
                and was_connected
                and self._idle_keepalive_sec > 0.0
                and self._last_hw_write_time > 0.0
                and (now_check - self._last_hw_write_time) >= self._idle_keepalive_sec
            )

            should_send = (
                (not was_connected)
                or color_changed
                or keepalive_due
                or force_send
            )

            is_all_black = all(z == (0, 0, 0) for z in scaled_hw_target)
            if should_send and not stop_event.is_set():
                now = time.perf_counter()
                # Always allow final transition to true pitch-black Hardware Off without skipping
                pacing_ready = (
                    self._last_hw_write_time == 0.0
                    or (now - self._last_hw_write_time) >= (frame_interval * 0.85)
                    or (is_all_black and self._last_sent_zones != scaled_hw_target)
                )
                if pacing_ready:
                    hw_zone_len = VIRTUAL_ZONE_COUNT if is_24_zone else PHYSICAL_ZONE_COUNT
                    zones_for_driver = unscaled_hw_target if lights_on else ((0, 0, 0),) * hw_zone_len
                    sent = self._driver.send_frame(
                        zones_for_driver,
                        brightness_level=brightness_level,
                        speed=speed_level,
                        auto_reconnect=True,
                        force=(keepalive_due or force_send),
                    )
                    self._last_hw_write_time = time.perf_counter()
                    if sent:
                        self._last_sent_zones = scaled_hw_target
                        self._last_sent_speed = speed_level
                    else:
                        self._last_sent_zones = None
                        self._last_sent_speed = None
                else:
                    if not mode.is_animated:
                        with self._state_lock:
                            self._force_send = True

            self._notify_connection(force=False)

            mode_idle = (not mode.is_animated) or mode.is_idle()
            if mode_idle and settled and self._driver.is_connected and not self._force_send:
                # Adaptive sleep: ~4-5 Hz while static or reactive idle; wakes <1ms on keypress/config
                idle_timeout = 0.25 if not mode.is_animated else 0.20
                if self._wake_event.wait(timeout=idle_timeout):
                    self._wake_event.clear()
                next_tick = time.perf_counter()
            else:
                next_tick += frame_interval
                now = time.perf_counter()
                if next_tick < now:
                    next_tick = now + frame_interval
                sleep_for = max(0.002, next_tick - now)
                if stop_event.wait(timeout=sleep_for):
                    break

        mode.set_wake_callback(None)
        if fallback_mode_id is not None and not stop_event.is_set():
            threading.Thread(
                target=self.set_mode,
                args=(fallback_mode_id,),
                name="LOQ-ModeFallback",
                daemon=True,
            ).start()
