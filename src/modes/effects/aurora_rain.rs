//! AuroraRainMode lighting mode.

use super::super::{clamp_rgb, ModeOutput, RenderContext, RgbMode, Rng, VIRTUAL_ZONE_COUNT};
use crate::drivers::base::Rgb;
// --- 1. Aurora & Rain ---
struct Raindrop {
    pos: f32,
    intensity: f32,
    decay_rate: f32,
    color: Rgb,
}

pub struct AuroraRainMode {
    pub raindrop: bool,
    time: f32,
    drops: Vec<Raindrop>,
    spawn_accum: f32,
    rng: Rng,
}

impl Default for AuroraRainMode {
    fn default() -> Self {
        Self {
            raindrop: false,
            time: 0.0,
            drops: Vec::new(),
            spawn_accum: 0.0,
            rng: Rng::new(0xA020_8A10_0001),
        }
    }
}

impl RgbMode for AuroraRainMode {
    fn id(&self) -> &'static str {
        "aurora_rain"
    }
    fn name(&self) -> &'static str {
        "Aurora & Rain"
    }
    fn configure(&mut self, s: &super::super::ModeSettings) {
        self.raindrop = s.aurora_raindrop;
    }
    fn on_activate(&mut self) {
        self.time = 0.0;
        self.drops.clear();
        self.spawn_accum = 0.0;
    }
    fn render(&mut self, ctx: &RenderContext<'_>) -> ModeOutput {
        self.time += ctx.dt * ctx.speed;
        if !self.raindrop {
            let t = self.time * 0.55;
            let mut out = [(0, 0, 0); VIRTUAL_ZONE_COUNT];
            for (i, slot) in out.iter_mut().enumerate() {
                let u = i as f32 / (VIRTUAL_ZONE_COUNT - 1) as f32;
                let w1 = 0.5 + 0.5 * (u * 4.2 + t * 0.85).sin();
                let w2 = 0.5 + 0.5 * (u * 7.1 - t * 0.53 + 1.4).sin();
                let w3 = 0.5 + 0.5 * (u * 2.6 + t * 0.37 + 2.7).sin();
                let (pr, pg, pb) =
                    ctx.sample_palette((u * 0.45 + t * 0.07 + 0.14 * w2).rem_euclid(1.0));
                let ribbon = 0.5 * w1 + 0.5 * w3;
                let ar = 10.0 * (1.0 - w2) + 145.0 * w2;
                let ag = 245.0 * (1.0 - w2) + 210.0 * w2;
                let ab = 225.0 * (1.0 - w2) + 255.0 * w2;
                let curtain = 0.35 + 0.65 * (0.6 * ribbon + 0.4 * w2);
                *slot = clamp_rgb(
                    (f32::from(pr) * 0.60 + ar * 0.40) * curtain,
                    (f32::from(pg) * 0.60 + ag * 0.40) * curtain,
                    (f32::from(pb) * 0.60 + ab * 0.40) * curtain,
                );
            }
            return ModeOutput::Zones24(out);
        }

        self.spawn_accum += ctx.dt * (1.6 + ctx.speed * 2.2);
        while self.spawn_accum >= 1.0 {
            self.spawn_accum -= 1.0;
            if self.drops.len() < 16 {
                self.drops.push(Raindrop {
                    pos: self.rng.range_f32(0.0, (VIRTUAL_ZONE_COUNT - 1) as f32),
                    intensity: self.rng.range_f32(0.75, 1.0),
                    decay_rate: self.rng.range_f32(0.65, 1.35) * (0.65 + 0.45 * ctx.speed),
                    color: ctx.sample_palette(self.rng.next_f32()),
                });
            }
        }
        for d in &mut self.drops {
            d.intensity *= (-ctx.dt * d.decay_rate).exp();
        }
        self.drops.retain(|d| d.intensity > 0.015);

        let base = ctx.sample_palette((self.time * 0.03).rem_euclid(1.0));
        let mut buf = [[
            f32::from(base.0) * 0.07,
            f32::from(base.1) * 0.07,
            f32::from(base.2) * 0.07,
        ]; VIRTUAL_ZONE_COUNT];
        let denom = 2.0 * 2.1 * 2.1;
        for d in &self.drops {
            for (i, c) in buf.iter_mut().enumerate() {
                let dist = i as f32 - d.pos;
                let glow = (-(dist * dist) / denom).exp() * d.intensity;
                if glow > 0.005 {
                    c[0] += f32::from(d.color.0) * glow;
                    c[1] += f32::from(d.color.1) * glow;
                    c[2] += f32::from(d.color.2) * glow;
                }
            }
        }
        ModeOutput::Zones24(buf.map(|c| clamp_rgb(c[0], c[1], c[2])))
    }
}
