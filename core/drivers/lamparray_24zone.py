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
import time
from typing import Any, Sequence

import hid

from core.drivers.base import (
    DeviceInfo,
    PersistentHidDriver,
    RGB,
    VENDOR_ID,
    brightness_level_to_scale,
    scale_rgb,
)

logger = logging.getLogger(__name__)

LAMP_ARRAY_USAGE_PAGE = 0x0059
LAMP_ARRAY_USAGE = 0x0001
LAMP_ARRAY_ZONE_COUNT = 24
LAMP_ARRAY_PACKET_SIZE = 65  # 1-byte Report ID + 64-byte HID payload

REPORT_ID_MULTI_UPDATE = 0x04
REPORT_ID_RANGE_UPDATE = 0x05
REPORT_ID_CONTROL = 0x06

LIGHTING_PROVIDERS_PATH = r"Software\Microsoft\Lighting\Providers"
LIGHTING_DEVICES_PATH = r"Software\Microsoft\Lighting\Devices"
WINDOWS_LIGHTING_PROVIDER = "WindowsLighting"

DYNAMIC_LIGHTING_HINT = (
    "24-Zone LampArray blocked — drag 'Dynamic Lighting Background Controller' above "
    "'Legion Lighting Controller' (or turn Dynamic Lighting Off) in Windows Settings and quit Legion Space"
)


def _promote_in_providers_key(winreg_mod: Any, subkey: str) -> bool:
    """Swap WindowsLighting into slot '1' within one HKCU Dynamic Lighting Providers key."""
    try:
        with winreg_mod.OpenKey(
            winreg_mod.HKEY_CURRENT_USER,
            subkey,
            0,
            winreg_mod.KEY_READ | winreg_mod.KEY_SET_VALUE,
        ) as key:
            values: dict[str, tuple[Any, int]] = {}
            idx = 0
            while True:
                try:
                    name, val, reg_type = winreg_mod.EnumValue(key, idx)
                    values[name] = (val, reg_type)
                    idx += 1
                except OSError:
                    break

            win_slot = next(
                (k for k, (v, _) in values.items() if k.isdigit() and v == WINDOWS_LIGHTING_PROVIDER),
                None,
            )
            if win_slot is None or win_slot == "1" or "1" not in values:
                return False

            old_val, old_type = values["1"]
            _, win_type = values[win_slot]
            winreg_mod.SetValueEx(key, "1", 0, win_type, WINDOWS_LIGHTING_PROVIDER)
            winreg_mod.SetValueEx(key, win_slot, 0, old_type, old_val)
            return True
    except OSError:
        return False


def promote_windows_lighting() -> bool:
    """Move WindowsLighting ahead of Legion Space / OEM controllers in HKCU (no admin required)."""
    try:
        import winreg
    except ImportError:
        return False

    changed = _promote_in_providers_key(winreg, LIGHTING_PROVIDERS_PATH)
    stack: list[tuple[str, int]] = [(LIGHTING_DEVICES_PATH, 0)]
    while stack:
        path, depth = stack.pop()
        if depth > 3:
            continue
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, path, 0, winreg.KEY_READ) as key:
                idx = 0
                while True:
                    try:
                        child = winreg.EnumKey(key, idx)
                        idx += 1
                    except OSError:
                        break
                    child_path = f"{path}\\{child}"
                    if child == "Providers":
                        changed |= _promote_in_providers_key(winreg, child_path)
                    else:
                        stack.append((child_path, depth + 1))
        except OSError:
            continue
    return changed


class LampArray24ZoneDriver(PersistentHidDriver):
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
        super().__init__(
            reconnect_cooldown=reconnect_cooldown,
            auto_connect=auto_connect,
            min_write_interval=min_write_interval,
        )

    @property
    def zone_count(self) -> int:
        return LAMP_ARRAY_ZONE_COUNT

    @property
    def driver_name(self) -> str:
        return "LampArray 24-Zone"

    @staticmethod
    def discover_devices() -> list[DeviceInfo]:
        """Enumerate all matching ITE 24-zone LampArray HID interfaces (never hardcodes PID)."""
        matches: list[DeviceInfo] = []
        for info in hid.enumerate(VENDOR_ID, 0):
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

    def _not_found_error(self) -> str:
        return (
            f"Device not found (VID 0x{VENDOR_ID:04X}, "
            f"usage_page 0x{LAMP_ARRAY_USAGE_PAGE:04X}, usage 0x{LAMP_ARRAY_USAGE:04X})"
        )

    def _on_device_opened(self, dev: hid.device, candidate: DeviceInfo) -> None:
        del candidate
        # Active probe & host-control takeover (LampArrayControlReport 0x06):
        # rejects false-positive connections when Windows Dynamic Lighting locks the handle.
        written = dev.send_feature_report(self.build_control_report(autonomous=False))
        if written < 0:
            raise OSError("LampArray control report 0x06 rejected (negative length).")

    def _open_error_message(self, exc: Exception, candidate: DeviceInfo) -> str:
        del exc, candidate
        return DYNAMIC_LIGHTING_HINT

    def _connect_locked(self, force: bool = False) -> bool:
        connected = super()._connect_locked(force=force)
        if connected or not force or self._last_error != DYNAMIC_LIGHTING_HINT:
            return connected
        # If Legion Lighting Controller sits at slot #1, promote WindowsLighting once and retry.
        if promote_windows_lighting():
            logger.info("Promoted WindowsLighting to priority #1; retrying LampArray connect.")
            time.sleep(0.1)
            self._last_connect_attempt = 0.0
            return super()._connect_locked(force=True)
        return False

    def _effective_min_write_interval(self, packets: tuple[bytes, ...]) -> float:
        # Multi-packet (3 reports) needs ~28 ms MCU breathing room; 1-packet solid runs at ~14 ms.
        return max(self._min_write_interval, 0.028 if len(packets) >= 3 else 0.014)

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

        r, g, b = scale_rgb(rgb, brightness_level_to_scale(brightness_level))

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
        scaled = [scale_rgb(rgb, scale) for rgb in zones]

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
