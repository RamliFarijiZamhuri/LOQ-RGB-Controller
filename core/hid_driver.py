"""Backward-compatible re-export module for the 4-Zone ITE 8295 RGB driver."""

from __future__ import annotations

import hid

from core.drivers.base import (
    BRIGHTNESS_LEVEL_SCALES,
    DeviceInfo,
    RGB,
    VENDOR_ID,
    ZoneColors,
    brightness_level_to_scale,
    clamp_level,
)
from core.drivers.ite_4zone import (
    CMD_RGB_CONTROL,
    HW_BRIGHTNESS_HIGH,
    HW_BRIGHTNESS_OFF,
    ITEKeyboardDriver,
    MODE_OFF,
    MODE_STATIC,
    REPORT_ID,
    REPORT_LENGTH,
    TARGET_USAGE,
    TARGET_USAGE_PAGE,
)

__all__ = [
    "BRIGHTNESS_LEVEL_SCALES",
    "CMD_RGB_CONTROL",
    "DeviceInfo",
    "HW_BRIGHTNESS_HIGH",
    "HW_BRIGHTNESS_OFF",
    "ITEKeyboardDriver",
    "MODE_OFF",
    "MODE_STATIC",
    "REPORT_ID",
    "REPORT_LENGTH",
    "RGB",
    "TARGET_USAGE",
    "TARGET_USAGE_PAGE",
    "VENDOR_ID",
    "ZoneColors",
    "brightness_level_to_scale",
    "clamp_level",
    "hid",
]
