"""
Single-instance guard combining a Windows Kernel Named Mutex (`CreateMutexW`)
with a lightweight local TCP socket listener (`127.0.0.1:49152`).

Flow:
1. Primary instance acquires the OS Named Mutex (`ERROR_ALREADY_EXISTS` not set)
   and starts a tiny non-blocking socket listener on `127.0.0.1:49152`.
2. When a second `.exe` / `main.py` launch occurs, `CreateMutexW` detects
   `ERROR_ALREADY_EXISTS`, connects to `127.0.0.1:49152`, sends `b"SHOW\\n"`,
   and exits immediately (`sys.exit(0)`).
3. The primary instance receives `"SHOW"` and invokes its callback to bring the
   hidden background GUI window back to the foreground thread-safely.
"""

from __future__ import annotations

import ctypes
import logging
import socket
import sys
import threading
from typing import Callable

logger = logging.getLogger(__name__)

MUTEX_NAME = "Local\\LOQ_RGB_Controller_SingleInstance_v1"
IPC_HOST = "127.0.0.1"
IPC_PORT = 49152
ERROR_ALREADY_EXISTS = 183


class SingleInstanceGuard:
    """Ensures a single background instance and wakes its GUI on secondary launches."""

    def __init__(
        self,
        on_show_requested: Callable[[], None] | None = None,
        mutex_name: str = MUTEX_NAME,
        host: str = IPC_HOST,
        port: int = IPC_PORT,
    ) -> None:
        self._on_show_requested = on_show_requested
        self._mutex_name = mutex_name
        self._host = host
        self._port = int(port)

        self._mutex_handle: int | None = None
        self._server_sock: socket.socket | None = None
        self._thread: threading.Thread | None = None
        self._stop_event = threading.Event()
        self._acquired = False

    def set_show_callback(self, callback: Callable[[], None]) -> None:
        self._on_show_requested = callback

    def notify_existing_instance(self) -> bool:
        """Connect to the primary instance on 127.0.0.1:port and send SHOW."""
        try:
            with socket.create_connection((self._host, self._port), timeout=0.6) as sock:
                sock.sendall(b"SHOW\n")
            logger.info("Sent SHOW command to existing instance on %s:%d.", self._host, self._port)
            return True
        except OSError as exc:
            logger.debug("Could not reach existing instance socket (%s:%d): %s", self._host, self._port, exc)
            return False

    def _acquire_os_mutex(self) -> bool:
        """Acquire Windows Named Mutex. Returns False if ERROR_ALREADY_EXISTS."""
        if sys.platform != "win32":
            return True

        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.CreateMutexW.argtypes = [ctypes.c_void_p, ctypes.c_bool, ctypes.c_wchar_p]
        kernel32.CreateMutexW.restype = ctypes.c_void_p

        handle = kernel32.CreateMutexW(None, False, self._mutex_name)
        last_err = ctypes.get_last_error()

        if not handle:
            logger.warning("CreateMutexW failed (err=%s); continuing.", last_err)
            return True

        if last_err == ERROR_ALREADY_EXISTS:
            kernel32.CloseHandle(ctypes.c_void_p(handle))
            return False

        self._mutex_handle = int(handle)
        return True

    def _release_os_mutex(self) -> None:
        if self._mutex_handle is not None and sys.platform == "win32":
            try:
                kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
                kernel32.CloseHandle(ctypes.c_void_p(self._mutex_handle))
            except Exception:
                pass
            finally:
                self._mutex_handle = None

    def acquire(self) -> bool:
        """
        Try to become the primary instance and bind the local IPC socket.
        Returns True if primary; returns False if another instance is already running
        (after signaling it with `"SHOW"`).
        """
        if not self._acquire_os_mutex():
            self.notify_existing_instance()
            return False

        # Bind lightweight local-only IPC socket on 127.0.0.1:49152
        srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            srv.bind((self._host, self._port))
            srv.listen(4)
            srv.settimeout(0.25)
            self._server_sock = srv
        except OSError as exc:
            srv.close()
            logger.warning("Local IPC socket bind failed on %s:%d (%s).", self._host, self._port, exc)
            self._server_sock = None

        self._acquired = True
        self._stop_event.clear()

        if self._server_sock is not None:
            self._thread = threading.Thread(
                target=self._serve_loop,
                name="LOQ-IPC-Socket",
                daemon=True,
            )
            self._thread.start()
            logger.info("Single-instance IPC listening on %s:%d.", self._host, self._port)

        return True

    def _serve_loop(self) -> None:
        srv = self._server_sock
        if srv is None:
            return

        while not self._stop_event.is_set():
            try:
                conn, _addr = srv.accept()
            except socket.timeout:
                continue
            except OSError:
                break

            try:
                conn.settimeout(0.5)
                data = conn.recv(64)
                cmd = data.decode("utf-8", errors="ignore").strip().upper()
                if cmd == "SHOW" and not self._stop_event.is_set():
                    cb = self._on_show_requested
                    if cb is not None:
                        cb()
            except Exception as exc:
                logger.debug("IPC client handling error: %s", exc)
            finally:
                try:
                    conn.close()
                except Exception:
                    pass

    def release(self) -> None:
        """Stop the IPC socket thread cleanly and release the OS mutex."""
        self._stop_event.set()

        srv = self._server_sock
        self._server_sock = None
        if srv is not None:
            try:
                srv.close()
            except Exception:
                pass

        thread = self._thread
        self._thread = None
        if thread is not None and thread.is_alive():
            thread.join(timeout=1.5)

        self._release_os_mutex()
        self._acquired = False
