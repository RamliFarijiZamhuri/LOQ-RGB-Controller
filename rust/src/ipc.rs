#![allow(dead_code)]
//! Single-instance guard using Windows Named Mutex + Named Pipe IPC (replaces TCP 49152).

use std::ffi::OsStr;
use std::os::windows::ffi::OsStrExt;

use windows::core::PCWSTR;
use windows::Win32::Foundation::{CloseHandle, GetLastError, ERROR_ALREADY_EXISTS, HANDLE};
use windows::Win32::System::Threading::CreateMutexW;

pub const MUTEX_NAME: &str = "Local\\LOQ_RGB_Controller_SingleInstance_v1";
pub const PIPE_NAME: &str = r"\\.\pipe\LOQ-RGB-Controller-IPC-v1";

pub fn is_valid_ipc_arg(arg: &str) -> bool {
    let len = arg.len();
    (1..=64).contains(&len)
        && arg
            .bytes()
            .all(|b| b.is_ascii_alphanumeric() || b == b'_' || b == b'-')
}

/// Strictly parse an incoming IPC command line into `(VERB, ARG)` or `None` if untrusted.
pub fn parse_ipc_command(raw: &str) -> Option<(String, String)> {
    let text = raw.trim();
    if text.is_empty() || text.len() > 96 {
        return None;
    }
    if let Some((verb, arg)) = text.split_once(':') {
        let v = verb.trim().to_ascii_uppercase();
        let a = arg.trim();
        if matches!(v.as_str(), "PROFILE" | "MODE") && is_valid_ipc_arg(a) {
            return Some((v, a.to_string()));
        }
        return None;
    }
    let v = text.to_ascii_uppercase();
    if matches!(v.as_str(), "SHOW" | "ON" | "OFF" | "TOGGLE") {
        return Some((v, String::new()));
    }
    None
}

fn to_wide(s: &str) -> Vec<u16> {
    OsStr::new(s).encode_wide().chain(Some(0)).collect()
}

pub struct InstanceMutex(HANDLE);

impl InstanceMutex {
    /// Acquire the OS named mutex; returns `Ok(None)` when another instance already owns it.
    pub fn try_acquire(name: &str) -> anyhow::Result<Option<Self>> {
        let wide = to_wide(name);
        unsafe {
            let handle = CreateMutexW(None, false, PCWSTR(wide.as_ptr()))?;
            if GetLastError() == ERROR_ALREADY_EXISTS {
                let _ = CloseHandle(handle);
                return Ok(None);
            }
            Ok(Some(Self(handle)))
        }
    }
}

impl Drop for InstanceMutex {
    fn drop(&mut self) {
        unsafe {
            let _ = CloseHandle(self.0);
        }
    }
}

/// Send a validated command over the Named Pipe to an already-running primary instance.
pub fn send_pipe_command(pipe_name: &str, command: &str) -> bool {
    let Some((verb, arg)) = parse_ipc_command(command) else {
        return false;
    };
    let payload = if arg.is_empty() {
        format!("{verb}\n")
    } else {
        format!("{verb}:{arg}\n")
    };
    use std::io::{Read, Write};
    let Ok(mut file) = std::fs::OpenOptions::new()
        .read(true)
        .write(true)
        .open(pipe_name)
    else {
        return false;
    };
    if file.write_all(payload.as_bytes()).is_err() {
        return false;
    }
    let mut reply = [0u8; 32];
    let n = file.read(&mut reply).unwrap_or(0);
    String::from_utf8_lossy(&reply[..n])
        .trim()
        .eq_ignore_ascii_case("OK")
}
