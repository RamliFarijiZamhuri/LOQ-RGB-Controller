//! Single-instance guard using Windows Named Mutex + Named Pipe IPC (replaces TCP 49152).

use std::sync::mpsc::Sender;
use std::thread;

use windows::Win32::Storage::FileSystem::{ReadFile, WriteFile, PIPE_ACCESS_DUPLEX};
use windows::Win32::System::Pipes::{
    ConnectNamedPipe, CreateNamedPipeW, DisconnectNamedPipe, PeekNamedPipe, PIPE_READMODE_BYTE,
    PIPE_REJECT_REMOTE_CLIENTS, PIPE_TYPE_BYTE, PIPE_WAIT,
};

use crate::app_state::AppCommand;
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

use crate::platform::to_wide;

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

/// Single-instance Named Pipe server handling validated `SHOW`/`ON`/`OFF`/`TOGGLE`/`MODE:*`/`PROFILE:*`.
pub fn spawn_ipc_pipe_server(cmd_tx: Sender<AppCommand>) -> thread::JoinHandle<()> {
    thread::spawn(move || {
        let pipe_w = to_wide(PIPE_NAME);
        loop {
            let handle: HANDLE = unsafe {
                let h = CreateNamedPipeW(
                    PCWSTR(pipe_w.as_ptr()),
                    PIPE_ACCESS_DUPLEX,
                    PIPE_TYPE_BYTE | PIPE_READMODE_BYTE | PIPE_WAIT | PIPE_REJECT_REMOTE_CLIENTS,
                    4,
                    256,
                    256,
                    0,
                    None,
                );
                if h.is_invalid() {
                    thread::sleep(std::time::Duration::from_millis(500));
                    continue;
                }
                h
            };

            let connected = unsafe { ConnectNamedPipe(handle, None).is_ok() };
            if connected {
                // Bounded wait so a silent/hung local client can never stall future IPC commands.
                let deadline = std::time::Instant::now() + std::time::Duration::from_millis(500);
                let mut avail = 0u32;
                let mut ready = false;
                while std::time::Instant::now() < deadline {
                    if unsafe {
                        PeekNamedPipe(handle, None, 0, None, Some(&mut avail), None).is_ok()
                    } {
                        if avail > 0 {
                            ready = true;
                            break;
                        }
                    } else {
                        break;
                    }
                    thread::sleep(std::time::Duration::from_millis(10));
                }

                let mut buf = [0u8; 160];
                let mut read = 0u32;
                let ok_read = ready
                    && unsafe { ReadFile(handle, Some(&mut buf), Some(&mut read), None).is_ok() };
                let reply = if ok_read && read > 0 {
                    let line = String::from_utf8_lossy(&buf[..read as usize]);
                    if let Some((verb, arg)) = parse_ipc_command(&line) {
                        let dispatched = match verb.as_str() {
                            "SHOW" => cmd_tx.send(AppCommand::ShowWindow).is_ok(),
                            "TOGGLE" => cmd_tx.send(AppCommand::ToggleOff).is_ok(),
                            "OFF" => cmd_tx.send(AppCommand::SelectProfile("off".into())).is_ok(),
                            "ON" => cmd_tx.send(AppCommand::TurnOn).is_ok(),
                            "MODE" => cmd_tx.send(AppCommand::SelectMode(arg)).is_ok(),
                            "PROFILE" => cmd_tx.send(AppCommand::SelectProfile(arg)).is_ok(),
                            _ => false,
                        };
                        if dispatched {
                            "OK\n"
                        } else {
                            "ERR\n"
                        }
                    } else {
                        "ERR\n"
                    }
                } else {
                    "ERR\n"
                };
                let mut written = 0u32;
                let _ =
                    unsafe { WriteFile(handle, Some(reply.as_bytes()), Some(&mut written), None) };
            }
            unsafe {
                let _ = DisconnectNamedPipe(handle);
                let _ = windows::Win32::Foundation::CloseHandle(handle);
            }
        }
    })
}
