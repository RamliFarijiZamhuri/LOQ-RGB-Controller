//! Windows platform integrations and hardware telemetry sensors.

pub mod ambilight;
pub mod audio;
pub mod autostart;
pub mod hotkeys;
pub mod ipc;
pub mod power;
pub mod raw_input;
pub mod sysmon;
pub mod win_shell;

/// Encode a Rust UTF-8 string slice as a null-terminated UTF-16 buffer for Win32 `*W` APIs.
#[cfg(windows)]
pub(crate) fn to_wide(s: &str) -> Vec<u16> {
    use std::ffi::OsStr;
    use std::os::windows::ffi::OsStrExt;
    OsStr::new(s)
        .encode_wide()
        .chain(std::iter::once(0))
        .collect()
}
