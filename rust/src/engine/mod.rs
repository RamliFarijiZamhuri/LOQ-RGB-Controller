//! Core 24-zone RGB engine: down/upsampling, exponential smoothing, frame-diffing, and driver pacing.

pub mod palettes;
pub mod runner;

use crate::drivers::base::{clamp_level, Rgb};
use crate::modes::{
    clamp_rgb, ModeOutput, RenderContext, RgbMode, PHYSICAL_ZONE_COUNT, VIRTUAL_ZONE_COUNT,
};

pub const MIN_CHANNEL_DIFF: u8 = 2;

pub fn speed_multiplier(speed_level: i32) -> f32 {
    match clamp_level(speed_level, 1, 4) {
        1 => 0.45,
        2 => 0.90,
        3 => 1.40,
        _ => 2.00,
    }
}

pub fn smoothing_alpha(dt: f32, smoothness_percent: i32) -> f32 {
    if smoothness_percent <= 0 {
        return 1.0;
    }
    let norm = (smoothness_percent.min(100) as f32) / 100.0;
    let tau = 0.015 + norm.powf(1.65) * 0.44;
    1.0 - (-(dt.max(0.001)) / tau).exp()
}

/// Average each contiguous group of 6 virtual zones into 4 physical zones.
pub fn downsample_24_to_4(virtual_zones: &[Rgb; VIRTUAL_ZONE_COUNT]) -> [Rgb; PHYSICAL_ZONE_COUNT] {
    let mut out = [(0, 0, 0); PHYSICAL_ZONE_COUNT];
    for (z, slot) in out.iter_mut().enumerate() {
        let mut r = 0u32;
        let mut g = 0u32;
        let mut b = 0u32;
        for &(vr, vg, vb) in &virtual_zones[z * 6..z * 6 + 6] {
            r += u32::from(vr);
            g += u32::from(vg);
            b += u32::from(vb);
        }
        *slot = clamp_rgb(r as f32 / 6.0, g as f32 / 6.0, b as f32 / 6.0);
    }
    out
}

/// Expand 4 physical zones to 24 virtual zones for consistent preview/24-zone output.
pub fn upsample_4_to_24(physical_zones: &[Rgb; PHYSICAL_ZONE_COUNT]) -> [Rgb; VIRTUAL_ZONE_COUNT] {
    let mut out = [(0, 0, 0); VIRTUAL_ZONE_COUNT];
    for (z, &rgb) in physical_zones.iter().enumerate() {
        out[z * 6..z * 6 + 6].fill(rgb);
    }
    out
}

/// Return true if any RGB channel differs by >= `threshold`, or settles cleanly to pure 0.
pub fn frames_exceed_threshold(current: &[Rgb], previous: Option<&[Rgb]>, threshold: u8) -> bool {
    let Some(prev) = previous else {
        return true;
    };
    if current.len() != prev.len() {
        return true;
    }
    for (c, p) in current.iter().zip(prev.iter()) {
        let pairs = [(c.0, p.0), (c.1, p.1), (c.2, p.2)];
        for (cv, pv) in pairs {
            if cv.abs_diff(pv) >= threshold || (cv == 0 && pv != 0) {
                return true;
            }
        }
    }
    false
}

/// Stateful single-threaded frame processor (smoothing + diff-gating) ready for UI & hardware loops.
pub struct RgbEngine {
    pub brightness_level: i32,
    pub speed_level: i32,
    pub smoothness_percent: i32,
    pub palette_name: String,
    smooth_virtual: [[f32; 3]; VIRTUAL_ZONE_COUNT],
    smooth_initialized: bool,
    last_sent_24: Option<[Rgb; VIRTUAL_ZONE_COUNT]>,
}

impl Default for RgbEngine {
    fn default() -> Self {
        Self {
            brightness_level: 4,
            speed_level: 4,
            smoothness_percent: 55,
            palette_name: "Cyberpunk".to_string(),
            smooth_virtual: [[0.0; 3]; VIRTUAL_ZONE_COUNT],
            smooth_initialized: false,
            last_sent_24: None,
        }
    }
}

impl RgbEngine {
    pub fn reset_cache(&mut self) {
        self.smooth_initialized = false;
        self.last_sent_24 = None;
    }

    /// Render one frame from `mode`, apply exponential smoothing, and return `Some(frame)` when HID write is needed.
    pub fn step(&mut self, mode: &mut dyn RgbMode, dt: f32) -> ([Rgb; VIRTUAL_ZONE_COUNT], bool) {
        let ctx = RenderContext::new(dt, speed_multiplier(self.speed_level), &self.palette_name);
        let raw_24 = match mode.render(&ctx) {
            ModeOutput::Zones24(z) => z,
            ModeOutput::Zones4(z) => upsample_4_to_24(&z),
        };

        let snap = !mode.is_animated()
            || !self.smooth_initialized
            || self.smoothness_percent <= 0
            || mode.bypass_smoothing();
        let smoothed_24 = if snap {
            self.smooth_initialized = true;
            for (i, &(r, g, b)) in raw_24.iter().enumerate() {
                self.smooth_virtual[i] = [f32::from(r), f32::from(g), f32::from(b)];
            }
            raw_24
        } else {
            let alpha = smoothing_alpha(dt, self.smoothness_percent);
            let mut out = [(0, 0, 0); VIRTUAL_ZONE_COUNT];
            for (i, &(r, g, b)) in raw_24.iter().enumerate() {
                let tgt = [f32::from(r), f32::from(g), f32::from(b)];
                let cur = &mut self.smooth_virtual[i];
                for c in 0..3 {
                    let diff = tgt[c] - cur[c];
                    if (tgt[c] == 0.0 && cur[c] < 2.0) || diff.abs() < 0.4 {
                        cur[c] = tgt[c];
                    } else {
                        cur[c] += diff * alpha;
                    }
                }
                out[i] = clamp_rgb(cur[0], cur[1], cur[2]);
            }
            out
        };

        let threshold = if mode.is_animated() {
            MIN_CHANNEL_DIFF
        } else {
            1
        };
        let should_send = frames_exceed_threshold(
            &smoothed_24,
            self.last_sent_24.as_ref().map(|a| a.as_slice()),
            threshold,
        );
        if should_send {
            self.last_sent_24 = Some(smoothed_24);
        }
        (smoothed_24, should_send)
    }
}
