//! StarlightMode lighting mode.

use std::f32::consts::PI;

use super::super::{clamp_rgb, ModeOutput, RenderContext, RgbMode, Rng, VIRTUAL_ZONE_COUNT};
use crate::drivers::base::Rgb;
// --- 11. Starlight ---
struct Star {
    pos: f32,
    age: f32,
    duration: f32,
    peak: f32,
    color: Rgb,
}

pub struct StarlightMode {
    stars: Vec<Star>,
    spawn_accum: f32,
    rng: Rng,
}

impl Default for StarlightMode {
    fn default() -> Self {
        Self {
            stars: Vec::new(),
            spawn_accum: 0.0,
            rng: Rng::new(0x57A2_1164_000B),
        }
    }
}

impl RgbMode for StarlightMode {
    fn id(&self) -> &'static str {
        "starlight"
    }
    fn name(&self) -> &'static str {
        "Starlight"
    }
    fn on_activate(&mut self) {
        self.stars.clear();
        self.spawn_accum = 0.0;
    }
    fn render(&mut self, ctx: &RenderContext<'_>) -> ModeOutput {
        self.spawn_accum += ctx.dt * (1.8 + ctx.speed * 2.6);
        while self.spawn_accum >= 1.0 {
            self.spawn_accum -= 1.0;
            if self.stars.len() < 14 {
                let p = ctx.sample_palette(self.rng.next_f32());
                let star_col = clamp_rgb(
                    f32::from(p.0) * 0.52 + 255.0 * 0.48,
                    f32::from(p.1) * 0.52 + 255.0 * 0.48,
                    f32::from(p.2) * 0.52 + 255.0 * 0.48,
                );
                let dur = self.rng.range_f32(1.1, 2.3) / (0.5 + 0.45 * ctx.speed).max(0.55);
                self.stars.push(Star {
                    pos: self.rng.range_f32(0.0, (VIRTUAL_ZONE_COUNT - 1) as f32),
                    age: 0.0,
                    duration: dur,
                    peak: self.rng.range_f32(0.65, 1.0),
                    color: star_col,
                });
            }
        }
        for s in &mut self.stars {
            s.age += ctx.dt;
        }
        self.stars.retain(|s| s.age < s.duration);

        let mut buf = [[4.0_f32, 7.0, 18.0]; VIRTUAL_ZONE_COUNT];
        let denom = 2.0 * 1.55 * 1.55;
        for s in &self.stars {
            let u = s.age / s.duration;
            let twinkle = (u * PI).sin().max(0.0).powf(1.45) * s.peak;
            if twinkle <= 0.008 {
                continue;
            }
            for (i, c) in buf.iter_mut().enumerate() {
                let d = i as f32 - s.pos;
                let glow = (-(d * d) / denom).exp() * twinkle;
                if glow > 0.006 {
                    c[0] += f32::from(s.color.0) * glow;
                    c[1] += f32::from(s.color.1) * glow;
                    c[2] += f32::from(s.color.2) * glow;
                }
            }
        }
        ModeOutput::Zones24(buf.map(|c| clamp_rgb(c[0], c[1], c[2])))
    }
}
