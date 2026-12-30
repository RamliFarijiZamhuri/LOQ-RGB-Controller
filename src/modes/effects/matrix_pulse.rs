//! MatrixPulseMode lighting mode.

use super::super::{clamp_rgb, ModeOutput, RenderContext, RgbMode, Rng, VIRTUAL_ZONE_COUNT};
use crate::drivers::base::Rgb;
// --- 5. Matrix Pulse ---
struct MatrixStream {
    pos: f32,
    velocity: f32,
    tail_len: f32,
    brightness: f32,
}

pub struct MatrixPulseMode {
    pub use_palette: bool,
    pub accent_color: Rgb,
    time: f32,
    streams: Vec<MatrixStream>,
    spawn_accum: f32,
    rng: Rng,
}

impl Default for MatrixPulseMode {
    fn default() -> Self {
        Self {
            use_palette: false,
            accent_color: (0, 255, 85),
            time: 0.0,
            streams: Vec::new(),
            spawn_accum: 0.0,
            rng: Rng::new(0x0A72_1490_0005),
        }
    }
}

impl RgbMode for MatrixPulseMode {
    fn id(&self) -> &'static str {
        "matrix_pulse"
    }
    fn name(&self) -> &'static str {
        "Matrix Pulse"
    }
    fn configure(&mut self, s: &super::super::ModeSettings) {
        self.use_palette = s.use_palette_for("matrix_pulse", false);
        self.accent_color = s.accent_for("matrix_pulse", (0, 255, 85));
    }
    fn on_activate(&mut self) {
        self.time = 0.0;
        self.spawn_accum = 0.0;
        self.streams = vec![
            MatrixStream {
                pos: 3.0,
                velocity: 11.0,
                tail_len: 6.5,
                brightness: 1.0,
            },
            MatrixStream {
                pos: 15.0,
                velocity: 9.5,
                tail_len: 5.8,
                brightness: 0.85,
            },
        ];
    }
    fn render(&mut self, ctx: &RenderContext<'_>) -> ModeOutput {
        self.time += ctx.dt * ctx.speed;
        self.spawn_accum += ctx.dt * (1.1 + ctx.speed * 1.15);
        while self.spawn_accum >= 1.0 {
            self.spawn_accum -= 1.0;
            if self.streams.len() < 7 {
                let left = self.rng.chance(0.78);
                let vel = self.rng.range_f32(8.5, 16.5) * (0.65 + 0.55 * ctx.speed);
                self.streams.push(MatrixStream {
                    pos: if left {
                        -2.0
                    } else {
                        (VIRTUAL_ZONE_COUNT + 1) as f32
                    },
                    velocity: if left { vel } else { -vel },
                    tail_len: self.rng.range_f32(4.5, 8.5),
                    brightness: self.rng.range_f32(0.75, 1.0),
                });
            }
        }
        for s in &mut self.streams {
            s.pos += s.velocity * ctx.dt;
        }
        self.streams
            .retain(|s| s.pos >= -10.0 && s.pos <= VIRTUAL_ZONE_COUNT as f32 + 10.0);

        let t = self.time;
        let mut buf = [[0.0_f32; 3]; VIRTUAL_ZONE_COUNT];
        for (i, c) in buf.iter_mut().enumerate() {
            let u = i as f32 / (VIRTUAL_ZONE_COUNT - 1) as f32;
            let hum = 0.5 + 0.5 * (u * 9.0 + t * 2.1).sin();
            let base = if self.use_palette {
                ctx.sample_palette((u * 0.45 + t * 0.06).rem_euclid(1.0))
            } else {
                self.accent_color
            };
            let bed = 0.055 + 0.07 * hum;
            c[0] = f32::from(base.0) * bed;
            c[1] = f32::from(base.1) * bed;
            c[2] = f32::from(base.2) * bed;
        }
        for s in &self.streams {
            let dir = if s.velocity >= 0.0 { 1.0 } else { -1.0 };
            let col = if self.use_palette {
                ctx.sample_palette((s.pos / VIRTUAL_ZONE_COUNT as f32 + t * 0.08).rem_euclid(1.0))
            } else {
                self.accent_color
            };
            let (sr, sg, sb) = (f32::from(col.0), f32::from(col.1), f32::from(col.2));
            for (i, c) in buf.iter_mut().enumerate() {
                let behind = (s.pos - i as f32) * dir;
                if behind >= -1.1 && behind <= s.tail_len {
                    let (head, tail) = if behind < 0.0 {
                        ((-(behind * behind) / 0.35).exp() * s.brightness, 0.0)
                    } else {
                        (
                            (-(behind * behind) / 0.55).exp() * s.brightness,
                            (-behind / (s.tail_len * 0.42)).exp() * s.brightness,
                        )
                    };
                    let glow = head.max(tail);
                    c[0] += sr * glow + (255.0 - sr) * 0.48 * head;
                    c[1] += sg * glow + (255.0 - sg) * 0.48 * head;
                    c[2] += sb * glow + (255.0 - sb) * 0.48 * head;
                }
            }
        }
        ModeOutput::Zones24(buf.map(|c| clamp_rgb(c[0], c[1], c[2])))
    }
}
