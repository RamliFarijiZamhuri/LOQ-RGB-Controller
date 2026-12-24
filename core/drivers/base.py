"""Abstract base contract and shared persistent HID lifecycle for Lenovo LOQ / Legion RGB drivers."""

from __future__ import annotations

import logging
import threading
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Sequence

import hid

logger = logging.getLogger(__name__)

VENDOR_ID = 0x048D

BRIGHTNESS_LEVEL_SCALES: dict[int, float] = {
    1: 0.25,
    2: 0.50,
    3: 0.75,
    4: 1.00,
}

RGB = tuple[int, int, int]
ZoneColors = tuple[RGB, RGB, RGB, RGB]

__all__ = [
    "BRIGHTNESS_LEVEL_SCALES",
    "BaseRGBDriver",
    "DeviceInfo",
    "PersistentHidDriver",
    "RGB",
    "VENDOR_ID",
    "ZoneColors",
    "brightness_level_to_scale",
    "clamp_level",
    "scale_rgb",
]


def clamp_level(value: int, low: int = 1, high: int = 4) -> int:
    """Clamp discrete UI/protocol level safely to [1..4]."""
    return max(low, min(high, int(value)))


def brightness_level_to_scale(level: int) -> float:
    """Map discrete Brightness Level (1..4) to software RGB scale (25%..100%)."""
    return BRIGHTNESS_LEVEL_SCALES[clamp_level(level, 1, 4)]


def scale_rgb(rgb: RGB, scale: float) -> RGB:
    """Scale an RGB tuple by `scale` and clamp each channel safely to [0..255]."""
    return (
        max(0, min(255, int(round(rgb[0] * scale)))),
        max(0, min(255, int(round(rgb[1] * scale)))),
        max(0, min(255, int(round(rgb[2] * scale)))),
    )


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


class PersistentHidDriver(BaseRGBDriver):
    """
    Shared thread-safe persistent `hidapi` lifecycle:
    - Single open handle with strict `threading.Lock()` serialization
    - Reconnect cooldown + duplicate packet suppression
    - Minimum MCU inter-write spacing + fast USB D3 Selective Suspend wake retry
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
        self._last_packets: tuple[bytes, ...] | None = None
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

    @abstractmethod
    def discover_devices(self) -> list[DeviceInfo]:
        """Enumerate candidate HID interfaces for this driver."""

    @abstractmethod
    def _not_found_error(self) -> str:
        """Error message recorded when `discover_devices()` returns empty."""

    def _on_device_opened(self, dev: hid.device, candidate: DeviceInfo) -> None:
        """Optional post-open handshake/probe hook (raise to reject handle)."""
        del dev, candidate

    def _open_error_message(self, exc: Exception, candidate: DeviceInfo) -> str:
        """Format error message when opening or probing a candidate fails."""
        del candidate
        return str(exc)

    def _effective_min_write_interval(self, packets: tuple[bytes, ...]) -> float:
        """Minimum write spacing for this packet batch (overridden by multi-packet drivers)."""
        del packets
        return self._min_write_interval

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
            logger.error("%s HID enumeration failed: %s", self.driver_name, exc)
            return False

        if not candidates:
            self._last_error = self._not_found_error()
            return False

        for candidate in candidates:
            dev = hid.device()
            try:
                dev.open_path(candidate.path)
                self._on_device_opened(dev, candidate)
                self._device = dev
                self._device_info = candidate
                self._last_packets = None
                self._last_error = None
                logger.info("Opened persistent %s HID handle: %s", self.driver_name, candidate.display_label)
                return True
            except Exception as exc:
                self._device_info = candidate
                self._last_error = self._open_error_message(exc, candidate)
                logger.warning("%s connect/probe failed (%s): %s", self.driver_name, candidate.display_label, exc)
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
                logger.debug("Error closing %s HID device: %s", self.driver_name, exc)
            finally:
                self._device = None
                self._last_packets = None

    def connect(self, force: bool = False) -> bool:
        """Open the persistent HID handle once if not already open."""
        with self._io_lock:
            return self._connect_locked(force=force)

    def disconnect(self) -> None:
        """Close the persistent HID handle safely."""
        with self._io_lock:
            self._disconnect_locked()

    def force_reconnect(self) -> bool:
        """Close any stale USB HID handle, clear packet cache, and immediately reconnect."""
        with self._io_lock:
            self._disconnect_locked()
            self._last_connect_attempt = 0.0
            return self._connect_locked(force=True)

    @staticmethod
    def _send_packet_batch(dev: hid.device, packets: tuple[bytes, ...]) -> None:
        for pkt in packets:
            written = dev.send_feature_report(pkt)
            if written < 0:
                raise OSError("HID send_feature_report returned negative length.")

    def _write_packets_locked(
        self,
        packets: tuple[bytes, ...],
        auto_reconnect: bool,
        force: bool = False,
    ) -> bool:
        """Send a batch of Feature Reports with MCU pacing and USB D3-wake retry."""
        if self._device is None:
            if not auto_reconnect or not self._connect_locked(force=False):
                return False

        if not force and self._last_packets == packets:
            return True

        min_gap = self._effective_min_write_interval(packets)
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
            # USB Selective Suspend (D3 -> D0) can fail the first Feature Report after idle.
            if idle_sec >= 2.0 and self._device is not None:
                time.sleep(0.025)
                try:
                    self._send_packet_batch(self._device, packets)
                    self._last_write_time = time.monotonic()
                    self._last_packets = packets
                    self._last_error = None
                    logger.info("%s HID write succeeded on fast D3-wake retry.", self.driver_name)
                    return True
                except Exception:
                    pass

            logger.warning("%s HID write failed (%s); closing handle for reconnect.", self.driver_name, exc)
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
                    logger.warning("%s HID retry failed: %s", self.driver_name, retry_exc)
                    self._last_error = str(retry_exc)
                    self._disconnect_locked()
            return False
