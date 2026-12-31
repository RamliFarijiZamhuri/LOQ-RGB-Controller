//! Core static, wave, gradient, pulse, clash, and step-ladder modes (8 modes).

use std::f32::consts::TAU;

use super::{clamp_rgb, ModeOutput, RenderContext, RgbMode, VIRTUAL_ZONE_COUNT};
use crate::drivers::base::Rgb;
use crate::engine::palettes::{sample_palette, CYBERPUNK};

pub struct StaticMode {
    pub colors: [Rgb; 4],
}

impl Default for StaticMode {
    fn default() -> Self {
        Self {
            colors: [(0, 240, 255), (110, 40, 255), (255, 0, 180), (255, 20, 120)],
        }
    }
}

impl RgbMode for StaticMode {
    fn id(&self) -> &'static str {
        "static"
    }
    fn name(&self) -> &'static str {
        "Static"
    }
    fn is_animated(&self) -> bool {
        false
    }
    fn configure(&mut self, s: &super::ModeSettings) {
        self.colors = s.static_colors;
    }
    fn render(&mut self, _ctx: &RenderContext<'_>) -> ModeOutput {
        ModeOutput::Zones4(self.colors)
    }
}

pub struct SmoothWaveMode {
    pub flow_right: bool,
    phase: f32,
}

impl Default for SmoothWaveMode {
    fn default() -> Self {
        Self {
            flow_right: true,
            phase: 0.0,
        }
    }
}

impl RgbMode for SmoothWaveMode {
    fn id(&self) -> &'static str {
        "smooth_wave"
    }
    fn name(&self) -> &'static str {
        "Smooth Wave"
    }
    fn configure(&mut self, s: &super::ModeSettings) {
        self.flow_right = s.wave_flow_right;
    }
    fn on_activate(&mut self) {
        self.phase = 0.0;
    }
    fn render(&mut self, ctx: &RenderContext<'_>) -> ModeOutput {
        let dir = if self.flow_right { -1.0 } else { 1.0 };
        self.phase = (self.phase + ctx.dt * 0.14 * ctx.speed).rem_euclid(1.0);
        let mut out = [(0, 0, 0); VIRTUAL_ZONE_COUNT];
        for (i, slot) in out.iter_mut().enumerate() {
            let u = i as f32 / VIRTUAL_ZONE_COUNT as f32;
            *slot = ctx.sample_palette((self.phase + dir * u * 0.65).rem_euclid(1.0));
        }
        ModeOutput::Zones24(out)
    }
}

#[derive(Default)]
pub struct CyberpunkWaveMode {
    phase: f32,
}

impl RgbMode for CyberpunkWaveMode {
    fn id(&self) -> &'static str {
        "cyberpunk_wave"
    }
    fn name(&self) -> &'static str {
        "Cyberpunk Wave"
    }
    fn on_activate(&mut self) {
        self.phase = 0.0;
    }
    fn render(&mut self, ctx: &RenderContext<'_>) -> ModeOutput {
        self.phase = (self.phase + ctx.dt * 0.15 * ctx.speed).rem_euclid(1.0);
        let mut out = [(0, 0, 0); VIRTUAL_ZONE_COUNT];
        for (i, slot) in out.iter_mut().enumerate() {
            let u = i as f32 / VIRTUAL_ZONE_COUNT as f32;
            *slot = sample_palette(CYBERPUNK, (self.phase - u * 0.60).rem_euclid(1.0));
        }
        ModeOutput::Zones24(out)
    }
}

#[derive(Default)]
pub struct ColorCycleMode {
    phase: f32,
}

impl RgbMode for ColorCycleMode {
    fn id(&self) -> &'static str {
        "color_cycle"
    }
    fn name(&self) -> &'static str {
        "Color Cycle"
    }
    fn on_activate(&mut self) {
        self.phase = 0.0;
    }
    fn render(&mut self, ctx: &RenderContext<'_>) -> ModeOutput {
        self.phase = (self.phase + ctx.dt * (0.04 + ctx.speed * 0.065)).rem_euclid(1.0);
        ModeOutput::Zones24([ctx.sample_palette(self.phase); VIRTUAL_ZONE_COUNT])
    }
}

