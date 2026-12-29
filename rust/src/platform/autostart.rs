//! Fast non-admin Windows auto-start matching Python behavior exactly:
//! Primary: Task Scheduler `ONLOGON` (`LOQ-RGB-Controller-AutoStart`)
//! Fallback: `HKCU\Software\Microsoft\Windows\CurrentVersion\Run` (`LOQ-RGB-Controller`).

use std::os::windows::process::CommandExt;
use std::path::Path;
use std::process::Command;

use windows::core::PCWSTR;
use windows::Win32::System::Registry::{
    RegCloseKey, RegDeleteValueW, RegOpenKeyExW, RegQueryValueExW, RegSetValueExW, HKEY,
    HKEY_CURRENT_USER, KEY_READ, KEY_SET_VALUE, REG_SZ,
};

pub const TASK_NAME: &str = "LOQ-RGB-Controller-AutoStart";
pub const RUN_REG_PATH: &str = r"Software\Microsoft\Windows\CurrentVersion\Run";
pub const APP_REG_NAME: &str = "LOQ-RGB-Controller";
const CREATE_NO_WINDOW: u32 = 0x0800_0000;

fn xml_escape(s: &str) -> String {
    s.replace('&', "&amp;")
        .replace('<', "&lt;")
        .replace('>', "&gt;")
        .replace('"', "&quot;")
        .replace('\'', "&apos;")
}

pub fn build_task_xml(exe: &str, args: &str) -> String {
    format!(
        "<?xml version=\"1.0\" encoding=\"UTF-16\"?>\n\
         <Task version=\"1.2\" xmlns=\"http://schemas.microsoft.com/windows/2004/02/mit/task\">\n\
           <Triggers><LogonTrigger><Enabled>true</Enabled></LogonTrigger></Triggers>\n\
           <Principals><Principal id=\"Author\"><LogonType>InteractiveToken</LogonType><RunLevel>LeastPrivilege</RunLevel></Principal></Principals>\n\
           <Settings>\n\
             <MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>\n\
             <DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>\n\
             <StopIfGoingOnBatteries>false</StopIfGoingOnBatteries>\n\
             <ExecutionTimeLimit>PT0S</ExecutionTimeLimit>\n\
             <Enabled>true</Enabled>\n\
           </Settings>\n\
           <Actions Context=\"Author\"><Exec><Command>{}</Command><Arguments>{}</Arguments></Exec></Actions>\n\
         </Task>\n",
        xml_escape(exe),
        xml_escape(args)
    )
}

/// Abstract OS operations so the Task Scheduler -> Run key fallback logic is unit-testable.
pub trait AutostartOps {
    fn set_task(&mut self, enabled: bool, exe: &str, args: &str) -> Result<(), String>;
    fn set_registry(&mut self, enabled: bool, cmd: &str) -> Result<(), String>;
    fn is_task_enabled(&self) -> bool;
    fn is_registry_enabled(&self) -> bool;
}

pub fn apply_autostart<O: AutostartOps>(
    ops: &mut O,
    enabled: bool,
    exe: &Path,
) -> Result<&'static str, String> {
    let exe_str = exe.to_string_lossy();
    let args = "--minimized";
    let cmd = format!("\"{exe_str}\" {args}");
    if enabled {
        if ops.set_task(true, &exe_str, args).is_ok() {
            // Remove legacy Run key entry so Windows never launches twice on upgrade.
            let _ = ops.set_registry(false, "");
            return Ok("task_scheduler");
        }
        ops.set_registry(true, &cmd)?;
        return Ok("registry_fallback");
    }
    let task_res = ops.set_task(false, "", "");
    let reg_res = ops.set_registry(false, "");
    task_res.and(reg_res).map(|()| "disabled")
}

use crate::platform::to_wide;

pub struct WindowsAutostartOps;

