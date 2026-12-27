//! MeteorShowerMode lighting mode.

use super::super::{clamp_rgb, ModeOutput, RenderContext, RgbMode, Rng, VIRTUAL_ZONE_COUNT};
use crate::drivers::base::Rgb;
// --- 6. Meteor Shower ---
struct Meteor {
    pos: f32,
    velocity: f32,
    tail_len: f32,
    color: Rgb,
    brightness: f32,
}

pub struct MeteorShowerMode {
    meteors: Vec<Meteor>,
    spawn_accum: f32,
    palette_cursor: f32,
    rng: Rng,
}

impl Default for MeteorShowerMode {
    fn default() -> Self {
        Self {
            meteors: Vec::new(),
            spawn_accum: 0.0,
            palette_cursor: 0.0,
            rng: Rng::new(0x0E7E_0200_0006),
        }
    }
}

impl RgbMode for MeteorShowerMode {
    fn id(&self) -> &'static str {
        "meteor_shower"
    }
    fn name(&self) -> &'static str {
        "Meteor Shower"
    }
    fn on_activate(&mut self) {
        self.spawn_accum = 0.0;
        self.palette_cursor = 0.0;
        self.meteors = vec![Meteor {
            pos: -1.0,
            velocity: 24.0,
            tail_len: 7.5,
            color: (0, 225, 255),
            brightness: 1.0,
        }];
    }
    fn render(&mut self, ctx: &RenderContext<'_>) -> ModeOutput {
        self.spawn_accum += ctx.dt * (0.75 + ctx.speed * 0.85);
        while self.spawn_accum >= 1.0 {
            self.spawn_accum -= 1.0;
            if self.meteors.len() < 5 {
                self.palette_cursor =
                    (self.palette_cursor + self.rng.range_f32(0.17, 0.34)).rem_euclid(1.0);
                let l2r = self.rng.chance(0.80);
                let vel = self.rng.range_f32(16.0, 26.0) * (0.55 + 0.55 * ctx.speed);
                self.meteors.push(Meteor {
                    pos: if l2r {
                        -2.0
                    } else {
                        (VIRTUAL_ZONE_COUNT + 1) as f32
                    },
                    velocity: if l2r { vel } else { -vel },
                    tail_len: self.rng.range_f32(5.5, 9.5),
                    color: ctx.sample_palette(self.palette_cursor),
                    brightness: self.rng.range_f32(0.82, 1.0),
                });
            }
        }
        for m in &mut self.meteors {
            m.pos += m.velocity * ctx.dt;
        }
        self.meteors
            .retain(|m| m.pos >= -14.0 && m.pos <= VIRTUAL_ZONE_COUNT as f32 + 14.0);

        let mut buf = [[4.0_f32, 6.0, 14.0]; VIRTUAL_ZONE_COUNT];
        for m in &self.meteors {
            let dir = if m.velocity >= 0.0 { 1.0 } else { -1.0 };
            for (i, c) in buf.iter_mut().enumerate() {
                let behind = (m.pos - i as f32) * dir;
                if behind >= -1.5 && behind <= m.tail_len * 1.4 {
                    let (head, tail) = if behind < 0.0 {
                        ((-(behind * behind) / 0.45).exp() * m.brightness, 0.0)
                    } else {
                        let raw = (-behind / (m.tail_len * 0.48)).exp() * m.brightness;
                        (
                            (-(behind * behind) / 0.70).exp() * m.brightness,
                            raw.clamp(0.0, 1.0).powf(2.2 * 0.72),
                        )
                    };
                    let amp = head.max(tail);
                    let core = head * 155.0;
                    c[0] += f32::from(m.color.0) * amp + core;
                    c[1] += f32::from(m.color.1) * amp + core;
                    c[2] += f32::from(m.color.2) * amp + core;
                }
            }
        }
        ModeOutput::Zones24(buf.map(|c| clamp_rgb(c[0], c[1], c[2])))
    }
}
