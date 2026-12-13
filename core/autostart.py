"""
Windows Startup (Run on Login) helper for Lenovo LOQ 4-Zone RGB Controller.

Uses a per-user Windows Task Scheduler `ONLOGON` task (`/RL LIMITED`, no Administrator
privileges required) to bypass Windows 11's ~10-second `HKCU\\...\\Run` Explorer startup
delay so keyboard lighting activates within ~2-4 seconds of desktop login.

Falls back cleanly to `HKCU\\Software\\Microsoft\\Windows\\CurrentVersion\\Run` if
Task Scheduler is unavailable or restricted by policy.
"""

from __future__ import annotations

import logging
import subprocess
import sys
import tempfile
from pathlib import Path
from xml.sax.saxutils import escape as _xml_escape

from core.paths import get_bundle_dir, is_frozen

logger = logging.getLogger(__name__)

RUN_REG_PATH = r"Software\Microsoft\Windows\CurrentVersion\Run"
APP_REG_NAME = "LOQ-RGB-Controller"
TASK_NAME = "LOQ-RGB-Controller-AutoStart"
_CREATE_NO_WINDOW = 0x08000000


def get_startup_command_parts() -> tuple[str, str]:
    """Return `(executable, arguments)` for silent Windows startup without quoting ambiguity."""
    if is_frozen():
        exe_path = str(Path(sys.executable).resolve())
        return exe_path, "--minimized"

    py_exe = Path(sys.executable).resolve()
    pyw_exe = py_exe.with_name("pythonw.exe")
    runner = str(pyw_exe if pyw_exe.is_file() else py_exe)
    main_script = str((get_bundle_dir() / "main.py").resolve())
    return runner, f'"{main_script}" --minimized'


def get_startup_command() -> str:
    """
    Build the exact command line registered for silent Windows startup:
    - Frozen (.exe): `"C:\\path\\to\\LOQ-RGB-Controller.exe" --minimized`
    - Dev (Python):  `"C:\\path\\to\\pythonw.exe" "C:\\path\\to\\main.py" --minimized`
    """
    exe, args = get_startup_command_parts()
    return f'"{exe}" {args}'.strip()


def _build_task_xml(command: str, arguments: str) -> str:
    """Build a per-user ONLOGON Task Scheduler XML with separate Command and Arguments."""
    cmd_xml = _xml_escape(command)
    args_xml = _xml_escape(arguments)
    return (
        '<?xml version="1.0" encoding="UTF-16"?>\n'
        '<Task version="1.2" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">\n'
        '  <Triggers>\n'
        '    <LogonTrigger>\n'
        '      <Enabled>true</Enabled>\n'
        '    </LogonTrigger>\n'
        '  </Triggers>\n'
        '  <Principals>\n'
        '    <Principal id="Author">\n'
        '      <LogonType>InteractiveToken</LogonType>\n'
        '      <RunLevel>LeastPrivilege</RunLevel>\n'
        '    </Principal>\n'
        '  </Principals>\n'
        '  <Settings>\n'
        '    <MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>\n'
        '    <DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>\n'
        '    <StopIfGoingOnBatteries>false</StopIfGoingOnBatteries>\n'
        '    <ExecutionTimeLimit>PT0S</ExecutionTimeLimit>\n'
        '    <Enabled>true</Enabled>\n'
        '  </Settings>\n'
        '  <Actions Context="Author">\n'
        '    <Exec>\n'
        f'      <Command>{cmd_xml}</Command>\n'
        f'      <Arguments>{args_xml}</Arguments>\n'
        '    </Exec>\n'
        '  </Actions>\n'
        '</Task>\n'
    )


def _run_schtasks(args: list[str]) -> tuple[bool, str]:
    """Run schtasks.exe silently without flashing a console window."""
    try:
        proc = subprocess.run(
            ["schtasks.exe", *args],
            capture_output=True,
            text=True,
            timeout=6.0,
            creationflags=_CREATE_NO_WINDOW,
        )
        output = (proc.stdout or proc.stderr or "").strip()
        return proc.returncode == 0, output
    except Exception as exc:
        return False, str(exc)


