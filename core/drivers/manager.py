"""
Auto-detecting Multi-Device DriverManager for Lenovo LOQ / Legion RGB keyboards.

Scan priority (critical for LOQ 15IRX10 & Gen 10/11):
1. 24-Zone LampArray (VID 0x048D, Usage Page 0x0059, Usage 0x0001)
   Checked FIRST because LOQ 15IRX10 exposes BOTH 0x0059 (LampArray) and 0xFF89/0x00CC
   (which does not accept the legacy 33-byte 4-zone protocol). If 0x0059 is present but
   blocked by Windows Dynamic Lighting, we intentionally stay on LampArray and surface
   the actionable hint instead of misconnecting to 0xFF89.
2. 4-Zone ITE (VID 0x048D, Usage Page 0xFF89, Usage 0x00CC)
   Used automatically on LOQ Gen 8/9 (15IRX9, etc.), Legion 4-Zone, and IdeaPad Gaming 3.
"""

from __future__ import annotations

import logging
import threading
from typing import Sequence

from core.drivers.base import BaseRGBDriver, DeviceInfo, RGB
from core.drivers.ite_4zone import ITE4ZoneDriver
from core.drivers.lamparray_24zone import LampArray24ZoneDriver

logger = logging.getLogger(__name__)


class DriverManager(BaseRGBDriver):
    """Transparent BaseRGBDriver proxy that auto-selects the right hardware driver."""

    def __init__(
        self,
        reconnect_cooldown: float = 0.5,
        auto_connect: bool = True,
        min_write_interval: float = 0.014,
        lamparray_driver: LampArray24ZoneDriver | None = None,
        ite_driver: ITE4ZoneDriver | None = None,
    ) -> None:
        self._lock = threading.RLock()
        self._lamparray = lamparray_driver or LampArray24ZoneDriver(
            reconnect_cooldown=reconnect_cooldown,
            auto_connect=False,
            min_write_interval=min_write_interval,
        )
        self._ite = ite_driver or ITE4ZoneDriver(
            reconnect_cooldown=reconnect_cooldown,
            auto_connect=False,
            min_write_interval=min_write_interval,
        )
        # Default to 4-Zone when no hardware is attached yet (matches legacy UI expectations)
        self._active: BaseRGBDriver = self._ite

        if auto_connect:
            self.connect(force=True)

    @property
    def active_driver(self) -> BaseRGBDriver:
        with self._lock:
            return self._active

    @property
    def zone_count(self) -> int:
        with self._lock:
            return self._active.zone_count

    @property
    def driver_name(self) -> str:
        with self._lock:
            return self._active.driver_name

    @property
    def is_connected(self) -> bool:
        with self._lock:
            return self._active.is_connected

    @property
    def device_info(self) -> DeviceInfo | None:
        with self._lock:
            return self._active.device_info

    @property
    def last_error(self) -> str | None:
        with self._lock:
            return self._active.last_error

    def set_min_write_interval(self, seconds: float) -> None:
        with self._lock:
            self._lamparray.set_min_write_interval(seconds)
            self._ite.set_min_write_interval(seconds)

    def _probe_and_connect_locked(self, force: bool) -> bool:
        # 1. Check 24-Zone LampArray first
        try:
            lamp_devices = self._lamparray.discover_devices()
        except Exception as exc:
            logger.debug("LampArray probe failed: %s", exc)
            lamp_devices = []

        if lamp_devices:
            if self._active is not self._lamparray:
                self._ite.disconnect()
                self._active = self._lamparray
            connected = self._lamparray.connect(force=force)
            if connected:
                logger.info("DriverManager selected: %s", self._lamparray.driver_name)
            return connected

        # 2. Fall back to 4-Zone ITE
        if self._active is not self._ite:
            self._lamparray.disconnect()
            self._active = self._ite
        connected = self._ite.connect(force=force)
        if connected:
            logger.info("DriverManager selected: %s", self._ite.driver_name)
        return connected

    def connect(self, force: bool = False) -> bool:
        with self._lock:
            if self._active.is_connected:
                return True
            return self._probe_and_connect_locked(force=force)

    def disconnect(self) -> None:
        with self._lock:
            self._lamparray.disconnect()
            self._ite.disconnect()

    def force_reconnect(self) -> bool:
        with self._lock:
            self._lamparray.disconnect()
            self._ite.disconnect()
            return self._probe_and_connect_locked(force=True)

    def send_frame(
        self,
        zones: Sequence[RGB],
        brightness_level: int = 4,
        speed: int = 4,
        auto_reconnect: bool = True,
        force: bool = False,
    ) -> bool:
        with self._lock:
            if not self._active.is_connected and auto_reconnect:
                self._probe_and_connect_locked(force=False)
            active = self._active
        return active.send_frame(
            zones,
            brightness_level=brightness_level,
            speed=speed,
            auto_reconnect=auto_reconnect,
            force=force,
        )

    def turn_off(self, auto_reconnect: bool = True) -> bool:
        with self._lock:
            if not self._active.is_connected and auto_reconnect:
                self._probe_and_connect_locked(force=False)
            active = self._active
        return active.turn_off(auto_reconnect=auto_reconnect)
