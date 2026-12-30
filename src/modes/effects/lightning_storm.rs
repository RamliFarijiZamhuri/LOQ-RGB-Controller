//! LightningStormMode lighting mode.

use super::super::{clamp_rgb, ModeOutput, RenderContext, RgbMode, Rng, VIRTUAL_ZONE_COUNT};
// --- 4. Lightning Storm ---
struct Bolt {
    center: f32,
    age: f32,
    strength: f32,
    double_flash: bool,
    width: f32,
}

pub struct LightningStormMode {
    time: f32,
    bolts: Vec<Bolt>,
    next_strike: f32,
    rng: Rng,
}

impl Default for LightningStormMode {
    fn default() -> Self {
        Self {
            time: 0.0,
            bolts: Vec::new(),
            next_strike: 0.35,
            rng: Rng::new(0x1164_7570_0004),
        }
    }
}

impl RgbMode for LightningStormMode {
    fn id(&self) -> &'static str {
        "lightning_storm"
    }
    fn name(&self) -> &'static str {
        "Lightning Storm"
    }
    fn on_activate(&mut self) {
        self.time = 0.0;
        self.bolts.clear();
        self.next_strike = 0.25;
    }
    fn render(&mut self, ctx: &RenderContext<'_>) -> ModeOutput {
        self.time += ctx.dt * ctx.speed;
        self.next_strike -= ctx.dt * (0.65 + ctx.speed * 0.55);
        if self.next_strike <= 0.0 {
            self.bolts.push(Bolt {
                center: self.rng.range_f32(1.0, (VIRTUAL_ZONE_COUNT - 2) as f32),
                age: 0.0,
                strength: self.rng.range_f32(0.85, 1.0),
                double_flash: self.rng.chance(0.60),
                width: self.rng.range_f32(2.6, 5.2),
            });
            self.next_strike = self.rng.range_f32(0.55, 2.4);
        }
        for b in &mut self.bolts {
            b.age += ctx.dt;
        }
        self.bolts.retain(|b| b.age < 0.72);

        let t = self.time * 0.75;
        let mut buf = [[0.0_f32; 3]; VIRTUAL_ZONE_COUNT];
        for (i, c) in buf.iter_mut().enumerate() {
            let u = i as f32 / (VIRTUAL_ZONE_COUNT - 1) as f32;
            let cloud = 0.5 + 0.5 * (u * 4.4 + t * 0.9).sin();
            let violet = 0.5 + 0.5 * (u * 6.8 - t * 0.65 + 1.7).sin();
            c[0] = 10.0 + 30.0 * violet;
            c[1] = 14.0 + 24.0 * cloud;
            c[2] = 58.0 + 56.0 * (0.6 * cloud + 0.4 * violet);
        }
        for b in &self.bolts {
            let f1 = (-b.age * 11.5).exp();
            let f2 = if b.double_flash && b.age >= 0.095 {
                0.85 * (-(b.age - 0.095) * 14.0).exp()
            } else {
                0.0
            };
            let env = ((f1 + f2) * b.strength).min(1.0);
            if env <= 0.01 {
                continue;
            }
            for (i, c) in buf.iter_mut().enumerate() {
                let d = (i as f32 - b.center) / b.width;
                let power = env * (-0.5 * d * d).exp();
                if power > 0.008 {
                    let core = power.powf(1.35);
                    c[0] += 235.0 * core + 55.0 * power;
                    c[1] += 248.0 * core + 175.0 * power;
                    c[2] += 255.0 * power * 1.15;
                }
            }
        }
        ModeOutput::Zones24(buf.map(|c| clamp_rgb(c[0], c[1], c[2])))
    }
}