pub struct BreathingGlowMode {
    pub use_palette: bool,
    pub accent_color: Rgb,
    phase: f32,
    color_index: usize,
}

impl Default for BreathingGlowMode {
    fn default() -> Self {
        Self {
            use_palette: true,
            accent_color: (37, 99, 235),
            phase: 0.0,
            color_index: 0,
        }
    }
}

impl RgbMode for BreathingGlowMode {
    fn id(&self) -> &'static str {
        "breathing_glow"
    }
    fn name(&self) -> &'static str {
        "Breathing Glow"
    }
    fn configure(&mut self, s: &super::ModeSettings) {
        self.use_palette = s.use_palette_for("breathing_glow", true);
        self.accent_color = s.accent_for("breathing_glow", (37, 99, 235));
    }
    fn on_activate(&mut self) {
        self.phase = 0.0;
        self.color_index = 0;
    }
    fn render(&mut self, ctx: &RenderContext<'_>) -> ModeOutput {
        let cycles_per_sec = 0.14 + ctx.speed * 0.24;
        self.phase += ctx.dt * cycles_per_sec * TAU;
        if self.phase >= TAU {
            let steps = (self.phase / TAU).floor() as usize;
            self.phase = self.phase.rem_euclid(TAU);
            let n = ctx.palette_colors.len().max(1);
            self.color_index = (self.color_index + steps) % n;
        }
        let linear = (0.5 - 0.5 * self.phase.cos()).clamp(0.0, 1.0);
        let intensity = linear.powf(2.2);
        let (r, g, b) = if !self.use_palette {
            self.accent_color
        } else if !ctx.palette_colors.is_empty() {
            ctx.palette_colors[self.color_index % ctx.palette_colors.len()]
        } else {
            (37, 99, 235)
        };
        let col = clamp_rgb(
            f32::from(r) * intensity,
            f32::from(g) * intensity,
            f32::from(b) * intensity,
        );
        ModeOutput::Zones24([col; VIRTUAL_ZONE_COUNT])
    }
}

pub struct HeartbeatMode {
    pub use_palette: bool,
    pub accent_color: Rgb,
    phase: f32,
    palette_offset: f32,
}

impl Default for HeartbeatMode {
    fn default() -> Self {
        Self {
            use_palette: true,
            accent_color: (255, 35, 95),
            phase: 0.0,
            palette_offset: 0.0,
        }
    }
}

impl HeartbeatMode {
    #[cfg(test)]
    pub fn phase(&self) -> f32 {
        self.phase
    }
}

impl RgbMode for HeartbeatMode {
    fn id(&self) -> &'static str {
        "heartbeat"
    }
    fn name(&self) -> &'static str {
        "Heartbeat"
    }
    fn configure(&mut self, s: &super::ModeSettings) {
        self.use_palette = s.use_palette_for("heartbeat", true);
        self.accent_color = s.accent_for("heartbeat", (255, 35, 95));
    }
    fn on_activate(&mut self) {
        self.phase = 0.0;
        self.palette_offset = 0.0;
    }
    fn render(&mut self, ctx: &RenderContext<'_>) -> ModeOutput {
        let beats_per_sec = 0.72 + ctx.speed * 0.42;
        let step = ctx.dt * beats_per_sec;
        self.phase = (self.phase + step).rem_euclid(1.0);
        // Drift palette continuously instead of jumping on loop wrap.
        self.palette_offset = (self.palette_offset + step * 0.12).rem_euclid(1.0);
        let center = (VIRTUAL_ZONE_COUNT - 1) as f32 / 2.0;
        let mut out = [(0, 0, 0); VIRTUAL_ZONE_COUNT];
        for (i, slot) in out.iter_mut().enumerate() {
            let dist = (i as f32 - center).abs() / center;
            let local = (self.phase - dist * 0.065).rem_euclid(1.0);
            let lub = (-((local - 0.14) / 0.048).powi(2)).exp();
            let dub = 0.78 * (-((local - 0.30) / 0.060).powi(2)).exp();
            let pulse = (lub + dub).min(1.0);
            let intensity = 0.10 + 0.90 * pulse * (1.0 - 0.18 * dist);
            let (pr, pg, pb) = if self.use_palette {
                ctx.sample_palette((self.palette_offset + dist * 0.28).rem_euclid(1.0))
            } else {
                self.accent_color
            };
            *slot = clamp_rgb(
                f32::from(pr) * intensity,
                f32::from(pg) * intensity,
                f32::from(pb) * intensity,
            );
        }
        ModeOutput::Zones24(out)
    }
}

