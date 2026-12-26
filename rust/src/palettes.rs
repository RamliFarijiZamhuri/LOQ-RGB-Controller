//! Curated RGB color palettes and smooth cosine-interpolated sampling.

use std::f32::consts::PI;

use crate::drivers::base::Rgb;

pub const RAINBOW: &[Rgb] = &[
    (255, 0, 50),
    (255, 115, 0),
    (255, 230, 0),
    (0, 245, 90),
    (0, 215, 255),
    (60, 80, 255),
    (190, 0, 255),
];

pub const CYBERPUNK: &[Rgb] = &[
    (0, 245, 255),
    (0, 120, 255),
    (138, 43, 255),
    (255, 0, 175),
    (255, 25, 95),
    (95, 0, 255),
];

pub const VAPORWAVE: &[Rgb] = &[
    (255, 105, 180),
    (255, 145, 110),
    (185, 103, 255),
    (1, 205, 254),
    (5, 255, 161),
    (130, 80, 255),
];

pub const PASTEL: &[Rgb] = &[
    (255, 165, 195),
    (255, 210, 155),
    (240, 245, 160),
    (155, 245, 200),
    (155, 220, 255),
    (205, 175, 255),
];

#[cfg(test)]
pub const PALETTE_NAMES: &[&str] = &["Rainbow", "Cyberpunk", "Vaporwave", "Pastel"];

pub fn get_palette(name: &str) -> &'static [Rgb] {
    match name {
        "Cyberpunk" => CYBERPUNK,
        "Vaporwave" => VAPORWAVE,
        "Pastel" => PASTEL,
        _ => RAINBOW,
    }
}

/// Smoothly sample a cyclic RGB palette using cosine easing (matches Python `sample_palette`).
pub fn sample_palette(colors: &[Rgb], position: f32) -> Rgb {
    if colors.is_empty() {
        return (255, 255, 255);
    }
    let n = colors.len();
    if n == 1 {
        return colors[0];
    }
    let pos = position.rem_euclid(1.0);
    let scaled = pos * n as f32;
    let idx = (scaled.floor() as usize) % n;
    let next_idx = (idx + 1) % n;
    let frac = scaled - scaled.floor();
    let t = 0.5 - 0.5 * (frac * PI).cos();
    let c0 = colors[idx];
    let c1 = colors[next_idx];
    let lerp = |a: u8, b: u8| -> u8 {
        ((f32::from(a) + (f32::from(b) - f32::from(a)) * t)
            .round_ties_even()
            .clamp(0.0, 255.0)) as u8
    };
    (lerp(c0.0, c1.0), lerp(c0.1, c1.1), lerp(c0.2, c1.2))
}
