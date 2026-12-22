"""
Thread-safe persistent USB-IF HID LampArray driver for Lenovo LOQ Gen 10/11 24-Zone RGB keyboards.

Protocol (verified against USB-IF HID Lighting & Illumination Page 0x0059 and LOQ 15IRX10):
- Target interface: VID 0x048D, Usage Page 0x0059, Usage 0x0001 (65-byte Feature Reports: 1B Report ID + 64B payload).
- Control Report (Report ID 0x06):
    [0x06, 0x00] -> Take host control (disable firmware autonomous mode).
- Range Update Report (Report ID 0x05) — 1 packet for solid color or Turn Off:
    [0x05, 0x01, start_lo, start_hi, end_lo, end_hi, R, G, B, 0x01, 0x00... (65 bytes)]
- Multi Update Report (Report ID 0x04) — 3 packets x 8 zones for independent 24-zone frames:
    [0x04, 0x08, commit_flag, (zone_id, 0x00) x 8, (R, G, B, 0x01) x 8, 0x00... (65 bytes)]
    commit_flag = 0x00 for zones 0..7 and 8..15; 0x01 for zones 16..23.
"""

from __future__ import annotations

import logging
import threading
import time
from typing import Sequence

import hid

from core.drivers.base import (
    BaseRGBDriver,
    DeviceInfo,
    RGB,
    VENDOR_ID,
    brightness_level_to_scale,
)

logger = logging.getLogger(__name__)

LAMP_ARRAY_USAGE_PAGE = 0x0059
LAMP_ARRAY_USAGE = 0x0001
LAMP_ARRAY_ZONE_COUNT = 24
LAMP_ARRAY_PACKET_SIZE = 65  # 1-byte Report ID + 64-byte HID payload

REPORT_ID_MULTI_UPDATE = 0x04
REPORT_ID_RANGE_UPDATE = 0x05
REPORT_ID_CONTROL = 0x06

DYNAMIC_LIGHTING_HINT = (
    "24-Zone LampArray detected — disable Windows Dynamic Lighting in Settings to connect"
)


