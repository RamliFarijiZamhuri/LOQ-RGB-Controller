//! Lighting mode contract, shared math helpers, tiny seeded PRNG, and core mode registry.

pub mod effects;
pub mod reactive;
pub mod wave;

use crate::drivers::base::Rgb;
use crate::engine::palettes::{get_palette, sample_palette};

pub const PHYSICAL_ZONE_COUNT: usize = 4;
pub const VIRTUAL_ZONE_COUNT: usize = 24;

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum ModeOutput {
    Zones4([Rgb; PHYSICAL_ZONE_COUNT]),
    Zones24([Rgb; VIRTUAL_ZONE_COUNT]),
}

pub fn clamp_rgb(r: f32, g: f32, b: f32) -> Rgb {
    let ch = |v: f32| {
        if v.is_nan() {
            0
        } else {
            v.round_ties_even().clamp(0.0, 255.0) as u8
        }
    };
    (ch(r), ch(g), ch(b))
}

pub fn lerp_rgb(a: Rgb, b: Rgb, t: f32) -> Rgb {
    let t = t.clamp(0.0, 1.0);
    clamp_rgb(
        f32::from(a.0) + (f32::from(b.0) - f32::from(a.0)) * t,
        f32::from(a.1) + (f32::from(b.1) - f32::from(a.1)) * t,
        f32::from(a.2) + (f32::from(b.2) - f32::from(a.2)) * t,
    )
}

/// Tiny zero-dependency xorshift64 PRNG (deterministic in unit tests, seeded in runtime).
#[derive(Debug, Clone)]
pub struct Rng(u64);

impl Rng {
    pub fn new(seed: u64) -> Self {
        Self(if seed == 0 {
            0x9E37_79B9_7F4A_7C15
        } else {
            seed
        })
    }

    pub fn next_u64(&mut self) -> u64 {
        let mut x = self.0;
        x ^= x << 13;
        x ^= x >> 7;
        x ^= x << 17;
        self.0 = x;
        x
    }

    pub fn next_f32(&mut self) -> f32 {
        ((self.next_u64() >> 40) as f32) / ((1u32 << 24) as f32)
    }

    pub fn range_f32(&mut self, low: f32, high: f32) -> f32 {
        low + self.next_f32() * (high - low)
    }

    pub fn range_usize(&mut self, low: usize, high_inclusive: usize) -> usize {
        if high_inclusive <= low {
            return low;
        }
        low + (self.next_u64() as usize) % (high_inclusive - low + 1)
    }

    pub fn chance(&mut self, probability: f32) -> bool {
        self.next_f32() < probability
    }

    pub fn triangular(&mut self, low: f32, high: f32, mode: f32) -> f32 {
        let u = self.next_f32();
        let c = ((mode - low) / (high - low)).clamp(0.0, 1.0);
        if u < c {
            low + (u * (high - low) * (mode - low)).sqrt()
        } else {
            high - ((1.0 - u) * (high - low) * (high - mode)).sqrt()
        }
    }
}

/// Shared per-frame render context passed to the active `RgbMode`.
pub struct RenderContext<'a> {
    pub dt: f32,
    pub speed: f32,
    pub palette_colors: &'a [Rgb],
}

impl<'a> RenderContext<'a> {
    pub fn new(dt: f32, speed: f32, palette_name: &str) -> Self {
        Self {
            dt: dt.clamp(0.0, 0.25),
            speed: speed.clamp(0.2, 3.0),
            palette_colors: get_palette(palette_name),
        }
    }

    pub fn sample_palette(&self, position: f32) -> Rgb {
        sample_palette(self.palette_colors, position)
    }
}

/// Runtime per-mode options mirrored from `config.json` (same keys as Python v2.1.0).
#[derive(Debug, Clone)]
pub struct ModeSettings {
    pub static_colors: [Rgb; 4],
    pub wave_flow_right: bool,
    pub reactive_base_glow: bool,
    pub reactive_use_palette: bool,
    pub reactive_color: Rgb,
    pub pulse_cylon: bool,
    pub aurora_raindrop: bool,
    pub ambilight_boost: i32,
    pub dual_clash_right_color: Rgb,
    pub audio_left_right: bool,
    pub audio_zone_colors: [Rgb; 4],
    pub step_ladder_zone_colors: [Rgb; 4],
    pub accent_use_palette: std::collections::BTreeMap<String, bool>,
    pub accent_colors: std::collections::BTreeMap<String, Rgb>,
}

impl ModeSettings {
    pub fn use_palette_for(&self, mode_id: &str, default: bool) -> bool {
        self.accent_use_palette
            .get(mode_id)
            .copied()
            .unwrap_or(default)
    }

    pub fn accent_for(&self, mode_id: &str, default: Rgb) -> Rgb {
        self.accent_colors.get(mode_id).copied().unwrap_or(default)
    }
}

pub trait RgbMode: Send {
    fn id(&self) -> &'static str;
    fn name(&self) -> &'static str;
    fn is_animated(&self) -> bool {
        true
    }
    fn bypass_smoothing(&self) -> bool {
        false
    }
    fn configure(&mut self, _settings: &ModeSettings) {}
    fn on_raw_key(
        &mut self,
        _vk: u16,
        _make_code: u16,
        _is_e0: bool,
        _is_down: bool,
        _palette: &[Rgb],
    ) {
    }
    fn on_activate(&mut self) {}
    fn on_deactivate(&mut self) {}
    fn status_text(&self) -> Option<String> {
        None
    }
    fn render(&mut self, ctx: &RenderContext<'_>) -> ModeOutput;
}

/// All 19 core (non-audio / non-sysmon / non-screen / non-rawinput) built-in modes.
pub fn core_modes() -> Vec<Box<dyn RgbMode>> {
    vec![
        Box::new(wave::StaticMode::default()),
        Box::new(wave::SmoothWaveMode::default()),
        Box::new(wave::CyberpunkWaveMode::default()),
        Box::new(wave::ColorCycleMode::default()),
        Box::new(wave::BreathingGlowMode::default()),
        Box::new(wave::HeartbeatMode::default()),
        Box::new(wave::DualClashMode::default()),
        Box::new(wave::StepLadderMode::default()),
        Box::new(effects::AuroraRainMode::default()),
        Box::new(effects::CampfireMode::default()),
        Box::new(effects::GlitchCyberMode::default()),
        Box::new(effects::LightningStormMode::default()),
        Box::new(effects::MatrixPulseMode::default()),
        Box::new(effects::MeteorShowerMode::default()),
        Box::new(effects::PartyBurstMode::default()),
        Box::new(effects::PoliceStrobeMode::default()),
        Box::new(effects::PulseScannerMode::default()),
        Box::new(effects::QuantumRippleMode::default()),
        Box::new(effects::StarlightMode::default()),
    ]
}

/// All 24/24 built-in modes (19 core + 5 reactive/telemetry modes).
pub fn all_modes() -> Vec<Box<dyn RgbMode>> {
    let mut list = core_modes();
    list.extend(vec![
        Box::new(reactive::AudioVisualizerMode::default()) as Box<dyn RgbMode>,
        Box::new(reactive::SystemMonitorMode::default()),
        Box::new(reactive::ScreenAmbilightMode::default()),
        Box::new(reactive::RippleTypeMode::default()),
        Box::new(reactive::WpmHeatmapMode::default()),
    ]);
    list
}