pub struct DualClashMode {
    pub use_palette: bool,
    pub left_color: Rgb,
    pub right_color: Rgb,
    phase: f32,
    color_offset: f32,
}

impl Default for DualClashMode {
    fn default() -> Self {
        Self {
            use_palette: true,
            left_color: (0, 210, 255),
            right_color: (255, 40, 180),
            phase: 0.0,
            color_offset: 0.0,
        }
    }
}

impl DualClashMode {
    #[cfg(test)]
    pub fn phase(&self) -> f32 {
        self.phase
    }
}

impl RgbMode for DualClashMode {
    fn id(&self) -> &'static str {
        "dual_clash"
    }
    fn name(&self) -> &'static str {
        "Dual Clash"
    }
    fn configure(&mut self, s: &super::ModeSettings) {
        self.use_palette = s.use_palette_for("dual_clash", true);
        self.left_color = s.accent_for("dual_clash", (0, 210, 255));
        self.right_color = s.dual_clash_right_color;
    }
    fn on_activate(&mut self) {
        self.phase = 0.0;
        self.color_offset = 0.0;
    }
    fn render(&mut self, ctx: &RenderContext<'_>) -> ModeOutput {
        let cycles_per_sec = 0.28 + ctx.speed * 0.34;
        let step = ctx.dt * cycles_per_sec;
        self.phase = (self.phase + step).rem_euclid(1.0);
        self.color_offset = (self.color_offset + step * 0.19).rem_euclid(1.0);
        let (left_col, right_col) = if self.use_palette {
            (
                ctx.sample_palette(self.color_offset),
                ctx.sample_palette((self.color_offset + 0.50).rem_euclid(1.0)),
            )
        } else {
            (self.left_color, self.right_color)
        };

        let center = (VIRTUAL_ZONE_COUNT - 1) as f32 / 2.0;
        let (left_pos, right_pos, flash) = if self.phase < 0.5 {
            let u = self.phase / 0.5;
            let travel = u * u;
            (
                travel * center,
                (VIRTUAL_ZONE_COUNT - 1) as f32 - travel * center,
                0.0,
            )
        } else {
            let u = (self.phase - 0.5) / 0.5;
            let rebound = 1.0 - (1.0 - u).powf(2.4);
            (
                center * (1.0 - rebound),
                center + center * rebound,
                (-u * 6.8).exp(),
            )
        };

        let lr = f32::from(left_col.0);
        let lg = f32::from(left_col.1);
        let lb = f32::from(left_col.2);
        let rr = f32::from(right_col.0);
        let rg = f32::from(right_col.1);
        let rb = f32::from(right_col.2);
        let mr = (lr + rr) * 0.5;
        let mg = (lg + rg) * 0.5;
        let mb = (lb + rb) * 0.5;
        let orb_denom = 2.0 * 2.35 * 2.35;

        let mut out = [(0, 0, 0); VIRTUAL_ZONE_COUNT];
        for (i, slot) in out.iter_mut().enumerate() {
            let mut r = (lr + rr) * 0.03;
            let mut g = (lg + rg) * 0.03;
            let mut b = (lb + rb) * 0.03;
            let dl = i as f32 - left_pos;
            let dr = i as f32 - right_pos;
            let gl = (-(dl * dl) / orb_denom).exp().powf(1.25);
            let gr = (-(dr * dr) / orb_denom).exp().powf(1.25);
            r += lr * gl + rr * gr;
            g += lg * gl + rg * gr;
            b += lb * gl + rb * gr;
            if flash > 0.01 {
                let dc = (i as f32 - center).abs();
                let sigma = 2.6 + (1.0 - flash) * 5.2;
                let w = (-(dc * dc) / (2.0 * sigma * sigma)).exp() * flash;
                let fg = w.clamp(0.0, 1.0).powf(1.35);
                r += (mr * 0.45 + 255.0 * 0.55) * fg;
                g += (mg * 0.45 + 255.0 * 0.55) * fg;
                b += (mb * 0.45 + 255.0 * 0.55) * fg;
            }
            *slot = clamp_rgb(r, g, b);
        }
        ModeOutput::Zones24(out)
    }
}

