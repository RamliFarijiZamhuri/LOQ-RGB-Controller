"""
Windows Raw Input (RIDEV_INPUTSINK) monitor that ONLY accepts keystrokes from the
laptop's INTERNAL built-in keyboard and completely ignores all external USB / Bluetooth keyboards.

How it distinguishes internal vs external keyboards on Windows 11 (Lenovo LOQ / Legion):
- Every WM_INPUT keyboard event provides `raw.header.hDevice`.
- `GetRawInputDeviceInfoW(hDevice, RIDI_DEVICENAME)` returns the hardware path:
    * Internal PS/2 laptop keyboard : `\\\\?\\ACPI#MSFT0001#...` (or `ACPI#PNP0303#...`)
    * Internal Lenovo ITE controller: `\\\\?\\HID#VID_048D&...`
    * External USB / BT keyboards   : `\\\\?\\HID#VID_1A2C&...`, `BTHLEDEVICE#...`, etc. -> IGNORED!
    * Synthetic / injected events   : `hDevice == 0` -> IGNORED!

Works globally in the background (`--minimized` / hidden) without Administrator privileges,
using only Python's standard `ctypes` library (zero external hook dependencies).
"""

from __future__ import annotations

import ctypes
import logging
import sys
import threading
from ctypes import wintypes
from dataclasses import dataclass
from typing import Callable

logger = logging.getLogger(__name__)

# Win32 constants
WM_DESTROY = 0x0002
WM_CLOSE = 0x0010
WM_QUIT = 0x0012
WM_INPUT_DEVICE_CHANGE = 0x00FE
WM_INPUT = 0x00FF
HWND_MESSAGE = ctypes.c_void_p(-3)

RIM_TYPEKEYBOARD = 1
RID_INPUT = 0x10000003
RIDI_DEVICENAME = 0x20000007
RIDEV_INPUTSINK = 0x00000100
RIDEV_DEVNOTIFY = 0x00002000
RIDEV_REMOVE = 0x00000001
GIDC_REMOVAL = 2

RI_KEY_BREAK = 0x01  # Key Up
RI_KEY_E0 = 0x02     # Extended key (Right Ctrl/Alt, Numpad Enter, Arrows, etc.)

# Device path tokens identifying the laptop's internal built-in keyboard
INTERNAL_PATH_TOKENS: tuple[str, ...] = (
    "\\ACPI#",
    "VID_048D",
)


def is_internal_keyboard_path(device_path: str) -> bool:
    """
    Return True if a Windows Raw Input device path belongs to the laptop's internal
    built-in keyboard (ACPI PS/2 or internal Lenovo ITE VID_048D), False for any external keyboard.
    """
    if not device_path:
        return False
    upper = device_path.upper()
    return any(token in upper for token in INTERNAL_PATH_TOKENS)


@dataclass(frozen=True)
class InternalKeyEvent:
    """Normalized key event originating strictly from the laptop's internal keyboard."""

    vk: int
    make_code: int
    is_down: bool
    is_e0: bool
    device_path: str


KeyCallback = Callable[[InternalKeyEvent], None]


if sys.platform == "win32":
    LRESULT = ctypes.c_ssize_t
    WNDPROC = ctypes.WINFUNCTYPE(
        LRESULT,
        wintypes.HWND,
        wintypes.UINT,
        wintypes.WPARAM,
        wintypes.LPARAM,
    )

    class WNDCLASSEXW(ctypes.Structure):
        _fields_ = [
            ("cbSize", wintypes.UINT),
            ("style", wintypes.UINT),
            ("lpfnWndProc", WNDPROC),
            ("cbClsExtra", ctypes.c_int),
            ("cbWndExtra", ctypes.c_int),
            ("hInstance", wintypes.HINSTANCE),
            ("hIcon", wintypes.HICON),
            ("hCursor", wintypes.HANDLE),
            ("hbrBackground", wintypes.HBRUSH),
            ("lpszMenuName", wintypes.LPCWSTR),
            ("lpszClassName", wintypes.LPCWSTR),
            ("hIconSm", wintypes.HICON),
        ]

    class RAWINPUTDEVICE(ctypes.Structure):
        _fields_ = [
            ("usUsagePage", wintypes.USHORT),
            ("usUsage", wintypes.USHORT),
            ("dwFlags", wintypes.DWORD),
            ("hwndTarget", wintypes.HWND),
        ]

    class RAWINPUTHEADER(ctypes.Structure):
        _fields_ = [
            ("dwType", wintypes.DWORD),
            ("dwSize", wintypes.DWORD),
            ("hDevice", wintypes.HANDLE),
            ("wParam", wintypes.WPARAM),
        ]

    class RAWKEYBOARD(ctypes.Structure):
        _fields_ = [
            ("MakeCode", wintypes.USHORT),
            ("Flags", wintypes.USHORT),
            ("Reserved", wintypes.USHORT),
            ("VKey", wintypes.USHORT),
            ("Message", wintypes.UINT),
            ("ExtraInformation", wintypes.ULONG),
        ]

    class RAWINPUT_KBD(ctypes.Structure):
        _fields_ = [
            ("header", RAWINPUTHEADER),
            ("keyboard", RAWKEYBOARD),
        ]


