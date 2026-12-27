//! QuantumRippleMode lighting mode.

use super::super::{clamp_rgb, ModeOutput, RenderContext, RgbMode, VIRTUAL_ZONE_COUNT};
// --- 10. Quantum Ripple ---
#[derive(Default)]
pub struct QuantumRippleMode {
    phase: f32,
}

impl RgbMode for QuantumRippleMode {
    fn id(&self) -> &'static str {
        "quantum_ripple"
    }
    fn name(&self) -> &'static str {
        "Quantum Ripple"
    }
    fn on_activate(&mut self) {
        self.phase = 0.0;
    }
    fn render(&mut self, ctx: &RenderContext<'_>) -> ModeOutput {
        self.phase += ctx.dt * (0.65 + ctx.speed * 0.65);
        let t = self.phase;
        let max_idx = (VIRTUAL_ZONE_COUNT - 1) as f32;
        let s1 = (0.5 + 0.5 * (t * 0.92).sin()) * max_idx;
        let s2 = (0.5 + 0.5 * (t * 1.41 + 1.9).sin()) * max_idx;
        let mut out = [(0, 0, 0); VIRTUAL_ZONE_COUNT];
        for (i, slot) in out.iter_mut().enumerate() {
            let d1 = (i as f32 - s1).abs();
            let d2 = (i as f32 - s2).abs();
            // Wider wavelength + gentler decay so crests stay luminous on both 4-zone & 24-zone.
            let w1 = (d1 * 0.50 - t * 3.2).cos() * (-d1 * 0.06).exp();
            let w2 = (d2 * 0.56 - t * 3.7).cos() * (-d2 * 0.06).exp();
            let amp = (w1 + w2) * 0.5;
            let intensity = 0.22 + 0.78 * ((amp + 0.65) / 1.35).clamp(0.0, 1.0).powf(0.95);
            let (r, g, b) = ctx.sample_palette(
                ((i as f32 / max_idx) * 0.45 + t * 0.10 + amp * 0.12).rem_euclid(1.0),
            );
            *slot = clamp_rgb(
                f32::from(r) * intensity,
                f32::from(g) * intensity,
                f32::from(b) * intensity,
            );
        }
        ModeOutput::Zones24(out)
    }
}
