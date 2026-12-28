//! Lenovo LOQ Gen 10/11 24-Zone USB-IF HID LampArray driver (65-byte Feature Reports).

use super::base::{brightness_level_to_scale, scale_rgb, Rgb, VENDOR_ID};
use super::transport::HidDeviceInfo;

pub const LAMP_ARRAY_USAGE_PAGE: u16 = 0x0059;
pub const LAMP_ARRAY_USAGE: u16 = 0x0001;
pub const LAMP_ARRAY_ZONE_COUNT: usize = 24;
pub const LAMP_ARRAY_PACKET_SIZE: usize = 65;

pub const REPORT_ID_MULTI_UPDATE: u8 = 0x04;
pub const REPORT_ID_RANGE_UPDATE: u8 = 0x05;
pub const REPORT_ID_CONTROL: u8 = 0x06;

pub const LIGHTING_PROVIDERS_PATH: &str = r"Software\Microsoft\Lighting\Providers";
pub const LIGHTING_DEVICES_PATH: &str = r"Software\Microsoft\Lighting\Devices";
pub const WINDOWS_LIGHTING_PROVIDER: &str = "WindowsLighting";

pub const DYNAMIC_LIGHTING_HINT: &str =
    "24-Zone LampArray blocked — drag 'Dynamic Lighting Background Controller' above 'Legion Lighting Controller' (or turn Dynamic Lighting Off) in Windows Settings and quit Legion Space";

/// Returns the numeric slot name (e.g. `"2"`) to swap with slot `"1"` so `WindowsLighting`
/// becomes priority #1, or `None` if already #1, missing, or slot `"1"` does not exist.
pub(crate) fn find_windows_lighting_slot(values: &[(String, String)]) -> Option<String> {
    let has_slot_1 = values.iter().any(|(k, _)| k == "1");
    if !has_slot_1 {
        return None;
    }
    values
        .iter()
        .find(|(k, v)| {
            !k.is_empty() && k.bytes().all(|b| b.is_ascii_digit()) && v == WINDOWS_LIGHTING_PROVIDER
        })
        .map(|(k, _)| k.clone())
        .filter(|k| k != "1")
}

#[cfg(windows)]
fn to_wide(s: &str) -> Vec<u16> {
    use std::ffi::OsStr;
    use std::os::windows::ffi::OsStrExt;
    OsStr::new(s)
        .encode_wide()
        .chain(std::iter::once(0))
        .collect()
}

#[cfg(windows)]
fn decode_utf16_bytes(bytes: &[u8]) -> String {
    let words: Vec<u16> = bytes
        .as_chunks::<2>()
        .0
        .iter()
        .map(|&c| u16::from_le_bytes(c))
        .collect();
    let end = words.iter().position(|&w| w == 0).unwrap_or(words.len());
    String::from_utf16_lossy(&words[..end])
}

