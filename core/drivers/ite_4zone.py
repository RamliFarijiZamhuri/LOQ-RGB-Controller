"""
Thread-safe persistent USB HID driver for Lenovo LOQ / Legion 4-Zone ITE RGB keyboards.

Exact 33-byte Feature Report layout (verified on LOQ 15IRX9, ITE 8295):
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

from typing import Sequence

import hid

from core.drivers.base import (
    DeviceInfo,
    PersistentHidDriver,
    RGB,
    VENDOR_ID,
    brightness_level_to_scale,
    clamp_level,
    scale_rgb,
)

TARGET_USAGE_PAGE = 0xFF89
TARGET_USAGE = 0x00CC
REPORT_LENGTH = 33
REPORT_ID = 0xCC
CMD_RGB_CONTROL = 0x16
MODE_OFF = 0x00
MODE_STATIC = 0x01
HW_BRIGHTNESS_OFF = 0x00
HW_BRIGHTNESS_HIGH = 0x02  # Hardware ITE only accepts 0 (Off), 1 (Low), or 2 (High)

# Lenovo 4-Zone ITE keyboards (2020-2024: 0xC955..0xC995, incl. LOQ 15IRX9 0xC993)
# all share the 0xC9xx PID family (matches LenovoLegionToolkit Devices.GetRGBKeyboard).
ITE_4ZONE_PID_MASK = 0xFF00
ITE_4ZONE_PID_PREFIX = 0xC900


class ITEKeyboardDriver(PersistentHidDriver):
    """
    Persistent, lock-serialized wrapper around `hidapi` for Lenovo LOQ 4-Zone ITE controllers.
    Auto-detects any VID 0x048D interface with usage_page 0xFF89 and usage 0x00CC.
    """

    @property
    def zone_count(self) -> int:
        return 4

    @property
    def driver_name(self) -> str:
        return "ITE 4-Zone"

    @staticmethod
    def discover_devices() -> list[DeviceInfo]:
        """Enumerate all matching ITE 4-zone RGB HID interfaces (never hardcodes PID)."""
        matches: list[DeviceInfo] = []
        for info in hid.enumerate(VENDOR_ID, 0):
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

    def _not_found_error(self) -> str:
        return (
            f"Device not found (VID 0x{VENDOR_ID:04X}, "
            f"usage_page 0x{TARGET_USAGE_PAGE:04X}, usage 0x{TARGET_USAGE:04X})"
        )

    @staticmethod
    def build_off_report() -> bytes:
        """Build the true 33-byte Hardware Off Feature Report (`byte[2]=0x00, byte[4]=0x00`)."""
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
        for rgb in zones:
            sr, sg, sb = scale_rgb(rgb, scale)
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
            return self._write_packets_locked((packet,), auto_reconnect=auto_reconnect, force=force)

    def turn_off(self, auto_reconnect: bool = True) -> bool:
        """Send the true Hardware Off Feature Report (`byte[2]=0x00, byte[4]=0x00`)."""
        packet = self.build_off_report()
        with self._io_lock:
            return self._write_packets_locked((packet,), auto_reconnect=auto_reconnect, force=True)


class ITE4ZoneDriver(ITEKeyboardDriver):
    """Lenovo LOQ / Legion 4-Zone ITE RGB driver filtered to the 0xC9xx PID family."""

    @staticmethod
    def discover_devices() -> list[DeviceInfo]:
        return [
            d
            for d in ITEKeyboardDriver.discover_devices()
            if (d.product_id & ITE_4ZONE_PID_MASK) == ITE_4ZONE_PID_PREFIX
        ]
