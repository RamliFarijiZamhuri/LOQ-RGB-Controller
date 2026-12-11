"""
Windows Startup (Run on Login) Registry helper for Lenovo LOQ 4-Zone RGB Controller.

Registers/removes the application in `HKCU\\Software\\Microsoft\\Windows\\CurrentVersion\\Run`
with the `--minimized` flag so it launches silently in the background on Windows restart
without requiring Administrator privileges.
"""

from __future__ import annotations

import logging
import sys
from pathlib import Path

from core.paths import get_bundle_dir, is_frozen

logger = logging.getLogger(__name__)

RUN_REG_PATH = r"Software\Microsoft\Windows\CurrentVersion\Run"
APP_REG_NAME = "LOQ-RGB-Controller"


def get_startup_command() -> str:
    """
    Build the exact command line written to HKCU\\...\\Run:
    - Frozen (.exe): `"C:\\path\\to\\LOQ-RGB-Controller.exe" --minimized`
    - Dev (Python):  `"C:\\path\\to\\pythonw.exe" "C:\\path\\to\\main.py" --minimized`
    """
    if is_frozen():
        exe_path = Path(sys.executable).resolve()
        return f'"{exe_path}" --minimized'

    py_exe = Path(sys.executable).resolve()
    pyw_exe = py_exe.with_name("pythonw.exe")
    runner = pyw_exe if pyw_exe.is_file() else py_exe
    main_script = (get_bundle_dir() / "main.py").resolve()
    return f'"{runner}" "{main_script}" --minimized'


def is_autostart_enabled(reg_name: str = APP_REG_NAME) -> bool:
    """Return True if our startup entry currently exists in HKCU\\...\\Run."""
    if sys.platform != "win32":
        return False
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_REG_PATH, 0, winreg.KEY_READ) as key:
            val, _reg_type = winreg.QueryValueEx(key, reg_name)
            return bool(isinstance(val, str) and val.strip())
    except FileNotFoundError:
        return False
    except OSError as exc:
        logger.debug("Could not read startup registry key: %s", exc)
        return False


def set_autostart(enabled: bool, reg_name: str = APP_REG_NAME) -> tuple[bool, str]:
    """
    Enable or disable silent Windows auto-start in HKCU\\...\\Run.
    Returns (success, detail_message).
    """
    if sys.platform != "win32":
        return False, "Auto-start is only supported on Windows."

    import winreg

    try:
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            RUN_REG_PATH,
            0,
            winreg.KEY_SET_VALUE | winreg.KEY_READ,
        ) as key:
            if enabled:
                cmd = get_startup_command()
                winreg.SetValueEx(key, reg_name, 0, winreg.REG_SZ, cmd)
                logger.info("Enabled Start with Windows: %s", cmd)
                return True, cmd
            else:
                try:
                    winreg.DeleteValue(key, reg_name)
                    logger.info("Disabled Start with Windows (%s).", reg_name)
                except FileNotFoundError:
                    pass
                return True, "Disabled"
    except OSError as exc:
        logger.error("Failed to update Start with Windows registry: %s", exc)
        return False, str(exc)
