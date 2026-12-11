"""
Global Keyboard Shortcuts restricted strictly to the laptop's INTERNAL keyboard
via Win32 Raw Input (`core.internal_keyboard`). External USB/Bluetooth keyboards
are completely ignored.

Shortcuts (Internal Keyboard Only, active even when hidden in background):
  - Ctrl + Alt + Space : Cycle Mode 1 -> ... -> Last Mode -> Off (Paused) -> Mode 1
  - Ctrl + Alt + Up    : Brightness +1 (clamped 1..4)
  - Ctrl + Alt + Down  : Brightness -1 (clamped 1..4)
"""

from __future__ import annotations

import logging
import threading
import time
from typing import Callable

from core.internal_keyboard import (
    InternalKeyEvent,
    InternalKeyboardMonitor,
    get_internal_keyboard_monitor,
)

logger = logging.getLogger(__name__)

# Win32 Virtual-Key codes
VK_CONTROL = 0x11
VK_LCONTROL = 0xA2
VK_RCONTROL = 0xA3
VK_MENU = 0x12      # Alt
VK_LMENU = 0xA4
VK_RMENU = 0xA5
VK_SPACE = 0x20
VK_UP = 0x26
VK_DOWN = 0x28

CTRL_VKS = {VK_CONTROL, VK_LCONTROL, VK_RCONTROL}
ALT_VKS = {VK_MENU, VK_LMENU, VK_RMENU}


class GlobalHotkeyManager:
    """
    Listens for Ctrl+Alt+Space and Ctrl+Alt+Up/Down strictly from the laptop's
    internal keyboard using the shared Win32 Raw Input monitor.
    """

    def __init__(
        self,
        on_cycle_mode: Callable[[], None],
        on_brightness_up: Callable[[], None],
        on_brightness_down: Callable[[], None],
        debounce_sec: float = 0.18,
        monitor: InternalKeyboardMonitor | None = None,
    ) -> None:
        self._on_cycle_mode = on_cycle_mode
        self._on_brightness_up = on_brightness_up
        self._on_brightness_down = on_brightness_down
        self._debounce_sec = max(0.05, float(debounce_sec))
        self._monitor = monitor or get_internal_keyboard_monitor()

        self._lock = threading.Lock()
        self._active = False
        self._ctrl_ts: float = 0.0
        self._alt_ts: float = 0.0
        self._last_trigger: dict[str, float] = {}

    @property
    def is_running(self) -> bool:
        with self._lock:
            return self._active and self._monitor.is_running

    def start(self) -> bool:
        with self._lock:
            if self._active:
                return True
            self._active = True
            self._ctrl_ts = 0.0
            self._alt_ts = 0.0

        self._monitor.subscribe(self._on_internal_key)
        logger.info(
            "Internal-only GlobalHotKeys active: Ctrl+Alt+Space (Cycle/Off), "
            "Ctrl+Alt+Up/Down (Brightness 1-4)."
        )
        return self._monitor.is_running

    def stop(self) -> None:
        with self._lock:
            if not self._active:
                return
            self._active = False
            self._ctrl_ts = 0.0
            self._alt_ts = 0.0

        self._monitor.unsubscribe(self._on_internal_key)
        logger.info("GlobalHotKeys unsubscribed cleanly.")

    def _fire_debounced(self, name: str, callback: Callable[[], None]) -> None:
        now = time.monotonic()
        with self._lock:
            last = self._last_trigger.get(name, 0.0)
            if (now - last) < self._debounce_sec:
                return
            self._last_trigger[name] = now

        try:
            callback()
        except Exception as exc:
            logger.error("Hotkey '%s' callback error: %s", name, exc)

    def _on_internal_key(self, event: InternalKeyEvent) -> None:
        now = time.monotonic()
        vk = event.vk

        with self._lock:
            if not self._active:
                return

            if vk in CTRL_VKS:
                self._ctrl_ts = now if event.is_down else 0.0
                return
            if vk in ALT_VKS:
                self._alt_ts = now if event.is_down else 0.0
                return

            if not event.is_down:
                return

            # Auto-expire stale modifier timestamps after 3.0s for resilience
            ctrl_held = self._ctrl_ts > 0.0 and (now - self._ctrl_ts) < 3.0
            alt_held = self._alt_ts > 0.0 and (now - self._alt_ts) < 3.0
            if not (ctrl_held and alt_held):
                return

        if vk == VK_SPACE:
            self._fire_debounced("cycle", self._on_cycle_mode)
        elif vk == VK_UP:
            self._fire_debounced("bright_up", self._on_brightness_up)
        elif vk == VK_DOWN:
            self._fire_debounced("bright_down", self._on_brightness_down)