impl AutostartOps for WindowsAutostartOps {
    fn set_task(&mut self, enabled: bool, exe: &str, args: &str) -> Result<(), String> {
        if enabled {
            let xml = build_task_xml(exe, args);
            let mut utf16 = Vec::with_capacity(xml.len() * 2 + 2);
            utf16.extend_from_slice(&[0xFF, 0xFE]); // UTF-16 LE BOM
            for unit in xml.encode_utf16() {
                utf16.extend_from_slice(&unit.to_le_bytes());
            }
            let dir = crate::config::app_data_dir();
            std::fs::create_dir_all(&dir).map_err(|e| e.to_string())?;
            let tmp = dir.join(format!(".autostart-{}.xml", std::process::id()));
            let _ = std::fs::remove_file(&tmp);
            {
                use std::io::Write;
                let mut f = std::fs::OpenOptions::new()
                    .write(true)
                    .create_new(true)
                    .open(&tmp)
                    .map_err(|e| e.to_string())?;
                f.write_all(&utf16).map_err(|e| e.to_string())?;
            }
            let status = Command::new("schtasks.exe")
                .args(["/Create", "/F", "/TN", TASK_NAME, "/XML"])
                .arg(&tmp)
                .creation_flags(CREATE_NO_WINDOW)
                .status();
            let _ = std::fs::remove_file(&tmp);
            match status {
                Ok(s) if s.success() => Ok(()),
                Ok(s) => Err(format!("schtasks exit {s}")),
                Err(e) => Err(e.to_string()),
            }
        } else {
            if !self.is_task_enabled() {
                return Ok(());
            }
            let status = Command::new("schtasks.exe")
                .args(["/Delete", "/F", "/TN", TASK_NAME])
                .creation_flags(CREATE_NO_WINDOW)
                .status()
                .map_err(|e| e.to_string())?;
            if status.success() {
                Ok(())
            } else {
                Err(format!("schtasks delete exit {status}"))
            }
        }
    }

    fn set_registry(&mut self, enabled: bool, cmd: &str) -> Result<(), String> {
        let subkey = to_wide(RUN_REG_PATH);
        let value_name = to_wide(APP_REG_NAME);
        let mut hkey = HKEY::default();
        unsafe {
            RegOpenKeyExW(
                HKEY_CURRENT_USER,
                PCWSTR(subkey.as_ptr()),
                Some(0),
                KEY_SET_VALUE | KEY_READ,
                &mut hkey,
            )
            .ok()
            .map_err(|e| e.to_string())?;
            let res = if enabled {
                let data = to_wide(cmd);
                let bytes = std::slice::from_raw_parts(data.as_ptr().cast::<u8>(), data.len() * 2);
                RegSetValueExW(
                    hkey,
                    PCWSTR(value_name.as_ptr()),
                    Some(0),
                    REG_SZ,
                    Some(bytes),
                )
                .ok()
                .map_err(|e| e.to_string())
            } else {
                let _ = RegDeleteValueW(hkey, PCWSTR(value_name.as_ptr()));
                Ok(())
            };
            let _ = RegCloseKey(hkey);
            res
        }
    }

    fn is_task_enabled(&self) -> bool {
        Command::new("schtasks.exe")
            .args(["/Query", "/TN", TASK_NAME])
            .creation_flags(CREATE_NO_WINDOW)
            .status()
            .is_ok_and(|s| s.success())
    }

    fn is_registry_enabled(&self) -> bool {
        let subkey = to_wide(RUN_REG_PATH);
        let value_name = to_wide(APP_REG_NAME);
        let mut hkey = HKEY::default();
        unsafe {
            if RegOpenKeyExW(
                HKEY_CURRENT_USER,
                PCWSTR(subkey.as_ptr()),
                Some(0),
                KEY_READ,
                &mut hkey,
            )
            .is_err()
            {
                return false;
            }
            let mut size = 0u32;
            let ok = RegQueryValueExW(
                hkey,
                PCWSTR(value_name.as_ptr()),
                None,
                None,
                None,
                Some(&mut size),
            )
            .is_ok()
                && size > 2;
            let _ = RegCloseKey(hkey);
            ok
        }
    }
}
