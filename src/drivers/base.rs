//! Shared driver constants, RGB scaling, and common RGB driver contract.

pub const VENDOR_ID: u16 = 0x048D;

pub type Rgb = (u8, u8, u8);

pub fn clamp_level(value: i32, low: i32, high: i32) -> u8 {
    value.clamp(low, high) as u8
}

/// Map discrete brightness level (1..4) to software RGB scale (25%..100%).
pub fn brightness_level_to_scale(level: i32) -> f32 {
    match clamp_level(level, 1, 4) {
        1 => 0.25,
        2 => 0.50,
        3 => 0.75,
        _ => 1.00,
    }
}

/// Scale an RGB tuple and round/clamp each channel safely to 0..255 (matches Python `scale_rgb`).
pub fn scale_rgb(rgb: Rgb, scale: f32) -> Rgb {
    let ch = |v: u8| ((f32::from(v) * scale).round_ties_even().clamp(0.0, 255.0)) as u8;
    (ch(rgb.0), ch(rgb.1), ch(rgb.2))
}
