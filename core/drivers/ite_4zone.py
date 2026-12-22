"""4-Zone ITE 8295 RGB driver adapter preserving the exact 33-byte 0xCC 0x16 protocol."""

from __future__ import annotations

from core.drivers.base import BaseRGBDriver, DeviceInfo
from core.hid_driver import ITEKeyboardDriver

# Lenovo 4-Zone ITE keyboards (2020-2024: 0xC955..0xC995, incl. LOQ 15IRX9 0xC993)
# all share the 0xC9xx PID family (matches LenovoLegionToolkit Devices.GetRGBKeyboard).
# Filtering by 0xC9xx prevents Gen 10/11 24-Zone PIDs (e.g. 0xC693) from misconnecting.
ITE_4ZONE_PID_MASK = 0xFF00
ITE_4ZONE_PID_PREFIX = 0xC900


class ITE4ZoneDriver(ITEKeyboardDriver, BaseRGBDriver):
    """Lenovo LOQ / Legion 4-Zone ITE RGB driver (VID 0x048D, PID 0xC9xx, 0xFF89/0x00CC)."""

    @property
    def zone_count(self) -> int:
        return 4

    @property
    def driver_name(self) -> str:
        return "ITE 4-Zone"

    @staticmethod
    def discover_devices() -> list[DeviceInfo]:
        return [
            d
            for d in ITEKeyboardDriver.discover_devices()
            if (d.product_id & ITE_4ZONE_PID_MASK) == ITE_4ZONE_PID_PREFIX
        ]