#[cfg(windows)]
fn promote_in_providers_key(subkey: &str) -> bool {
    use windows::core::{PCWSTR, PWSTR};
    use windows::Win32::Foundation::{ERROR_NO_MORE_ITEMS, ERROR_SUCCESS};
    use windows::Win32::System::Registry::{
        RegCloseKey, RegEnumValueW, RegOpenKeyExW, RegSetValueExW, HKEY, HKEY_CURRENT_USER,
        KEY_READ, KEY_SET_VALUE, REG_EXPAND_SZ, REG_SZ, REG_VALUE_TYPE,
    };

    let wide_subkey = to_wide(subkey);
    let mut hkey = HKEY::default();
    let open_res = unsafe {
        RegOpenKeyExW(
            HKEY_CURRENT_USER,
            PCWSTR(wide_subkey.as_ptr()),
            Some(0),
            KEY_READ | KEY_SET_VALUE,
            &mut hkey,
        )
    };
    if open_res.is_err() {
        return false;
    }

    let mut raw_values: Vec<(String, u32, Vec<u8>)> = Vec::new();
    let mut idx = 0u32;
    loop {
        let mut name_buf = vec![0u16; 256];
        let mut name_len = name_buf.len() as u32;
        let mut val_type = 0u32;
        let mut data_len = 0u32;
        let probe = unsafe {
            RegEnumValueW(
                hkey,
                idx,
                Some(PWSTR(name_buf.as_mut_ptr())),
                &mut name_len,
                None,
                Some(&mut val_type),
                None,
                Some(&mut data_len),
            )
        };
        if probe == ERROR_NO_MORE_ITEMS {
            break;
        }
        if probe != ERROR_SUCCESS {
            idx += 1;
            continue;
        }
        let mut data_buf = vec![0u8; data_len as usize];
        name_len = name_buf.len() as u32;
        let read_res = unsafe {
            RegEnumValueW(
                hkey,
                idx,
                Some(PWSTR(name_buf.as_mut_ptr())),
                &mut name_len,
                None,
                Some(&mut val_type),
                Some(data_buf.as_mut_ptr()),
                Some(&mut data_len),
            )
        };
        idx += 1;
        if read_res != ERROR_SUCCESS {
            continue;
        }
        data_buf.truncate(data_len as usize);
        let name = String::from_utf16_lossy(&name_buf[..name_len as usize]);
        raw_values.push((name, val_type, data_buf));
    }

    let decoded: Vec<(String, String)> = raw_values
        .iter()
        .filter_map(|(k, t, b)| {
            let vt = REG_VALUE_TYPE(*t);
            if vt == REG_SZ || vt == REG_EXPAND_SZ {
                Some((k.clone(), decode_utf16_bytes(b)))
            } else {
                None
            }
        })
        .collect();

    let Some(win_slot) = find_windows_lighting_slot(&decoded) else {
        unsafe {
            let _ = RegCloseKey(hkey);
        }
        return false;
    };

    let Some((_, old_type, old_bytes)) = raw_values.iter().find(|(k, _, _)| k == "1") else {
        unsafe {
            let _ = RegCloseKey(hkey);
        }
        return false;
    };
    let Some((_, win_type, win_bytes)) = raw_values.iter().find(|(k, _, _)| k == &win_slot) else {
        unsafe {
            let _ = RegCloseKey(hkey);
        }
        return false;
    };

    let slot1_w = to_wide("1");
    let win_slot_w = to_wide(&win_slot);
    unsafe {
        let r1 = RegSetValueExW(
            hkey,
            PCWSTR(slot1_w.as_ptr()),
            Some(0),
            REG_VALUE_TYPE(*win_type),
            Some(win_bytes),
        );
        let r2 = RegSetValueExW(
            hkey,
            PCWSTR(win_slot_w.as_ptr()),
            Some(0),
            REG_VALUE_TYPE(*old_type),
            Some(old_bytes),
        );
        let _ = RegCloseKey(hkey);
        r1.is_ok() && r2.is_ok()
    }
}

/// Move `WindowsLighting` ahead of Legion Space / OEM controllers in HKCU (no admin required).
#[cfg(windows)]
pub fn promote_windows_lighting() -> bool {
    use windows::core::{PCWSTR, PWSTR};
    use windows::Win32::Foundation::{ERROR_NO_MORE_ITEMS, ERROR_SUCCESS};
    use windows::Win32::System::Registry::{
        RegCloseKey, RegEnumKeyExW, RegOpenKeyExW, HKEY, HKEY_CURRENT_USER, KEY_READ,
    };

    let mut changed = promote_in_providers_key(LIGHTING_PROVIDERS_PATH);
    let mut stack: Vec<(String, usize)> = vec![(LIGHTING_DEVICES_PATH.to_string(), 0)];
    while let Some((path, depth)) = stack.pop() {
        if depth > 3 {
            continue;
        }
        let wide_path = to_wide(&path);
        let mut hkey = HKEY::default();
        if unsafe {
            RegOpenKeyExW(
                HKEY_CURRENT_USER,
                PCWSTR(wide_path.as_ptr()),
                Some(0),
                KEY_READ,
                &mut hkey,
            )
        }
        .is_err()
        {
            continue;
        }
        let mut idx = 0u32;
        loop {
            let mut name_buf = vec![0u16; 256];
            let mut name_len = name_buf.len() as u32;
            let res = unsafe {
                RegEnumKeyExW(
                    hkey,
                    idx,
                    Some(PWSTR(name_buf.as_mut_ptr())),
                    &mut name_len,
                    None,
                    None,
                    None,
                    None,
                )
            };
            if res == ERROR_NO_MORE_ITEMS {
                break;
            }
            idx += 1;
            if res != ERROR_SUCCESS {
                continue;
            }
            let child = String::from_utf16_lossy(&name_buf[..name_len as usize]);
            let child_path = format!(r"{path}\{child}");
            if child.eq_ignore_ascii_case("Providers") {
                changed |= promote_in_providers_key(&child_path);
            } else {
                stack.push((child_path, depth + 1));
            }
        }
        unsafe {
            let _ = RegCloseKey(hkey);
        }
    }
    changed
}

