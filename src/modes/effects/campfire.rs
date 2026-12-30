//! CampfireMode lighting mode.

use std::f32::consts::PI;

use super::super::{lerp_rgb, ModeOutput, RenderContext, RgbMode, Rng, VIRTUAL_ZONE_COUNT};
use crate::drivers::base::Rgb;
// --- 2. Campfire ---
const FIRE_STOPS: &[(f32, Rgb)] = &[
    (0.00, (55, 6, 0)),
    (0.32, (195, 28, 0)),
    (0.68, (255, 98, 6)),
    (0.92, (255, 190, 32)),
    (1.00, (255, 238, 120)),
];

fn sample_fire(v: f32) -> Rgb {
    let v = v.clamp(0.0, 1.0);
    for pair in FIRE_STOPS.windows(2) {
        let (p0, c0) = pair[0];
        let (p1, c1) = pair[1];
        if v >= p0 && v <= p1 {
            return lerp_rgb(c0, c1, (v - p0) / (p1 - p0).max(1e-6));
        }
    }
    FIRE_STOPS[FIRE_STOPS.len() - 1].1
}

pub struct CampfireMode {
    time: f32,
    heat: [f32; VIRTUAL_ZONE_COUNT],
    spark_accum: f32,
    rng: Rng,
}

impl Default for CampfireMode {
    fn default() -> Self {
        Self {
            time: 0.0,
            heat: [0.35; VIRTUAL_ZONE_COUNT],
            spark_accum: 0.0,
            rng: Rng::new(0xC4AF_12E0_0002),
        }
    }
}

impl RgbMode for CampfireMode {
    fn id(&self) -> &'static str {
        "campfire"
    }
    fn name(&self) -> &'static str {
        "Campfire"
    }
    fn on_activate(&mut self) {
        self.time = 0.0;
        self.heat = [0.35; VIRTUAL_ZONE_COUNT];
        self.spark_accum = 0.0;
    }
    fn render(&mut self, ctx: &RenderContext<'_>) -> ModeOutput {
        let speed = ctx.speed;
        self.time += ctx.dt * speed;
        let cool = (-ctx.dt * (2.6 + speed * 1.4)).exp();
        let mut next = [0.0; VIRTUAL_ZONE_COUNT];
        for (i, slot) in next.iter_mut().enumerate() {
            let left = self.heat[i.saturating_sub(1)];
            let right = self.heat[(i + 1).min(VIRTUAL_ZONE_COUNT - 1)];
            *slot = (self.heat[i] * 0.56 + (left + right) * 0.22) * cool;
        }
        self.heat = next;

        self.spark_accum += ctx.dt * (6.0 + speed * 8.5);
        while self.spark_accum >= 1.0 {
            self.spark_accum -= 1.0;
            let center = self
                .rng
                .triangular(
                    0.0,
                    (VIRTUAL_ZONE_COUNT - 1) as f32,
                    VIRTUAL_ZONE_COUNT as f32 * 0.48,
                )
                .round()
                .clamp(0.0, (VIRTUAL_ZONE_COUNT - 1) as f32) as isize;
            let burst = self.rng.range_f32(0.55, 1.0);
            for off in -1..=1 {
                let idx = center + off;
                if (0..VIRTUAL_ZONE_COUNT as isize).contains(&idx) {
                    let falloff = if off == 0 { 1.0 } else { 0.62 };
                    let h = &mut self.heat[idx as usize];
                    *h = h.max(burst * falloff).min(1.0);
                }
            }
        }

        let t = self.time;
        let mut out = [(0, 0, 0); VIRTUAL_ZONE_COUNT];
        for (i, slot) in out.iter_mut().enumerate() {
            let u = i as f32 / (VIRTUAL_ZONE_COUNT - 1) as f32;
            let hearth = 0.72 + 0.28 * (u * PI).sin();
            let wave = 0.38
                + 0.18 * (u * 5.7 + t * 2.4).sin()
                + 0.14 * (u * 11.3 - t * 3.9 + 1.1).sin()
                + 0.08 * (u * 17.0 + t * 5.2).sin();
            let energy = ((wave * 0.55 + self.heat[i] * 0.65) * hearth).clamp(0.08, 1.0);
            *slot = sample_fire(energy);
        }
        ModeOutput::Zones24(out)
    }
}
