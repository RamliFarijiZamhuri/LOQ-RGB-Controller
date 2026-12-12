"""
Thread-safe persistent USB HID driver for Lenovo LOQ / Legion 4-Zone ITE RGB keyboards.

Design guarantees:
- Opens the HID device handle ONCE at initialization (never open/close per frame).
- Serializes all HID I/O with a strict `threading.Lock()` so concurrent reports never collide.
- Enforces driver-level minimum write spacing (synced dynamically to engine FPS, default ~14 ms at 60 FPS)
  and duplicate packet suppression so the ITE MCU is never flooded during rapid hotkey/slider/mode transitions.
- Exact 33-byte Feature Report layout:
    Active (lit):
      byte[0]     = 0xCC (Report ID)
      byte[1]     = 0x16 (RGB Control)
      byte[2]     = 0x01 (Static Mode)
      byte[3]     = speed (1..4, default 4)
      byte[4]     = 0x02 (Locked to Hardware High; 4-level brightness via safe RGB scaling)
      byte[5..16] = 12 RGB bytes (4 zones x 3 channels, scaled 25/50/75/100% & clamped 0..255)
      byte[17..32]= 0x00
    Hardware Off (when turned off OR all 4 scaled zones are (0, 0, 0)):
      byte[0]     = 0xCC
      byte[1]     = 0x16
      byte[2]     = 0x00 (Hardware Effect Off)
      byte[3]     = 0x01
      byte[4]     = 0x00 (Hardware Brightness Off — cuts LED driver cleanly to pitch-black)
      byte[5..32] = 0x00
"""

from __future__ import annotations

import logging
import threading
import time
from dataclasses import dataclass
from typing import Sequence

import hid

logger = logging.getLogger(__name__)

VENDOR_ID = 0x048D
TARGET_USAGE_PAGE = 0xFF89
TARGET_USAGE = 0x00CC
REPORT_LENGTH = 33
REPORT_ID = 0xCC
CMD_RGB_CONTROL = 0x16
MODE_OFF = 0x00
MODE_STATIC = 0x01
HW_BRIGHTNESS_OFF = 0x00
HW_BRIGHTNESS_HIGH = 0x02  # Hardware ITE only accepts 0 (Off), 1 (Low), or 2 (High)

BRIGHTNESS_LEVEL_SCALES: dict[int, float] = {
    1: 0.25,
    2: 0.50,
    3: 0.75,
    4: 1.00,
}

RGB = tuple[int, int, int]
ZoneColors = tuple[RGB, RGB, RGB, RGB]


def clamp_level(value: int, low: int = 1, high: int = 4) -> int:
    """Clamp discrete UI/protocol level safely to [1..4]."""
    return max(low, min(high, int(value)))


def brightness_level_to_scale(level: int) -> float:
    """Map discrete Brightness Level (1..4) to software RGB scale (25%..100%)."""
    return BRIGHTNESS_LEVEL_SCALES[clamp_level(level, 1, 4)]


@dataclass(frozen=True)
class DeviceInfo:
    vendor_id: int
    product_id: int
    product_string: str
    path: bytes

    @property
    def display_label(self) -> str:
        name = self.product_string or "ITE RGB Controller"
        return f"{name} (VID:0x{self.vendor_id:04X} PID:0x{self.product_id:04X})"


