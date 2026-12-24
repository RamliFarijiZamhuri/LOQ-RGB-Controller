"""Multi-device USB HID RGB drivers for Lenovo LOQ / Legion keyboards."""

from core.drivers.base import BaseRGBDriver, DeviceInfo, RGB, VENDOR_ID, ZoneColors
from core.drivers.ite_4zone import ITE4ZoneDriver
from core.drivers.lamparray_24zone import (
    DYNAMIC_LIGHTING_HINT,
    LAMP_ARRAY_USAGE,
    LAMP_ARRAY_USAGE_PAGE,
    LAMP_ARRAY_ZONE_COUNT,
    LampArray24ZoneDriver,
)
from core.drivers.manager import DriverManager

__all__ = [
    "BaseRGBDriver",
    "DeviceInfo",
    "DriverManager",
    "DYNAMIC_LIGHTING_HINT",
    "ITE4ZoneDriver",
    "LAMP_ARRAY_USAGE",
    "LAMP_ARRAY_USAGE_PAGE",
    "LAMP_ARRAY_ZONE_COUNT",
    "LampArray24ZoneDriver",
    "RGB",
    "VENDOR_ID",
    "ZoneColors",
]
