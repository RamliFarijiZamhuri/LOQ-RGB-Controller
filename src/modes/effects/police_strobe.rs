//! PoliceStrobeMode lighting mode.

use super::super::{ModeOutput, RenderContext, RgbMode, VIRTUAL_ZONE_COUNT};
// --- 8. Police Strobe ---
#[derive(Default)]
pub struct PoliceStrobeMode {
    phase: f32,
}

impl RgbMode for PoliceStrobeMode {
    fn id(&self) -> &'static str {
        "police_strobe"
    }
    fn name(&self) -> &'static str {
        "Police Strobe"
    }
    fn bypass_smoothing(&self) -> bool {
        true
    }
    fn on_activate(&mut self) {
        self.phase = 0.0;
    }
    fn render(&mut self, ctx: &RenderContext<'_>) -> ModeOutput {
        self.phase = (self.phase + ctx.dt * (0.70 + ctx.speed * 0.72)).rem_euclid(1.0);
        let p = self.phase;
        let left = if (0.00..0.14).contains(&p) || (0.22..0.38).contains(&p) {
            (255, 8, 8)
        } else {
            (0, 0, 0)
        };
        let right = if (0.50..0.64).contains(&p) || (0.72..0.88).contains(&p) {
            (10, 50, 255)
        } else {
            (0, 0, 0)
        };
        let mut out = [right; VIRTUAL_ZONE_COUNT];
        out[..VIRTUAL_ZONE_COUNT / 2].fill(left);
        ModeOutput::Zones24(out)
    }
}