class ITEKeyboardDriver:
    """
    Persistent, lock-serialized wrapper around `hidapi` for Lenovo LOQ 4-Zone ITE controllers.
    Auto-detects any VID 0x048D interface with usage_page 0xFF89 and usage 0x00CC.
    """

    def __init__(
        self,
        reconnect_cooldown: float = 0.5,
        auto_connect: bool = True,
        min_write_interval: float = 0.014,
    ) -> None:
        self._io_lock = threading.Lock()
        self._device: hid.device | None = None
        self._device_info: DeviceInfo | None = None
        self._reconnect_cooldown = max(0.5, float(reconnect_cooldown))
        self._min_write_interval = max(0.0, float(min_write_interval))
        self._last_connect_attempt: float = 0.0
        self._last_write_time: float = 0.0
        self._last_packet: bytes | None = None
        self._last_error: str | None = None

        if auto_connect:
            self.connect(force=True)

    @property
    def is_connected(self) -> bool:
        with self._io_lock:
            return self._device is not None

    @property
    def device_info(self) -> DeviceInfo | None:
        with self._io_lock:
            return self._device_info

    @property
    def last_error(self) -> str | None:
        with self._io_lock:
            return self._last_error

    def set_min_write_interval(self, seconds: float) -> None:
        """Adjust minimum inter-write guard dynamically when engine FPS changes."""
        with self._io_lock:
            self._min_write_interval = max(0.005, min(0.25, float(seconds)))

    @staticmethod
    def discover_devices() -> list[DeviceInfo]:
        """Enumerate all matching ITE 4-zone RGB HID interfaces (never hardcodes PID)."""
        matches: list[DeviceInfo] = []
        devices = hid.enumerate(VENDOR_ID, 0)

        for info in devices:
            if (
                info.get("usage_page") == TARGET_USAGE_PAGE
                and info.get("usage") == TARGET_USAGE
                and info.get("path")
            ):
                matches.append(
                    DeviceInfo(
                        vendor_id=int(info.get("vendor_id", VENDOR_ID)),
                        product_id=int(info.get("product_id", 0)),
                        product_string=str(info.get("product_string") or "ITE RGB Controller"),
                        path=bytes(info["path"]),
                    )
                )
        return matches

    @staticmethod
    def build_off_report() -> bytes:
        """
        Build the true 33-byte Hardware Off Feature Report:
        byte[2]=0x00 (Off) and byte[4]=0x00 (Brightness 0) with all RGB = 0x00.
        Completely cuts LED driver output with zero residual glow.
        """
        buf = bytearray(REPORT_LENGTH)
        buf[0] = REPORT_ID
        buf[1] = CMD_RGB_CONTROL
        buf[2] = MODE_OFF
        buf[3] = 0x01
        buf[4] = HW_BRIGHTNESS_OFF
        assert len(buf) == REPORT_LENGTH
        return bytes(buf)

    @staticmethod
    def build_feature_report(
        zones: Sequence[RGB],
        brightness_level: int = 4,
        speed: int = 4,
        power_off: bool = False,
    ) -> bytes:
        """
        Build the exact 33-byte Feature Report for 4 RGB zones.
        - If `power_off=True` or all 4 scaled zones are (0, 0, 0), emits the true
          Hardware Off report (`byte[2]=0x00, byte[4]=0x00`) for complete blackout.
        - Otherwise: `byte[2]=0x01` (Static), `byte[3]=speed (1..4)`, `byte[4]=0x02` (High),
          and RGB scaled by brightness_level (1=25%, 2=50%, 3=75%, 4=100%).
        """
        if len(zones) != 4:
            raise ValueError(f"Expected exactly 4 RGB zones, got {len(zones)}.")

        if power_off:
            return ITEKeyboardDriver.build_off_report()

        safe_speed = clamp_level(speed, 1, 4)
        scale = brightness_level_to_scale(brightness_level)

        scaled_bytes: list[int] = []
        any_lit = False
        for r, g, b in zones:
            sr = max(0, min(255, int(round(r * scale))))
            sg = max(0, min(255, int(round(g * scale))))
            sb = max(0, min(255, int(round(b * scale))))
            if sr or sg or sb:
                any_lit = True
            scaled_bytes.extend((sr, sg, sb))

        if not any_lit:
            return ITEKeyboardDriver.build_off_report()

        buf = bytearray(REPORT_LENGTH)
        buf[0] = REPORT_ID
        buf[1] = CMD_RGB_CONTROL
        buf[2] = MODE_STATIC
        buf[3] = safe_speed
        buf[4] = HW_BRIGHTNESS_HIGH
        buf[5:17] = scaled_bytes

        assert len(buf) == REPORT_LENGTH
        return bytes(buf)

    def _connect_locked(self, force: bool = False) -> bool:
        """Internal connect helper (caller MUST hold `self._io_lock`)."""
        if self._device is not None:
            return True

        now = time.monotonic()
        if not force and (now - self._last_connect_attempt) < self._reconnect_cooldown:
            return False
        self._last_connect_attempt = now

        try:
            candidates = self.discover_devices()
        except Exception as exc:
            self._last_error = f"HID enumeration failed: {exc}"
            logger.error("HID enumeration failed: %s", exc)
            return False

        if not candidates:
            self._last_error = (
                f"Device not found (VID 0x{VENDOR_ID:04X}, "
                f"usage_page 0x{TARGET_USAGE_PAGE:04X}, usage 0x{TARGET_USAGE:04X})"
            )
            return False

        for candidate in candidates:
            dev = hid.device()
            try:
                dev.open_path(candidate.path)
                self._device = dev
                self._device_info = candidate
                self._last_packet = None
                self._last_error = None
                logger.info("Opened persistent HID handle: %s", candidate.display_label)
                return True
            except Exception as exc:
                self._last_error = str(exc)
                try:
                    dev.close()
                except Exception:
                    pass

        return False

    def _disconnect_locked(self) -> None:
        """Internal close helper (caller MUST hold `self._io_lock`)."""
        if self._device is not None:
            try:
                self._device.close()
            except Exception as exc:
                logger.debug("Error closing HID device: %s", exc)
            finally:
                self._device = None
                self._last_packet = None

    def connect(self, force: bool = False) -> bool:
        """Open the persistent HID handle once if not already open."""
        with self._io_lock:
            return self._connect_locked(force=force)

    def disconnect(self) -> None:
        """Close the persistent HID handle safely."""
        with self._io_lock:
            self._disconnect_locked()

    def force_reconnect(self) -> bool:
        """
        Close any stale USB HID handle (e.g. after Windows Sleep/Wake), clear packet cache,
        and immediately attempt fresh enumeration of VID 0x048D (usage_page 0xFF89, usage 0x00CC).
        If the USB bus is not ready yet, subsequent calls automatically retry every 0.5 seconds.
        """
        with self._io_lock:
            self._disconnect_locked()
            self._last_connect_attempt = 0.0
            return self._connect_locked(force=True)

    def _write_packet_locked(self, packet: bytes, auto_reconnect: bool, force: bool = False) -> bool:
        """Send a 33-byte packet with strict minimum inter-write pacing (caller holds `_io_lock`)."""
        if self._device is None:
            if not auto_reconnect or not self._connect_locked(force=False):
                return False

        if not force and self._last_packet == packet:
            return True

        # Guarantee minimum MCU recovery spacing between consecutive Feature Reports
        if self._min_write_interval > 0.0 and self._last_write_time > 0.0:
            elapsed = time.monotonic() - self._last_write_time
            remaining = self._min_write_interval - elapsed
            if remaining > 0.001:
                time.sleep(remaining)

        try:
            assert self._device is not None
            written = self._device.send_feature_report(packet)
            if written < 0:
                raise OSError("HID send_feature_report returned negative length.")
            self._last_write_time = time.monotonic()
            self._last_packet = packet
            self._last_error = None
            return True
        except Exception as exc:
            idle_sec = (
                (time.monotonic() - self._last_write_time)
                if self._last_write_time > 0.0
                else 999.0
            )
            # USB Selective Suspend (D3 -> D0) can fail the first Feature Report after idle.
            # Retry once quickly on the same handle before tearing it down.
            if idle_sec >= 2.0 and self._device is not None:
                time.sleep(0.025)
                try:
                    written = self._device.send_feature_report(packet)
                    if written >= 0:
                        self._last_write_time = time.monotonic()
                        self._last_packet = packet
                        self._last_error = None
                        logger.info("HID write succeeded on fast D3-wake retry.")
                        return True
                except Exception:
                    pass

            logger.warning("HID write failed (%s); closing handle for reconnect.", exc)
            self._last_error = str(exc)
            self._disconnect_locked()

            if auto_reconnect and self._connect_locked(force=(idle_sec >= 2.0)):
                try:
                    assert self._device is not None
                    written = self._device.send_feature_report(packet)
                    if written < 0:
                        raise OSError("HID retry send_feature_report returned negative length.")
                    self._last_write_time = time.monotonic()
                    self._last_packet = packet
                    self._last_error = None
                    return True
                except Exception as retry_exc:
                    logger.warning("HID retry failed: %s", retry_exc)
                    self._last_error = str(retry_exc)
                    self._disconnect_locked()
            return False

    def send_frame(
        self,
        zones: Sequence[RGB],
        brightness_level: int = 4,
        speed: int = 4,
        auto_reconnect: bool = True,
        force: bool = False,
    ) -> bool:
        """Send a 33-byte 4-zone RGB Feature Report over the persistent HID handle."""
        packet = self.build_feature_report(
            zones,
            brightness_level=brightness_level,
            speed=speed,
        )
        with self._io_lock:
            return self._write_packet_locked(packet, auto_reconnect=auto_reconnect, force=force)

    def turn_off(self, auto_reconnect: bool = True) -> bool:
        """Send the true Hardware Off Feature Report (`byte[2]=0x00, byte[4]=0x00`)."""
        packet = self.build_off_report()
        with self._io_lock:
            return self._write_packet_locked(packet, auto_reconnect=auto_reconnect, force=True)

    def close(self) -> None:
        """Close the persistent HID handle on application shutdown."""
        self.disconnect()

    def __enter__(self) -> ITEKeyboardDriver:
        self.connect(force=True)
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        self.close()
