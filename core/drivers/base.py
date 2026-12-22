"""Abstract base contract for all Lenovo LOQ / Legion RGB HID drivers."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Sequence

from core.hid_driver import (
    DeviceInfo,
    RGB,
    VENDOR_ID,
    ZoneColors,
    brightness_level_to_scale,
    clamp_level,
)

__all__ = [
    "BaseRGBDriver",
    "DeviceInfo",
    "RGB",
    "VENDOR_ID",
    "ZoneColors",
    "brightness_level_to_scale",
    "clamp_level",
]


class BaseRGBDriver(ABC):
    """Common interface implemented by 4-Zone ITE, 24-Zone LampArray, and DriverManager."""

    @property
    @abstractmethod
    def zone_count(self) -> int:
        """Number of physical RGB zones driven by this hardware (4 or 24)."""

    @property
    @abstractmethod
    def driver_name(self) -> str:
        """Short human-readable driver label (e.g. 'ITE 4-Zone', 'LampArray 24-Zone')."""

    @property
    @abstractmethod
    def is_connected(self) -> bool:
        """Return True when a live hardware handle is currently open."""

    @property
    @abstractmethod
    def device_info(self) -> DeviceInfo | None:
        """Metadata for the currently connected HID interface, if any."""

    @property
    @abstractmethod
    def last_error(self) -> str | None:
        """Most recent connection or I/O error message, or None when healthy."""

    @abstractmethod
    def set_min_write_interval(self, seconds: float) -> None:
        """Adjust minimum inter-write spacing dynamically when engine FPS changes."""

    @abstractmethod
    def connect(self, force: bool = False) -> bool:
        """Open a persistent hardware handle if not already connected."""

    @abstractmethod
    def disconnect(self) -> None:
        """Close the hardware handle safely."""

    @abstractmethod
    def force_reconnect(self) -> bool:
        """Tear down any stale handle and immediately attempt a fresh connection."""

    @abstractmethod
    def send_frame(
        self,
        zones: Sequence[RGB],
        brightness_level: int = 4,
        speed: int = 4,
        auto_reconnect: bool = True,
        force: bool = False,
    ) -> bool:
        """Send a frame of `zone_count` RGB tuples to the hardware."""

    @abstractmethod
    def turn_off(self, auto_reconnect: bool = True) -> bool:
        """Turn off all keyboard LEDs cleanly."""

    def close(self) -> None:
        """Close the persistent handle on shutdown."""
        self.disconnect()

    def __enter__(self) -> BaseRGBDriver:
        self.connect(force=True)
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        self.close()