class LampArray24ZoneDriver(BaseRGBDriver):
    """
    Persistent, lock-serialized USB-IF HID LampArray driver for 24-Zone Lenovo LOQ keyboards.
    Auto-detects any VID 0x048D interface with Usage Page 0x0059 and Usage 0x0001 (never hardcodes PID).
    """

    def __init__(
        self,
        reconnect_cooldown: float = 0.5,
        auto_connect: bool = True,
        min_write_interval: float = 0.016,
    ) -> None:
        self._io_lock = threading.Lock()
        self._device: hid.device | None = None
        self._device_info: DeviceInfo | None = None
        self._reconnect_cooldown = max(0.5, float(reconnect_cooldown))
        self._min_write_interval = max(0.0, float(min_write_interval))
        self._last_connect_attempt: float = 0.0
        self._last_write_time: float = 0.0
        self._last_packets: tuple[bytes, ...] | None = None
        self._last_error: str | None = None

        if auto_connect:
            self.connect(force=True)

    @property
    def zone_count(self) -> int:
        return LAMP_ARRAY_ZONE_COUNT

    @property
    def driver_name(self) -> str:
        return "LampArray 24-Zone"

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
        with self._io_lock:
            self._min_write_interval = max(0.005, min(0.25, float(seconds)))

    @staticmethod
    def discover_devices() -> list[DeviceInfo]:
        """Enumerate all matching ITE 24-zone LampArray HID interfaces (never hardcodes PID)."""
        matches: list[DeviceInfo] = []
        devices = hid.enumerate(VENDOR_ID, 0)
        for info in devices:
            if (
                info.get("usage_page") == LAMP_ARRAY_USAGE_PAGE
                and info.get("usage") == LAMP_ARRAY_USAGE
                and info.get("path")
            ):
                matches.append(
                    DeviceInfo(
                        vendor_id=int(info.get("vendor_id", VENDOR_ID)),
                        product_id=int(info.get("product_id", 0)),
                        product_string=str(info.get("product_string") or "ITE 24-Zone LampArray"),
                        path=bytes(info["path"]),
                    )
                )
        return matches

    @staticmethod
    def build_control_report(autonomous: bool = False) -> bytes:
        """Build 2-byte LampArrayControlReport (0x06): 0x00 = host control, 0x01 = autonomous."""
        return bytes((REPORT_ID_CONTROL, 0x01 if autonomous else 0x00))

    @staticmethod
    def build_range_report(
        start_zone: int,
        end_zone: int,
        rgb: RGB,
        brightness_level: int = 4,
    ) -> bytes:
        """Build 65-byte LampRangeUpdateReport (0x05) for a contiguous zone range."""
        if not (0 <= start_zone <= end_zone < LAMP_ARRAY_ZONE_COUNT):
            raise ValueError(f"Invalid zone range: {start_zone}..{end_zone}")

        scale = brightness_level_to_scale(brightness_level)
        r = max(0, min(255, int(round(rgb[0] * scale))))
        g = max(0, min(255, int(round(rgb[1] * scale))))
        b = max(0, min(255, int(round(rgb[2] * scale))))

        buf = bytearray(LAMP_ARRAY_PACKET_SIZE)
        buf[0] = REPORT_ID_RANGE_UPDATE
        buf[1] = 0x01  # LampUpdateFlags: LampUpdateComplete
        buf[2] = start_zone & 0xFF
        buf[3] = (start_zone >> 8) & 0xFF
        buf[4] = end_zone & 0xFF
        buf[5] = (end_zone >> 8) & 0xFF
        buf[6] = r
        buf[7] = g
        buf[8] = b
        buf[9] = 0x01  # Intensity channel (active)
        return bytes(buf)

    @staticmethod
    def build_off_report() -> bytes:
        """Build 65-byte Range Update setting all 24 zones to (0, 0, 0)."""
        return LampArray24ZoneDriver.build_range_report(
            0, LAMP_ARRAY_ZONE_COUNT - 1, (0, 0, 0), brightness_level=4
        )

    @staticmethod
    def build_multi_reports(
        zones: Sequence[RGB],
        brightness_level: int = 4,
    ) -> tuple[bytes, bytes, bytes]:
        """Build 3 x 65-byte LampMultiUpdateReport (0x04) packets covering zones 0..23."""
        if len(zones) != LAMP_ARRAY_ZONE_COUNT:
            raise ValueError(f"Expected {LAMP_ARRAY_ZONE_COUNT} RGB zones, got {len(zones)}.")

        scale = brightness_level_to_scale(brightness_level)
        scaled: list[RGB] = [
            (
                max(0, min(255, int(round(r * scale)))),
                max(0, min(255, int(round(g * scale)))),
                max(0, min(255, int(round(b * scale)))),
            )
            for r, g, b in zones
        ]

        packets: list[bytes] = []
        for chunk_idx, zone_start in enumerate((0, 8, 16)):
            buf = bytearray(LAMP_ARRAY_PACKET_SIZE)
            buf[0] = REPORT_ID_MULTI_UPDATE
            buf[1] = 0x08  # LampCount = 8
            buf[2] = 0x01 if chunk_idx == 2 else 0x00  # Commit on 3rd packet
            for i in range(8):
                buf[3 + i * 2] = zone_start + i
                buf[4 + i * 2] = 0x00
            for i in range(8):
                r, g, b = scaled[zone_start + i]
                off = 19 + i * 4
                buf[off] = r
                buf[off + 1] = g
                buf[off + 2] = b
                buf[off + 3] = 0x01
            packets.append(bytes(buf))

        return (packets[0], packets[1], packets[2])

    @staticmethod
    def build_frame_packets(
        zones: Sequence[RGB],
        brightness_level: int = 4,
    ) -> tuple[bytes, ...]:
        """Use 1 fast Range report (0x05) when all 24 zones share one color, else 3 Multi reports."""
        if len(zones) != LAMP_ARRAY_ZONE_COUNT:
            raise ValueError(f"Expected {LAMP_ARRAY_ZONE_COUNT} RGB zones, got {len(zones)}.")
        first = zones[0]
        if all(z == first for z in zones):
            return (
                LampArray24ZoneDriver.build_range_report(
                    0, LAMP_ARRAY_ZONE_COUNT - 1, first, brightness_level=brightness_level
                ),
            )
        return LampArray24ZoneDriver.build_multi_reports(zones, brightness_level=brightness_level)

    def _connect_locked(self, force: bool = False) -> bool:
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
            logger.error("LampArray HID enumeration failed: %s", exc)
            return False

        if not candidates:
            self._last_error = (
                f"Device not found (VID 0x{VENDOR_ID:04X}, "
                f"usage_page 0x{LAMP_ARRAY_USAGE_PAGE:04X}, usage 0x{LAMP_ARRAY_USAGE:04X})"
            )
            return False

        for candidate in candidates:
            dev = hid.device()
            try:
                dev.open_path(candidate.path)
                # Active probe & host-control takeover (LampArrayControlReport 0x06):
                # verifies the interface actually accepts Feature Reports instead of
                # reporting a false-positive connection when locked by Windows.
                written = dev.send_feature_report(self.build_control_report(autonomous=False))
                if written < 0:
                    raise OSError("LampArray control report 0x06 rejected (negative length).")

                self._device = dev
                self._device_info = candidate
                self._last_packets = None
                self._last_error = None
                logger.info("Opened persistent 24-Zone LampArray HID handle: %s", candidate.display_label)
                return True
            except Exception as exc:
                self._device_info = candidate
                self._last_error = DYNAMIC_LIGHTING_HINT
                logger.warning("LampArray connect/probe failed (%s): %s", candidate.display_label, exc)
                try:
                    dev.close()
                except Exception:
                    pass

        return False

    def _disconnect_locked(self) -> None:
        if self._device is not None:
            try:
                self._device.close()
            except Exception as exc:
                logger.debug("Error closing LampArray HID device: %s", exc)
            finally:
                self._device = None
                self._last_packets = None

    def connect(self, force: bool = False) -> bool:
        with self._io_lock:
            return self._connect_locked(force=force)

    def disconnect(self) -> None:
        with self._io_lock:
            self._disconnect_locked()

    def force_reconnect(self) -> bool:
        with self._io_lock:
            self._disconnect_locked()
            self._last_connect_attempt = 0.0
            return self._connect_locked(force=True)

    def _send_packet_batch(self, dev: hid.device, packets: tuple[bytes, ...]) -> None:
        for pkt in packets:
            written = dev.send_feature_report(pkt)
            if written < 0:
                raise OSError("LampArray send_feature_report returned negative length.")

    def _write_packets_locked(
        self,
        packets: tuple[bytes, ...],
        auto_reconnect: bool,
        force: bool = False,
    ) -> bool:
        if self._device is None:
            if not auto_reconnect or not self._connect_locked(force=False):
                return False

        if not force and self._last_packets == packets:
            return True

        # Multi-packet (3 reports) needs slightly wider MCU breathing room (~28 ms) than 1-packet solid
        min_gap = max(self._min_write_interval, 0.028 if len(packets) >= 3 else 0.014)
        if min_gap > 0.0 and self._last_write_time > 0.0:
            elapsed = time.monotonic() - self._last_write_time
            remaining = min_gap - elapsed
            if remaining > 0.001:
                time.sleep(remaining)

        try:
            assert self._device is not None
            self._send_packet_batch(self._device, packets)
            self._last_write_time = time.monotonic()
            self._last_packets = packets
            self._last_error = None
            return True
        except Exception as exc:
            idle_sec = (
                (time.monotonic() - self._last_write_time)
                if self._last_write_time > 0.0
                else 999.0
            )
            if idle_sec >= 2.0 and self._device is not None:
                time.sleep(0.025)
                try:
                    self._send_packet_batch(self._device, packets)
                    self._last_write_time = time.monotonic()
                    self._last_packets = packets
                    self._last_error = None
                    logger.info("LampArray write succeeded on fast D3-wake retry.")
                    return True
                except Exception:
                    pass

            logger.warning("LampArray HID write failed (%s); closing handle for reconnect.", exc)
            self._last_error = str(exc)
            self._disconnect_locked()

            if auto_reconnect and self._connect_locked(force=(idle_sec >= 2.0)):
                try:
                    assert self._device is not None
                    self._send_packet_batch(self._device, packets)
                    self._last_write_time = time.monotonic()
                    self._last_packets = packets
                    self._last_error = None
                    return True
                except Exception as retry_exc:
                    logger.warning("LampArray HID retry failed: %s", retry_exc)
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
        del speed  # LampArray host mode handles animation speed in RGBEngine
        packets = self.build_frame_packets(zones, brightness_level=brightness_level)
        with self._io_lock:
            return self._write_packets_locked(packets, auto_reconnect=auto_reconnect, force=force)

    def turn_off(self, auto_reconnect: bool = True) -> bool:
        packets = (self.build_off_report(),)
        with self._io_lock:
            return self._write_packets_locked(packets, auto_reconnect=auto_reconnect, force=True)
