//! PartyBurstMode lighting mode.

use std::f32::consts::TAU;

use super::super::{clamp_rgb, ModeOutput, RenderContext, RgbMode, Rng, VIRTUAL_ZONE_COUNT};
use crate::drivers::base::Rgb;
// --- 7. Party Burst ---
#[derive(Clone, Copy)]
struct ZoneBurst {
    energy: f32,
    color: Rgb,
    flicker_phase: f32,
}

pub struct PartyBurstMode {
    time: f32,
    beat_accum: f32,
    zones: [ZoneBurst; 4],
    rng: Rng,
}

impl Default for PartyBurstMode {
    fn default() -> Self {
        Self {
            time: 0.0,
            beat_accum: 1.0,
            zones: [
                ZoneBurst {
                    energy: 0.2,
                    color: (0, 212, 255),
                    flicker_phase: 0.0,
                },
                ZoneBurst {
                    energy: 0.2,
                    color: (0, 212, 255),
                    flicker_phase: 1.3,
                },
                ZoneBurst {
                    energy: 0.2,
                    color: (0, 212, 255),
                    flicker_phase: 2.6,
                },
                ZoneBurst {
                    energy: 0.2,
                    color: (0, 212, 255),
                    flicker_phase: 3.9,
                },
            ],
            rng: Rng::new(0xBA27_4B05_0007),
        }
    }
}

impl RgbMode for PartyBurstMode {
    fn id(&self) -> &'static str {
        "party_burst"
    }
    fn name(&self) -> &'static str {
        "Party Burst"
    }
    fn on_activate(&mut self) {
        self.time = 0.0;
        self.beat_accum = 1.0;
        for (i, z) in self.zones.iter_mut().enumerate() {
            z.energy = 0.0;
            z.flicker_phase = i as f32 * 1.7;
        }
    }
    fn render(&mut self, ctx: &RenderContext<'_>) -> ModeOutput {
        self.time += ctx.dt * ctx.speed;
        self.beat_accum += ctx.dt * (1.8 + ctx.speed * 2.8);
        while self.beat_accum >= 1.0 {
            self.beat_accum -= 1.0;
            let count = if self.rng.chance(0.45) { 2 } else { 1 };
            let first = self.rng.range_usize(0, 3);
            let second = (first + self.rng.range_usize(1, 3)) % 4;
            let targets = [first, second];
            for &z_idx in &targets[..count] {
                self.zones[z_idx].energy = self.rng.range_f32(0.85, 1.0);
                self.zones[z_idx].color = ctx.sample_palette(self.rng.next_f32());
                self.zones[z_idx].flicker_phase = self.rng.range_f32(0.0, TAU);
            }
        }
        let decay = (-ctx.dt * (2.8 + ctx.speed * 2.1)).exp();
        for z in &mut self.zones {
            z.energy *= decay;
        }

        let mut buf = [[0.0_f32; 3]; VIRTUAL_ZONE_COUNT];
        let centers = [2.5_f32, 8.5, 14.5, 20.5];
        let denom = 2.0 * 3.1 * 3.1;
        for (idx, z) in self.zones.iter().enumerate() {
            if z.energy < 0.01 {
                continue;
            }
            let flicker = 0.78 + 0.22 * (self.time * 24.0 + z.flicker_phase).sin();
            let amp = (z.energy * flicker).clamp(0.0, 1.0).powi(2);
            for (i, c) in buf.iter_mut().enumerate() {
                let d = i as f32 - centers[idx];
                let w = (-(d * d) / denom).exp() * amp;
                if w > 0.005 {
                    c[0] += f32::from(z.color.0) * w;
                    c[1] += f32::from(z.color.1) * w;
                    c[2] += f32::from(z.color.2) * w;
                }
            }
        }
        let floor = ctx.sample_palette((self.time * 0.14).rem_euclid(1.0));
        ModeOutput::Zones24(buf.map(|c| {
            clamp_rgb(
                c[0] + f32::from(floor.0) * 0.08,
                c[1] + f32::from(floor.1) * 0.08,
                c[2] + f32::from(floor.2) * 0.08,
            )
        }))
    }
}
