//! Windows Raw Input internal keyboard filter (`\ACPI#` and `VID_048D` only).
//! External USB / Bluetooth keyboards and injected events (`hDevice == 0`) are ignored.

use windows::Win32::Foundation::HANDLE;
use windows::Win32::UI::Input::{GetRawInputDeviceInfoW, RIDI_DEVICENAME};

pub const INTERNAL_PATH_TOKENS: &[&str] = &["\\ACPI#", "VID_048D"];

pub fn is_internal_keyboard_path(device_path: &str) -> bool {
    if device_path.is_empty() {
        return false;
    }
    let upper = device_path.to_ascii_uppercase();
    INTERNAL_PATH_TOKENS.iter().any(|tok| upper.contains(tok))
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct InternalKeyEvent {
    pub vk: u16,
    pub make_code: u16,
    pub is_down: bool,
    pub is_e0: bool,
}

/// Resolve Raw Input device name for `hdevice` (returns `None` on injected/transient errors).
pub fn lookup_device_name(hdevice: HANDLE) -> Option<String> {
    if hdevice.is_invalid() || hdevice.0.is_null() {
        return None;
    }
    unsafe {
        let mut len = 0u32;
        if GetRawInputDeviceInfoW(Some(hdevice), RIDI_DEVICENAME, None, &mut len) == u32::MAX
            || len == 0
        {
            return None;
        }
        let mut buf = vec![0u16; len as usize + 1];
        let mut cap = buf.len() as u32;
        let got = GetRawInputDeviceInfoW(
            Some(hdevice),
            RIDI_DEVICENAME,
            Some(buf.as_mut_ptr().cast()),
            &mut cap,
        );
        if got == 0 || got == u32::MAX {
            return None;
        }
        let end = buf.iter().position(|&c| c == 0).unwrap_or(buf.len());
        Some(String::from_utf16_lossy(&buf[..end]))
    }
}
