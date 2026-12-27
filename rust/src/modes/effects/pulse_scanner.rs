//! PulseScannerMode lighting mode.

use std::f32::consts::TAU;

use super::super::{clamp_rgb, ModeOutput, RenderContext, RgbMode, VIRTUAL_ZONE_COUNT};
use crate::drivers::base::Rgb;
// --- 9. Pulse & Scanner ---
pub struct PulseScannerMode {
    pub cylon: bool,
    pub use_palette: bool,
    pub accent_color: Rgb,
    phase: f32,
    color_phase: f32,
    trail: [[f32; 3]; VIRTUAL_ZONE_COUNT],
}

impl Default for PulseScannerMode {
    fn default() -> Self {
        Self {
            cylon: false,
            use_palette: true,
            accent_color: (0, 230, 255),
            phase: 0.0,
            color_phase: 0.0,
            trail: [[0.0; 3]; VIRTUAL_ZONE_COUNT],
        }
    }
}

impl RgbMode for PulseScannerMode {
    fn id(&self) -> &'static str {
        "pulse_scanner"
    }
    fn name(&self) -> &'static str {
        "Pulse & Scanner"
    }
    fn configure(&mut self, s: &super::super::ModeSettings) {
        self.cylon = s.pulse_cylon;
        self.use_palette = s.use_palette_for("pulse_scanner", true);
        self.accent_color = s.accent_for("pulse_scanner", (0, 230, 255));
    }
    fn on_activate(&mut self) {
        self.phase = 0.0;
        self.color_phase = 0.0;
        self.trail = [[0.0; 3]; VIRTUAL_ZONE_COUNT];
    }
    fn render(&mut self, ctx: &RenderContext<'_>) -> ModeOutput {
        self.phase += ctx.dt * ctx.speed;
        self.color_phase = (self.color_phase + ctx.dt * 0.08 * ctx.speed).rem_euclid(1.0);
        if !self.cylon {
            let center = (VIRTUAL_ZONE_COUNT - 1) as f32 / 2.0;
            let wave_t = self.phase * 2.1;
            let mut out = [(0, 0, 0); VIRTUAL_ZONE_COUNT];
            for (i, slot) in out.iter_mut().enumerate() {
                let norm = (i as f32 - center).abs() / center;
                let pulse = 0.5 + 0.5 * ((norm * 1.45 - wave_t * 0.45) * TAU).cos();
                let b = 0.14 + 0.86 * pulse.powf(1.65);
                let (pr, pg, pb) = if self.use_palette {
                    ctx.sample_palette((self.color_phase + norm * 0.42).rem_euclid(1.0))
                } else {
                    self.accent_color
                };
                *slot = clamp_rgb(f32::from(pr) * b, f32::from(pg) * b, f32::from(pb) * b);
            }
            return ModeOutput::Zones24(out);
        }

        let head = (0.5 - 0.5 * (self.phase * 2.1).cos()) * (VIRTUAL_ZONE_COUNT - 1) as f32;
        let beam = if self.use_palette {
            ctx.sample_palette(self.color_phase)
        } else {
            self.accent_color
        };
        let decay = (-ctx.dt * (2.4 + ctx.speed * 2.2)).exp();
        let denom = 2.0 * 2.4 * 2.4;
        let mut out = [(0, 0, 0); VIRTUAL_ZONE_COUNT];
        for (i, slot) in out.iter_mut().enumerate() {
            let tr = &mut self.trail[i];
            tr[0] *= decay;
            tr[1] *= decay;
            tr[2] *= decay;
            let d = i as f32 - head;
            let eye = (-(d * d) / denom).exp();
            if eye > 0.01 {
                tr[0] = tr[0].max(f32::from(beam.0) * eye);
                tr[1] = tr[1].max(f32::from(beam.1) * eye);
                tr[2] = tr[2].max(f32::from(beam.2) * eye);
            }
            *slot = clamp_rgb(
                tr[0].max(f32::from(beam.0) * 0.05),
                tr[1].max(f32::from(beam.1) * 0.05),
                tr[2].max(f32::from(beam.2) * 0.05),
            );
        }
        ModeOutput::Zones24(out)
    }
}
