//! Core animated & atmospheric effect modes (11 modes).

use std::f32::consts::{PI, TAU};

use super::{clamp_rgb, lerp_rgb, ModeOutput, RenderContext, RgbMode, Rng, VIRTUAL_ZONE_COUNT};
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
    fn configure(&mut self, s: &super::ModeSettings) {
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
    fn configure(&mut self, s: &super::ModeSettings) {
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

// --- 9. Pulse & Scanner ---
pub struct PulseScannerMode {
    pub cylon: bool,
    pub use_palette: bool,
    pub accent_color: Rgb,
    phase: f32,
    color_phase: f32,
    trail: [[f32; 3]; VIRTUAL_ZONE_COUNT],
}

impl Default for PulseScannerMode {
    fn default() -> Self {
        Self {
            cylon: false,
            use_palette: true,
            accent_color: (0, 230, 255),
            phase: 0.0,
            color_phase: 0.0,
            trail: [[0.0; 3]; VIRTUAL_ZONE_COUNT],
        }
    }
}

impl RgbMode for PulseScannerMode {
    fn id(&self) -> &'static str {
        "pulse_scanner"
    }
    fn name(&self) -> &'static str {
        "Pulse & Scanner"
    }
    fn configure(&mut self, s: &super::ModeSettings) {
        self.cylon = s.pulse_cylon;
        self.use_palette = s.use_palette_for("pulse_scanner", true);
        self.accent_color = s.accent_for("pulse_scanner", (0, 230, 255));
    }
    fn on_activate(&mut self) {
        self.phase = 0.0;
        self.color_phase = 0.0;
        self.trail = [[0.0; 3]; VIRTUAL_ZONE_COUNT];
    }
    fn render(&mut self, ctx: &RenderContext<'_>) -> ModeOutput {
        self.phase += ctx.dt * ctx.speed;
        self.color_phase = (self.color_phase + ctx.dt * 0.08 * ctx.speed).rem_euclid(1.0);
        if !self.cylon {
            let center = (VIRTUAL_ZONE_COUNT - 1) as f32 / 2.0;
            let wave_t = self.phase * 2.1;
            let mut out = [(0, 0, 0); VIRTUAL_ZONE_COUNT];
            for (i, slot) in out.iter_mut().enumerate() {
                let norm = (i as f32 - center).abs() / center;
                let pulse = 0.5 + 0.5 * ((norm * 1.45 - wave_t * 0.45) * TAU).cos();
                let b = 0.14 + 0.86 * pulse.powf(1.65);
                let (pr, pg, pb) = if self.use_palette {
                    ctx.sample_palette((self.color_phase + norm * 0.42).rem_euclid(1.0))
                } else {
                    self.accent_color
                };
                *slot = clamp_rgb(f32::from(pr) * b, f32::from(pg) * b, f32::from(pb) * b);
            }
            return ModeOutput::Zones24(out);
        }

        let head = (0.5 - 0.5 * (self.phase * 2.1).cos()) * (VIRTUAL_ZONE_COUNT - 1) as f32;
        let beam = if self.use_palette {
            ctx.sample_palette(self.color_phase)
        } else {
            self.accent_color
        };
        let decay = (-ctx.dt * (2.4 + ctx.speed * 2.2)).exp();
        let denom = 2.0 * 2.4 * 2.4;
        let mut out = [(0, 0, 0); VIRTUAL_ZONE_COUNT];
        for (i, slot) in out.iter_mut().enumerate() {
            let tr = &mut self.trail[i];
            tr[0] *= decay;
            tr[1] *= decay;
            tr[2] *= decay;
            let d = i as f32 - head;
            let eye = (-(d * d) / denom).exp();
            if eye > 0.01 {
                tr[0] = tr[0].max(f32::from(beam.0) * eye);
                tr[1] = tr[1].max(f32::from(beam.1) * eye);
                tr[2] = tr[2].max(f32::from(beam.2) * eye);
            }
            *slot = clamp_rgb(
                tr[0].max(f32::from(beam.0) * 0.05),
                tr[1].max(f32::from(beam.1) * 0.05),
                tr[2].max(f32::from(beam.2) * 0.05),
            );
        }
        ModeOutput::Zones24(out)
    }
}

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
            let w1 = (d1 * 0.95 - t * 3.8).cos() * (-d1 * 0.14).exp();
            let w2 = (d2 * 1.05 - t * 4.4).cos() * (-d2 * 0.14).exp();
            let amp = (w1 + w2) * 0.5;
            let intensity = 0.10 + 0.90 * ((amp + 0.35) / 1.35).max(0.0).powf(1.45);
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
