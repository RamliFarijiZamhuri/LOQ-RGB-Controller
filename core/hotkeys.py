"""
Global Keyboard Shortcuts powered by Windows Native API (`user32.RegisterHotKey`)
running on a dedicated daemon thread with its own `GetMessageW` message pump.

Why RegisterHotKey:
- 100% OS-level modifier state tracking — holding Ctrl+Alt and tapping Space or Up/Down
  rapidly 10+ times in a row never stalls or drops modifier state.
- `MOD_NOREPEAT` prevents OS auto-repeat spam natively while allowing instant rapid taps.
- Zero interference with `Ripple Type` or `WPM Heatmap` keyboard listeners.

Shortcuts (active even when hidden in background):
  - ID 1: Ctrl + Alt + Space : Cycle modes -> Off -> Mode 1
  - ID 2: Ctrl + Alt + Up    : Brightness +1 (1..4)
  - ID 3: Ctrl + Alt + Down  : Brightness -1 (1..4)
"""

from __future__ import annotations

import ctypes
import logging
import sys
import threading
import time
from ctypes import wintypes
from typing import Callable

logger = logging.getLogger(__name__)

# Win32 Hotkey constants
MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_NOREPEAT = 0x4000
HOTKEY_MODIFIERS = MOD_CONTROL | MOD_ALT | MOD_NOREPEAT

VK_SPACE = 0x20
VK_UP = 0x26
VK_DOWN = 0x28

WM_QUIT = 0x0012
WM_HOTKEY = 0x0312
PM_NOREMOVE = 0x0000

HOTKEY_ID_CYCLE = 1
HOTKEY_ID_BRIGHTNESS_UP = 2
HOTKEY_ID_BRIGHTNESS_DOWN = 3