class InternalKeyboardMonitor:
    """
    Shared background Windows Raw Input listener that filters out all external keyboards
    and dispatches `InternalKeyEvent` only for the laptop's internal keyboard.
    """

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._callbacks: list[KeyCallback] = []
        self._device_cache: dict[int, tuple[bool, str]] = {}

        self._thread: threading.Thread | None = None
        self._hwnd: int | None = None
        self._ready_event = threading.Event()
        self._running = False
        self._wndproc_ref = None  # Keep GC reference to ctypes callback!

    @property
    def is_running(self) -> bool:
        with self._lock:
            return self._running and self._thread is not None and self._thread.is_alive()

    def subscribe(self, callback: KeyCallback) -> None:
        with self._lock:
            if callback not in self._callbacks:
                self._callbacks.append(callback)
        self.start()

    def unsubscribe(self, callback: KeyCallback) -> None:
        with self._lock:
            if callback in self._callbacks:
                self._callbacks.remove(callback)

    def start(self) -> bool:
        if sys.platform != "win32":
            return False

        with self._lock:
            if self._running and self._thread is not None and self._thread.is_alive():
                return True
            self._running = True
            self._ready_event.clear()
            self._thread = threading.Thread(
                target=self._message_loop,
                name="LOQ-RawInput-KBD",
                daemon=True,
            )
            self._thread.start()

        self._ready_event.wait(timeout=2.0)
        return self.is_running

    def stop(self) -> None:
        with self._lock:
            self._running = False
            hwnd = self._hwnd
            thread = self._thread

        if hwnd is not None and sys.platform == "win32":
            try:
                user32 = ctypes.WinDLL("user32", use_last_error=True)
                user32.PostMessageW.argtypes = [
                    wintypes.HWND,
                    wintypes.UINT,
                    wintypes.WPARAM,
                    wintypes.LPARAM,
                ]
                user32.PostMessageW(wintypes.HWND(hwnd), WM_CLOSE, 0, 0)
            except Exception as exc:
                logger.debug("Error posting WM_CLOSE to Raw Input window: %s", exc)

        if thread is not None and thread.is_alive():
            thread.join(timeout=1.5)

        with self._lock:
            self._thread = None
            self._hwnd = None
            self._device_cache.clear()
        logger.info("InternalKeyboardMonitor stopped cleanly.")

    def _classify_device(self, user32, h_device: int) -> tuple[bool, str]:
        """Lookup and cache whether `h_device` is the laptop's internal keyboard."""
        if not h_device:
            return False, ""
        cached = self._device_cache.get(h_device)
        if cached is not None:
            return cached

        sz = wintypes.UINT(0)
        res_sz = user32.GetRawInputDeviceInfoW(
            wintypes.HANDLE(h_device),
            RIDI_DEVICENAME,
            None,
            ctypes.byref(sz),
        )
        path = ""
        if res_sz != 0xFFFFFFFF and sz.value > 0:
            buf = ctypes.create_unicode_buffer(sz.value)
            res = user32.GetRawInputDeviceInfoW(
                wintypes.HANDLE(h_device),
                RIDI_DEVICENAME,
                buf,
                ctypes.byref(sz),
            )
            if res not in (0, 0xFFFFFFFF):
                path = buf.value

        if not path:
            logger.debug("Transient RawInput device name lookup failed for hDevice=%s; not caching.", h_device)
            return False, ""

        is_internal = is_internal_keyboard_path(path)
        self._device_cache[h_device] = (is_internal, path)
        logger.info(
            "RawInput keyboard detected [%s]: %s",
            "INTERNAL" if is_internal else "EXTERNAL (ignored)",
            path,
        )
        return is_internal, path

    def _dispatch(self, event: InternalKeyEvent) -> None:
        with self._lock:
            listeners = list(self._callbacks)
        for cb in listeners:
            try:
                cb(event)
            except Exception as exc:
                logger.error("Internal keyboard callback error: %s", exc)

    def _message_loop(self) -> None:
        user32 = ctypes.WinDLL("user32", use_last_error=True)
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

        # Configure 64-bit safe Win32 prototypes
        kernel32.GetModuleHandleW.argtypes = [wintypes.LPCWSTR]
        kernel32.GetModuleHandleW.restype = wintypes.HINSTANCE

        user32.DefWindowProcW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
        user32.DefWindowProcW.restype = LRESULT

        user32.RegisterClassExW.argtypes = [ctypes.POINTER(WNDCLASSEXW)]
        user32.RegisterClassExW.restype = wintypes.ATOM

        user32.CreateWindowExW.argtypes = [
            wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD,
            ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
            wintypes.HWND, wintypes.HMENU, wintypes.HINSTANCE, wintypes.LPVOID,
        ]
        user32.CreateWindowExW.restype = wintypes.HWND

        user32.DestroyWindow.argtypes = [wintypes.HWND]
        user32.DestroyWindow.restype = wintypes.BOOL

        user32.UnregisterClassW.argtypes = [wintypes.LPCWSTR, wintypes.HINSTANCE]
        user32.UnregisterClassW.restype = wintypes.BOOL

        user32.RegisterRawInputDevices.argtypes = [
            ctypes.POINTER(RAWINPUTDEVICE), wintypes.UINT, wintypes.UINT
        ]
        user32.RegisterRawInputDevices.restype = wintypes.BOOL

        user32.GetRawInputData.argtypes = [
            wintypes.HANDLE, wintypes.UINT, wintypes.LPVOID,
            ctypes.POINTER(wintypes.UINT), wintypes.UINT,
        ]
        user32.GetRawInputData.restype = wintypes.UINT

        user32.GetRawInputDeviceInfoW.argtypes = [
            wintypes.HANDLE, wintypes.UINT, wintypes.LPVOID, ctypes.POINTER(wintypes.UINT)
        ]
        user32.GetRawInputDeviceInfoW.restype = wintypes.UINT

        user32.GetMessageW.argtypes = [
            ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT
        ]
        user32.GetMessageW.restype = wintypes.BOOL

        user32.PostQuitMessage.argtypes = [ctypes.c_int]
        user32.PostQuitMessage.restype = None

        raw_buf = RAWINPUT_KBD()
        header_size = ctypes.sizeof(RAWINPUTHEADER)
        raw_size = ctypes.sizeof(RAWINPUT_KBD)

        def wnd_proc(hwnd, msg, wparam, lparam):
            if msg == WM_INPUT_DEVICE_CHANGE and wparam == GIDC_REMOVAL:
                # Evict removed hDevice so Windows handle reuse cannot misclassify a new keyboard
                self._device_cache.pop(int(lparam or 0), None)
                return 0
            if msg == WM_INPUT:
                cb_size = wintypes.UINT(raw_size)
                got = user32.GetRawInputData(
                    wintypes.HANDLE(lparam),
                    RID_INPUT,
                    ctypes.byref(raw_buf),
                    ctypes.byref(cb_size),
                    header_size,
                )
                if got != 0xFFFFFFFF and got >= header_size:
                    if raw_buf.header.dwType == RIM_TYPEKEYBOARD:
                        vk = int(raw_buf.keyboard.VKey)
                        # 0xFF is a Windows Raw Input sentinel (e.g. fake shift on numpad)
                        if vk != 0xFF and vk != 0:
                            h_dev = int(raw_buf.header.hDevice or 0)
                            is_internal, dev_path = self._classify_device(user32, h_dev)
                            if is_internal:
                                flags = int(raw_buf.keyboard.Flags)
                                is_down = (flags & RI_KEY_BREAK) == 0
                                is_e0 = (flags & RI_KEY_E0) != 0
                                self._dispatch(
                                    InternalKeyEvent(
                                        vk=vk,
                                        make_code=int(raw_buf.keyboard.MakeCode),
                                        is_down=is_down,
                                        is_e0=is_e0,
                                        device_path=dev_path,
                                    )
                                )
                return 0
            if msg == WM_CLOSE:
                user32.DestroyWindow(hwnd)
                return 0
            if msg == WM_DESTROY:
                user32.PostQuitMessage(0)
                return 0
            return user32.DefWindowProcW(hwnd, msg, wparam, lparam)

        self._wndproc_ref = WNDPROC(wnd_proc)
        hinstance = kernel32.GetModuleHandleW(None)
        class_name = f"LOQ_RawInput_Kbd_{id(self)}"

        wc = WNDCLASSEXW()
        wc.cbSize = ctypes.sizeof(WNDCLASSEXW)
        wc.lpfnWndProc = self._wndproc_ref
        wc.hInstance = hinstance
        wc.lpszClassName = class_name

        atom = user32.RegisterClassExW(ctypes.byref(wc))
        if not atom:
            logger.error("RegisterClassExW failed (err=%s).", ctypes.get_last_error())
            with self._lock:
                self._running = False
            self._ready_event.set()
            return

        hwnd = user32.CreateWindowExW(
            0, class_name, "LOQ_RawInput_Sink", 0,
            0, 0, 0, 0,
            HWND_MESSAGE, None, hinstance, None,
        )
        if not hwnd:
            logger.error("CreateWindowExW failed (err=%s).", ctypes.get_last_error())
            user32.UnregisterClassW(class_name, hinstance)
            with self._lock:
                self._running = False
            self._ready_event.set()
            return

        with self._lock:
            self._hwnd = int(hwnd)

        # Register for background keyboard Raw Input (usage_page=0x01 Generic Desktop, usage=0x06 Keyboard)
        rid = RAWINPUTDEVICE(0x01, 0x06, RIDEV_INPUTSINK | RIDEV_DEVNOTIFY, hwnd)
        if not user32.RegisterRawInputDevices(ctypes.byref(rid), 1, ctypes.sizeof(RAWINPUTDEVICE)):
            logger.error("RegisterRawInputDevices failed (err=%s).", ctypes.get_last_error())
            user32.DestroyWindow(hwnd)
            user32.UnregisterClassW(class_name, hinstance)
            with self._lock:
                self._running = False
                self._hwnd = None
            self._ready_event.set()
            return

        with self._lock:
            should_run = self._running

        logger.info("InternalKeyboardMonitor active (Win32 Raw Input — external keyboards ignored).")
        self._ready_event.set()

        msg = wintypes.MSG()
        try:
            while should_run:
                ret = user32.GetMessageW(ctypes.byref(msg), None, 0, 0)
                if ret <= 0:
                    break
                user32.TranslateMessage(ctypes.byref(msg))
                user32.DispatchMessageW(ctypes.byref(msg))
        finally:
            try:
                rid_remove = RAWINPUTDEVICE(0x01, 0x06, RIDEV_REMOVE, None)
                user32.RegisterRawInputDevices(ctypes.byref(rid_remove), 1, ctypes.sizeof(RAWINPUTDEVICE))
            except Exception:
                pass
            try:
                if hwnd:
                    user32.DestroyWindow(hwnd)
            except Exception:
                pass
            try:
                user32.UnregisterClassW(class_name, hinstance)
            except Exception:
                pass
            with self._lock:
                self._hwnd = None


_SHARED_MONITOR: InternalKeyboardMonitor | None = None
_SHARED_LOCK = threading.Lock()


def get_internal_keyboard_monitor() -> InternalKeyboardMonitor:
    """Return the process-wide shared InternalKeyboardMonitor singleton."""
    global _SHARED_MONITOR
    with _SHARED_LOCK:
        if _SHARED_MONITOR is None:
            _SHARED_MONITOR = InternalKeyboardMonitor()
        return _SHARED_MONITOR