def _is_task_enabled(task_name: str = TASK_NAME) -> bool:
    ok, _ = _run_schtasks(["/Query", "/TN", task_name])
    return ok


def _set_task(enabled: bool, cmd: str = "", task_name: str = TASK_NAME) -> tuple[bool, str]:
    if enabled:
        exe, args = get_startup_command_parts()
        xml_content = _build_task_xml(exe, args)
        tmp_path: Path | None = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="wb", suffix=".xml", delete=False
            ) as tmp:
                tmp.write(xml_content.encode("utf-16"))
                tmp_path = Path(tmp.name)
            return _run_schtasks(["/Create", "/F", "/TN", task_name, "/XML", str(tmp_path)])
        except Exception as exc:
            return False, str(exc)
        finally:
            if tmp_path is not None:
                try:
                    tmp_path.unlink(missing_ok=True)
                except OSError:
                    pass
    if not _is_task_enabled(task_name):
        return True, "Not present"
    return _run_schtasks(["/Delete", "/F", "/TN", task_name])


def _is_registry_enabled(reg_name: str = APP_REG_NAME) -> bool:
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


def _set_registry(enabled: bool, cmd: str = "", reg_name: str = APP_REG_NAME) -> tuple[bool, str]:
    import winreg

    try:
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            RUN_REG_PATH,
            0,
            winreg.KEY_SET_VALUE | winreg.KEY_READ,
        ) as key:
            if enabled:
                winreg.SetValueEx(key, reg_name, 0, winreg.REG_SZ, cmd)
                return True, cmd
            try:
                winreg.DeleteValue(key, reg_name)
            except FileNotFoundError:
                pass
            return True, "Disabled"
    except OSError as exc:
        return False, str(exc)


def is_autostart_enabled(reg_name: str = APP_REG_NAME) -> bool:
    """Return True if startup is enabled via Task Scheduler or HKCU\\...\\Run."""
    if sys.platform != "win32":
        return False
    return _is_task_enabled(TASK_NAME) or _is_registry_enabled(reg_name)


def set_autostart(enabled: bool, reg_name: str = APP_REG_NAME) -> tuple[bool, str]:
    """
    Enable or disable fast silent Windows auto-start.
    Prefers per-user Task Scheduler (`ONLOGON`, zero 10s Explorer delay), with
    automatic fallback to `HKCU\\...\\Run` if Task Scheduler is unavailable.
    Returns (success, detail_message).
    """
    if sys.platform != "win32":
        return False, "Auto-start is only supported on Windows."

    if enabled:
        cmd = get_startup_command()
        task_ok, task_out = _set_task(True, cmd=cmd, task_name=TASK_NAME)
        if task_ok:
            # Remove legacy HKCU\...\Run entry so Windows never launches twice
            _set_registry(False, reg_name=reg_name)
            logger.info("Enabled fast Start with Windows (Task Scheduler ONLOGON): %s", cmd)
            return True, cmd

        logger.warning("Task Scheduler ONLOGON setup failed (%s); falling back to HKCU Run.", task_out)
        reg_ok, reg_out = _set_registry(True, cmd=cmd, reg_name=reg_name)
        if reg_ok:
            logger.info("Enabled Start with Windows (HKCU Run fallback): %s", cmd)
            return True, cmd
        logger.error("Failed to enable Start with Windows: %s", reg_out)
        return False, reg_out

    task_ok, task_out = _set_task(False, task_name=TASK_NAME)
    reg_ok, reg_out = _set_registry(False, reg_name=reg_name)
    if task_ok and reg_ok:
        logger.info("Disabled Start with Windows.")
        return True, "Disabled"
    err = task_out if not task_ok else reg_out
    logger.error("Failed to disable Start with Windows: %s", err)
    return False, err