class GlobalHotkeyManager:
    """
    Windows native `RegisterHotKey` manager on a dedicated message-loop daemon thread.
    Cleanly unregisters IDs 1, 2, 3 on the owning thread upon `stop()`.
    """

    def __init__(
        self,
        on_cycle_mode: Callable[[], None],
        on_brightness_up: Callable[[], None],
        on_brightness_down: Callable[[], None],
        debounce_sec: float = 0.04,
    ) -> None:
        self._callbacks: dict[int, Callable[[], None]] = {
            HOTKEY_ID_CYCLE: on_cycle_mode,
            HOTKEY_ID_BRIGHTNESS_UP: on_brightness_up,
            HOTKEY_ID_BRIGHTNESS_DOWN: on_brightness_down,
        }
        self._debounce_sec = max(0.0, min(0.05, float(debounce_sec)))

        self._lock = threading.Lock()
        self._thread: threading.Thread | None = None
        self._thread_id: int = 0
        self._running: bool = False
        self._registered_ids: set[int] = set()
        self._failed_hotkeys: list[str] = []
        self._ready_event = threading.Event()
        self._last_fire: dict[int, float] = {}

    @property
    def is_running(self) -> bool:
        with self._lock:
            return self._running and self._thread is not None and self._thread.is_alive()

    @property
    def registered_ids(self) -> set[int]:
        with self._lock:
            return set(self._registered_ids)

    @property
    def failed_hotkeys(self) -> list[str]:
        with self._lock:
            return list(self._failed_hotkeys)

    def start(self) -> bool:
        if sys.platform != "win32":
            logger.warning("Win32 RegisterHotKey is only supported on Windows.")
            return False

        with self._lock:
            if self._running and self._thread is not None and self._thread.is_alive():
                return bool(self._registered_ids)
            self._running = True
            self._ready_event.clear()
            self._registered_ids.clear()
            self._failed_hotkeys.clear()
            self._last_fire.clear()

            thread = threading.Thread(
                target=self._run_message_loop,
                name="LOQ-Win32-HotKeys",
                daemon=True,
            )
            self._thread = thread
            thread.start()

        self._ready_event.wait(timeout=2.0)
        return self.is_running and bool(self.registered_ids)

    def stop(self) -> None:
        with self._lock:
            if not self._running:
                return
            self._running = False
            tid = self._thread_id
            thread = self._thread

        if sys.platform == "win32" and tid:
            try:
                user32 = ctypes.WinDLL("user32", use_last_error=True)
                user32.PostThreadMessageW.argtypes = [
                    wintypes.DWORD,
                    wintypes.UINT,
                    wintypes.WPARAM,
                    wintypes.LPARAM,
                ]
                user32.PostThreadMessageW.restype = wintypes.BOOL
                user32.PostThreadMessageW(tid, WM_QUIT, 0, 0)
            except Exception as exc:
                logger.debug("PostThreadMessageW(WM_QUIT) failed: %s", exc)

        if thread is not None and thread.is_alive() and thread is not threading.current_thread():
            thread.join(timeout=1.5)

        with self._lock:
            self._thread = None
            self._thread_id = 0
            self._registered_ids.clear()
        logger.info("Win32 GlobalHotKeys unregistered and stopped cleanly.")

    def _run_message_loop(self) -> None:
        user32 = ctypes.WinDLL("user32", use_last_error=True)
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

        kernel32.GetCurrentThreadId.argtypes = []
        kernel32.GetCurrentThreadId.restype = wintypes.DWORD

        user32.PeekMessageW.argtypes = [
            ctypes.POINTER(wintypes.MSG),
            wintypes.HWND,
            wintypes.UINT,
            wintypes.UINT,
            wintypes.UINT,
        ]
        user32.PeekMessageW.restype = wintypes.BOOL

        user32.GetMessageW.argtypes = [
            ctypes.POINTER(wintypes.MSG),
            wintypes.HWND,
            wintypes.UINT,
            wintypes.UINT,
        ]
        user32.GetMessageW.restype = wintypes.INT

        user32.RegisterHotKey.argtypes = [
            wintypes.HWND,
            ctypes.c_int,
            wintypes.UINT,
            wintypes.UINT,
        ]
        user32.RegisterHotKey.restype = wintypes.BOOL

        user32.UnregisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int]
        user32.UnregisterHotKey.restype = wintypes.BOOL

        # Ensure Windows creates this thread's message queue before publishing thread ID
        msg = wintypes.MSG()
        user32.PeekMessageW(ctypes.byref(msg), None, 0, 0, PM_NOREMOVE)

        tid = int(kernel32.GetCurrentThreadId())
        with self._lock:
            if not self._running:
                self._ready_event.set()
                return
            self._thread_id = tid

        hotkey_defs = (
            (HOTKEY_ID_CYCLE, VK_SPACE, "Ctrl+Alt+Space"),
            (HOTKEY_ID_BRIGHTNESS_UP, VK_UP, "Ctrl+Alt+Up"),
            (HOTKEY_ID_BRIGHTNESS_DOWN, VK_DOWN, "Ctrl+Alt+Down"),
        )

        registered: list[int] = []
        failed: list[str] = []
        try:
            for hk_id, vk, label in hotkey_defs:
                ok = user32.RegisterHotKey(None, hk_id, HOTKEY_MODIFIERS, vk)
                if ok:
                    registered.append(hk_id)
                else:
                    err = ctypes.get_last_error()
                    failed.append(f"{label} (err={err})")
                    logger.warning("RegisterHotKey failed for %s (ID=%d, err=%d).", label, hk_id, err)

            with self._lock:
                self._registered_ids = set(registered)
                self._failed_hotkeys = failed

            if not registered:
                logger.error("No Win32 global hotkeys could be registered (%s); stopping hotkey thread.", ", ".join(failed))
                self._ready_event.set()
                return

            logger.info(
                "Win32 RegisterHotKey active (IDs=%s): Ctrl+Alt+Space (Cycle/Off), "
                "Ctrl+Alt+Up/Down (Brightness 1-4).",
                registered,
            )
            self._ready_event.set()

            # Blocking OS message pump (0% CPU at idle; wakes instantly on WM_HOTKEY or WM_QUIT)
            while True:
                res = user32.GetMessageW(ctypes.byref(msg), None, 0, 0)
                if res <= 0:  # 0 = WM_QUIT, -1 = error
                    break

                if msg.message == WM_HOTKEY:
                    hk_id = int(msg.wParam)
                    self._dispatch_hotkey(hk_id)
        except Exception as exc:
            logger.error("Win32 hotkey message loop crashed: %s", exc)
        finally:
            # Always unregister on the exact thread that registered them
            for hk_id in (HOTKEY_ID_CYCLE, HOTKEY_ID_BRIGHTNESS_UP, HOTKEY_ID_BRIGHTNESS_DOWN):
                try:
                    user32.UnregisterHotKey(None, hk_id)
                except Exception:
                    pass
            with self._lock:
                self._running = False
                self._thread_id = 0
                self._registered_ids.clear()
            self._ready_event.set()

    def _dispatch_hotkey(self, hk_id: int) -> None:
        cb = self._callbacks.get(hk_id)
        if cb is None:
            return

        if self._debounce_sec > 0.0:
            now = time.monotonic()
            last = self._last_fire.get(hk_id, 0.0)
            if (now - last) < self._debounce_sec:
                return
            self._last_fire[hk_id] = now

        try:
            # Callback emits a queued Qt signal (non-blocking — never stalls GetMessageW)
            cb()
        except Exception as exc:
            logger.error("Hotkey ID=%d callback error: %s", hk_id, exc)