#[cfg(not(windows))]
pub fn promote_windows_lighting() -> bool {
    false
}

pub fn is_lamparray_candidate(info: &HidDeviceInfo) -> bool {
    info.vendor_id == VENDOR_ID
        && info.usage_page == LAMP_ARRAY_USAGE_PAGE
        && info.usage == LAMP_ARRAY_USAGE
}

pub fn build_control_report(autonomous: bool) -> [u8; 2] {
    [REPORT_ID_CONTROL, u8::from(autonomous)]
}

pub fn build_range_report(
    start_zone: u16,
    end_zone: u16,
    rgb: Rgb,
    brightness_level: i32,
) -> [u8; LAMP_ARRAY_PACKET_SIZE] {
    assert!(
        start_zone <= end_zone && usize::from(end_zone) < LAMP_ARRAY_ZONE_COUNT,
        "Invalid LampArray zone range: {start_zone}..={end_zone}"
    );
    let (r, g, b) = scale_rgb(rgb, brightness_level_to_scale(brightness_level));
    let mut buf = [0u8; LAMP_ARRAY_PACKET_SIZE];
    buf[0] = REPORT_ID_RANGE_UPDATE;
    buf[1] = 0x01; // LampUpdateComplete
    buf[2..4].copy_from_slice(&start_zone.to_le_bytes());
    buf[4..6].copy_from_slice(&end_zone.to_le_bytes());
    buf[6] = r;
    buf[7] = g;
    buf[8] = b;
    buf[9] = 0x01;
    buf
}

pub fn build_off_report() -> [u8; LAMP_ARRAY_PACKET_SIZE] {
    build_range_report(0, (LAMP_ARRAY_ZONE_COUNT - 1) as u16, (0, 0, 0), 4)
}

pub fn build_multi_reports(
    zones: &[Rgb; LAMP_ARRAY_ZONE_COUNT],
    brightness_level: i32,
) -> [[u8; LAMP_ARRAY_PACKET_SIZE]; 3] {
    let scale = brightness_level_to_scale(brightness_level);
    let mut out = [[0u8; LAMP_ARRAY_PACKET_SIZE]; 3];

    for (chunk_idx, packet) in out.iter_mut().enumerate() {
        let zone_start = chunk_idx * 8;
        packet[0] = REPORT_ID_MULTI_UPDATE;
        packet[1] = 0x08; // LampCount = 8
        packet[2] = u8::from(chunk_idx == 2); // Commit on 3rd packet
        for i in 0..8 {
            packet[3 + i * 2] = (zone_start + i) as u8;
            packet[4 + i * 2] = 0x00;
            let (r, g, b) = scale_rgb(zones[zone_start + i], scale);
            let off = 19 + i * 4;
            packet[off] = r;
            packet[off + 1] = g;
            packet[off + 2] = b;
            packet[off + 3] = 0x01;
        }
    }
    out
}

pub fn build_frame_packets(
    zones: &[Rgb; LAMP_ARRAY_ZONE_COUNT],
    brightness_level: i32,
) -> Vec<[u8; LAMP_ARRAY_PACKET_SIZE]> {
    let first = zones[0];
    if zones.iter().all(|&z| z == first) {
        vec![build_range_report(
            0,
            (LAMP_ARRAY_ZONE_COUNT - 1) as u16,
            first,
            brightness_level,
        )]
    } else {
        build_multi_reports(zones, brightness_level).to_vec()
    }
}
