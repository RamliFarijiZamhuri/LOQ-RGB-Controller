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

pub const DYNAMIC_LIGHTING_HINT: &str =
    "24-Zone LampArray detected — quit Legion Space and disable Windows Dynamic Lighting in Settings";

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
