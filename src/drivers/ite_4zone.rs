//! Lenovo LOQ / Legion 4-Zone ITE RGB driver (33-byte `0xCC 0x16` Feature Report).

use super::base::{brightness_level_to_scale, clamp_level, scale_rgb, Rgb, VENDOR_ID};
use super::transport::HidDeviceInfo;

pub const TARGET_USAGE_PAGE: u16 = 0xFF89;
pub const TARGET_USAGE: u16 = 0x00CC;
pub const REPORT_LENGTH: usize = 33;
pub const REPORT_ID: u8 = 0xCC;
pub const CMD_RGB_CONTROL: u8 = 0x16;
pub const MODE_OFF: u8 = 0x00;
pub const MODE_STATIC: u8 = 0x01;
pub const HW_BRIGHTNESS_OFF: u8 = 0x00;
pub const HW_BRIGHTNESS_HIGH: u8 = 0x02;

pub const ITE_4ZONE_PID_MASK: u16 = 0xFF00;
pub const ITE_4ZONE_PID_PREFIX: u16 = 0xC900;

pub fn is_4zone_candidate(info: &HidDeviceInfo) -> bool {
    info.vendor_id == VENDOR_ID
        && info.usage_page == TARGET_USAGE_PAGE
        && info.usage == TARGET_USAGE
        && (info.product_id & ITE_4ZONE_PID_MASK) == ITE_4ZONE_PID_PREFIX
}

pub fn build_off_report() -> [u8; REPORT_LENGTH] {
    let mut buf = [0u8; REPORT_LENGTH];
    buf[0] = REPORT_ID;
    buf[1] = CMD_RGB_CONTROL;
    buf[2] = MODE_OFF;
    buf[3] = 0x01;
    buf[4] = HW_BRIGHTNESS_OFF;
    buf
}

pub fn build_feature_report(
    zones: [Rgb; 4],
    brightness_level: i32,
    speed: i32,
    power_off: bool,
) -> [u8; REPORT_LENGTH] {
    if power_off {
        return build_off_report();
    }
    let safe_speed = clamp_level(speed, 1, 4);
    let scale = brightness_level_to_scale(brightness_level);

    let mut scaled = [0u8; 12];
    let mut any_lit = false;
    for (idx, rgb) in zones.iter().copied().enumerate() {
        let (r, g, b) = scale_rgb(rgb, scale);
        if r != 0 || g != 0 || b != 0 {
            any_lit = true;
        }
        scaled[idx * 3] = r;
        scaled[idx * 3 + 1] = g;
        scaled[idx * 3 + 2] = b;
    }

    if !any_lit {
        return build_off_report();
    }

    let mut buf = [0u8; REPORT_LENGTH];
    buf[0] = REPORT_ID;
    buf[1] = CMD_RGB_CONTROL;
    buf[2] = MODE_STATIC;
    buf[3] = safe_speed;
    buf[4] = HW_BRIGHTNESS_HIGH;
    buf[5..17].copy_from_slice(&scaled);
    buf
}
