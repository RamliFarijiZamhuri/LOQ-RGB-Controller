//! GlitchCyberMode lighting mode.

use super::super::{clamp_rgb, ModeOutput, RenderContext, RgbMode, Rng, VIRTUAL_ZONE_COUNT};
use crate::drivers::base::Rgb;
// --- 3. Glitch Cyber ---
const GLITCH_ACCENTS: &[Rgb] = &[
    (0, 245, 255),
    (255, 24, 175),
    (240, 250, 255),
    (120, 255, 95),
];

struct GlitchBurst {
    start: usize,
    end: usize,
    age: f32,
    duration: f32,
    color: Rgb,
    stutter: bool,
}

pub struct GlitchCyberMode {
    time: f32,
    glitches: Vec<GlitchBurst>,
    next_glitch: f32,
    rng: Rng,
}

impl Default for GlitchCyberMode {
    fn default() -> Self {
        Self {
            time: 0.0,
            glitches: Vec::new(),
            next_glitch: 0.35,
            rng: Rng::new(0x6117_C4BE_0003),
        }
    }
}

impl RgbMode for GlitchCyberMode {
    fn id(&self) -> &'static str {
        "glitch_cyber"
    }
    fn name(&self) -> &'static str {
        "Glitch Cyber"
    }
    fn on_activate(&mut self) {
        self.time = 0.0;
        self.glitches.clear();
        self.next_glitch = 0.25;
    }
    fn render(&mut self, ctx: &RenderContext<'_>) -> ModeOutput {
        self.time += ctx.dt * ctx.speed;
        self.next_glitch -= ctx.dt * (0.55 + ctx.speed * 0.65);
        if self.next_glitch <= 0.0 {
            let zone = self.rng.range_usize(0, 3) as isize;
            let span = self.rng.range_usize(4, 7) as isize;
            let jitter = self.rng.range_usize(0, 2) as isize - 1;
            let start = (zone * 6 + jitter).clamp(0, VIRTUAL_ZONE_COUNT as isize - span) as usize;
            let end = (start + span as usize).min(VIRTUAL_ZONE_COUNT);
            let color = if self.rng.chance(0.55) {
                ctx.sample_palette(self.rng.next_f32())
            } else {
                GLITCH_ACCENTS[self.rng.range_usize(0, GLITCH_ACCENTS.len() - 1)]
            };
            self.glitches.push(GlitchBurst {
                start,
                end,
                age: 0.0,
                duration: self.rng.range_f32(0.06, 0.16),
                color,
                stutter: self.rng.chance(0.55),
            });
            self.next_glitch = self.rng.range_f32(0.28, 1.45);
        }
        for g in &mut self.glitches {
            g.age += ctx.dt;
        }
        self.glitches.retain(|g| g.age < g.duration);

        let t = self.time * 0.45;
        let base = ctx.sample_palette((t * 0.06).rem_euclid(1.0));
        let mut out = [(0, 0, 0); VIRTUAL_ZONE_COUNT];
        for (i, slot) in out.iter_mut().enumerate() {
            let u = i as f32 / (VIRTUAL_ZONE_COUNT - 1) as f32;
            let level = (0.36 + 0.10 * (u * 4.0 + t).sin())
                .clamp(0.0, 1.0)
                .powf(2.2);
            *slot = clamp_rgb(
                f32::from(base.0) * level * 0.85 + 14.0 * level,
                f32::from(base.1) * level * 0.70 + 18.0 * level,
                f32::from(base.2) * level * 0.90 + 68.0 * level,
            );
        }
        for g in &self.glitches {
            let prog = g.age / g.duration.max(0.01);
            if g.stutter && (0.38..=0.58).contains(&prog) {
                continue;
            }
            let strength = (1.0 - prog * 0.55).max(0.0).powf(1.4);
            let col = clamp_rgb(
                f32::from(g.color.0) * strength,
                f32::from(g.color.1) * strength,
                f32::from(g.color.2) * strength,
            );
            for slot in &mut out[g.start..g.end] {
                *slot = col;
            }
        }
        ModeOutput::Zones24(out)
    }
}