pub struct StepLadderMode {
    pub use_palette: bool,
    pub zone_colors: [Rgb; 4],
    phase: f32,
    color_shift: f32,
}

impl Default for StepLadderMode {
    fn default() -> Self {
        Self {
            use_palette: true,
            zone_colors: [(0, 212, 255), (0, 150, 255), (130, 80, 255), (255, 40, 180)],
            phase: 0.0,
            color_shift: 0.0,
        }
    }
}

impl StepLadderMode {
    #[cfg(test)]
    pub fn phase(&self) -> f32 {
        self.phase
    }
}

impl RgbMode for StepLadderMode {
    fn id(&self) -> &'static str {
        "step_ladder"
    }
    fn name(&self) -> &'static str {
        "Step Ladder"
    }
    fn configure(&mut self, s: &super::ModeSettings) {
        self.use_palette = s.use_palette_for("step_ladder", true);
        self.zone_colors = s.step_ladder_zone_colors;
    }
    fn on_activate(&mut self) {
        self.phase = 0.0;
        self.color_shift = 0.0;
    }
    fn render(&mut self, ctx: &RenderContext<'_>) -> ModeOutput {
        let rate = 0.24 + ctx.speed * 0.26;
        let step = ctx.dt * rate;
        self.phase = (self.phase + step).rem_euclid(1.0);
        self.color_shift = (self.color_shift + step * 0.18).rem_euclid(1.0);
        let tri = if self.phase < 0.5 {
            self.phase * 2.0
        } else {
            (1.0 - self.phase) * 2.0
        };
        let rungs = 8.0_f32;
        let active_level = tri * rungs;
        let max_idx = (VIRTUAL_ZONE_COUNT - 1) as f32;
        let mut out = [(0, 0, 0); VIRTUAL_ZONE_COUNT];
        for (i, slot) in out.iter_mut().enumerate() {
            let rung_idx = (i as f32 * rungs) / VIRTUAL_ZONE_COUNT as f32;
            let diff = active_level - rung_idx;
            let intensity = if diff >= 0.0 {
                // Fade top highlight in from 0 at diff=0 to match the smoothstep branch (0.72).
                let top_boost =
                    (-((diff - 0.35) / 0.65).powi(2)).exp() * (diff / 0.25).min(1.0) * 0.28;
                (0.72 + top_boost).min(1.0)
            } else if diff > -1.1 {
                let t = (1.0 + diff / 1.1).clamp(0.0, 1.0);
                let s = t * t * (3.0 - 2.0 * t);
                0.06 + 0.66 * s
            } else {
                0.06
            };
            let (r, g, b) = if self.use_palette {
                ctx.sample_palette((self.color_shift + (i as f32 / max_idx) * 0.65).rem_euclid(1.0))
            } else {
                sample_palette(&self.zone_colors, i as f32 / max_idx)
            };
            *slot = clamp_rgb(
                f32::from(r) * intensity,
                f32::from(g) * intensity,
                f32::from(b) * intensity,
            );
        }
        ModeOutput::Zones24(out)
    }
}
