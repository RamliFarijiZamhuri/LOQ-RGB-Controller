//! Reactive & external-telemetry modes (5 modes):
//! Audio Visualizer, System Monitor, Screen Ambilight, Ripple Type, and WPM Heatmap.

use std::collections::VecDeque;
use std::f32::consts::{PI, TAU};
use std::time::Instant;

use super::{clamp_rgb, lerp_rgb, ModeOutput, RenderContext, RgbMode, VIRTUAL_ZONE_COUNT};
use crate::drivers::base::Rgb;
use crate::engine::palettes::sample_palette;
use crate::platform::ambilight::capture_4_slices;
use crate::platform::audio::{AudioPeak, AudioPeakMeter};
use crate::platform::sysmon::{SysMetrics, SysMonitor};

// --- 1. Music Visualizer (WASAPI read-only peak meter, zero mic access) ---
pub struct AudioVisualizerMode {
    pub use_palette: bool,
    pub zone_colors: [Rgb; 4],
    pub left_right: bool,
    meter: AudioPeakMeter,
    override_peak: Option<AudioPeak>,
    env_l: f32,
    env_r: f32,
    slow_avg: f32,
    smooth_beat: f32,
    peak_ref: f32,
    phase: f32,
}

impl Default for AudioVisualizerMode {
    fn default() -> Self {
        Self {
            use_palette: true,
            zone_colors: [(0, 212, 255), (0, 150, 255), (130, 80, 255), (255, 40, 180)],
            left_right: false,
            meter: AudioPeakMeter::new(),
            override_peak: None,
            env_l: 0.0,
            env_r: 0.0,
            slow_avg: 0.0,
            smooth_beat: 0.0,
            peak_ref: 0.35,
            phase: 0.0,
        }
    }
}

impl AudioVisualizerMode {
    #[cfg(test)]
    pub fn set_test_peak(&mut self, peak: AudioPeak) {
        self.override_peak = Some(peak);
    }
}

impl RgbMode for AudioVisualizerMode {
    fn id(&self) -> &'static str {
        "audio_visualizer"
    }
    fn name(&self) -> &'static str {
        "Music Visualizer"
    }
    fn configure(&mut self, s: &super::ModeSettings) {
        self.use_palette = s.use_palette_for("audio_visualizer", true);
        self.left_right = s.audio_left_right;
        self.zone_colors = s.audio_zone_colors;
    }
    fn on_activate(&mut self) {
        self.env_l = 0.0;
        self.env_r = 0.0;
        self.slow_avg = 0.0;
        self.smooth_beat = 0.0;
        self.peak_ref = 0.35;
        self.phase = 0.0;
    }
    fn on_deactivate(&mut self) {
        self.meter.close();
    }
    fn render(&mut self, ctx: &RenderContext<'_>) -> ModeOutput {
        let p = self.override_peak.unwrap_or_else(|| self.meter.read());
        let loud = p.master.max(p.left).max(p.right);
        if loud > self.peak_ref {
            self.peak_ref += (loud - self.peak_ref) * (1.0 - (-ctx.dt * 12.0).exp());
        } else {
            let decay = 1.0 - (-ctx.dt * 0.45).exp();
            self.peak_ref = (self.peak_ref + (loud - self.peak_ref) * decay).max(0.18);
        }

        let norm_l = (p.left / self.peak_ref).clamp(0.0, 1.0);
        let norm_r = (p.right / self.peak_ref).clamp(0.0, 1.0);
        let avg_in = (norm_l + norm_r) * 0.5;
        self.slow_avg += (avg_in - self.slow_avg) * (1.0 - (-ctx.dt * 3.0).exp());
        let raw_beat = ((avg_in - self.slow_avg * 0.72) * 2.0).clamp(0.0, 1.0);
        let beat_alpha = if raw_beat > self.smooth_beat {
            1.0 - (-ctx.dt * 14.0).exp()
        } else {
            1.0 - (-ctx.dt * 5.0).exp()
        };
        self.smooth_beat += (raw_beat - self.smooth_beat) * beat_alpha;

        let attack = 1.0 - (-ctx.dt * 16.0).exp();
        let decay = 1.0 - (-ctx.dt * (3.5 + ctx.speed * 3.0)).exp();
        self.env_l += (norm_l - self.env_l) * if norm_l > self.env_l { attack } else { decay };
        self.env_r += (norm_r - self.env_r) * if norm_r > self.env_r { attack } else { decay };
        self.phase = (self.phase + ctx.dt * (0.04 + self.smooth_beat * 0.24 + avg_in * 0.08))
            .rem_euclid(1.0);

        let lit_l = (self.env_l.powf(1.55) * 0.80 + self.smooth_beat * 0.10).clamp(0.0, 1.0);
        let lit_r = (self.env_r.powf(1.55) * 0.80 + self.smooth_beat * 0.10).clamp(0.0, 1.0);

        let max_idx = (VIRTUAL_ZONE_COUNT - 1) as f32;
        let mut out = [(0, 0, 0); VIRTUAL_ZONE_COUNT];
        for (i, slot) in out.iter_mut().enumerate() {
            let (dist, lit) = if self.left_right {
                (i as f32 / max_idx, (lit_l + lit_r) * 0.5)
            } else if i < 12 {
                ((11.0 - i as f32) / 11.0, lit_l)
            } else {
                ((i as f32 - 12.0) / 11.0, lit_r)
            };

            let gate = (lit * 5.0).clamp(0.0, 1.0);
            let edge = ((lit + 0.14 - dist) / 0.28).clamp(0.0, 1.0);
            let smooth = edge * edge * (3.0 - 2.0 * edge);
            let intensity = 0.04 + 0.92 * smooth * gate;
            let (r, g, b) = if self.use_palette {
                ctx.sample_palette((self.phase + dist * 0.58).rem_euclid(1.0))
            } else {
                sample_palette(&self.zone_colors, dist)
            };
            *slot = clamp_rgb(
                f32::from(r) * intensity,
                f32::from(g) * intensity,
                f32::from(b) * intensity,
            );
        }
        ModeOutput::Zones24(out)
    }
}

// --- 2. System Monitor (Win32 CPU% & RAM%) ---
const CPU_STOPS: &[(f32, Rgb)] = &[
    (0.0, (0, 230, 120)),
    (40.0, (130, 245, 20)),
    (70.0, (255, 165, 0)),
    (90.0, (255, 20, 20)),
    (100.0, (255, 0, 50)),
];

const RAM_STOPS: &[(f32, Rgb)] = &[
    (0.0, (0, 220, 255)),
    (50.0, (25, 120, 255)),
    (75.0, (175, 45, 255)),
    (90.0, (255, 20, 120)),
    (100.0, (255, 0, 40)),
];

fn gradient_100(stops: &[(f32, Rgb)], value: f32) -> Rgb {
    let v = value.clamp(0.0, 100.0);
    for pair in stops.windows(2) {
        let (v0, c0) = pair[0];
        let (v1, c1) = pair[1];
        if v <= v1 {
            return lerp_rgb(c0, c1, (v - v0) / (v1 - v0).max(1e-6));
        }
    }
    stops[stops.len() - 1].1
}

pub struct SystemMonitorMode {
    monitor: SysMonitor,
    override_metrics: Option<SysMetrics>,
    last_poll: Option<Instant>,
    target_cpu: f32,
    target_ram: f32,
    smooth_cpu: f32,
    smooth_ram: f32,
    pulse_phase: f32,
}

impl Default for SystemMonitorMode {
    fn default() -> Self {
        Self {
            monitor: SysMonitor::default(),
            override_metrics: None,
            last_poll: None,
            target_cpu: 0.0,
            target_ram: 0.0,
            smooth_cpu: 0.0,
            smooth_ram: 0.0,
            pulse_phase: 0.0,
        }
    }
}

impl SystemMonitorMode {
    #[cfg(test)]
    pub fn set_test_metrics(&mut self, metrics: SysMetrics) {
        self.override_metrics = Some(metrics);
        self.target_cpu = metrics.cpu_percent.clamp(0.0, 100.0);
        self.target_ram = metrics.ram_percent.clamp(0.0, 100.0);
    }
}

impl RgbMode for SystemMonitorMode {
    fn id(&self) -> &'static str {
        "system_monitor"
    }
    fn name(&self) -> &'static str {
        "System Monitor"
    }
    fn status_text(&self) -> Option<String> {
        Some(format!(
            "CPU {:.0}%  |  RAM {:.0}%",
            self.smooth_cpu, self.smooth_ram
        ))
    }
    fn on_activate(&mut self) {
        if self.override_metrics.is_none() {
            let m = self.monitor.sample();
            self.target_ram = m.ram_percent;
            self.smooth_ram = m.ram_percent;
        }
        self.last_poll = Some(Instant::now());
        self.pulse_phase = 0.0;
    }
    fn render(&mut self, ctx: &RenderContext<'_>) -> ModeOutput {
        if self.override_metrics.is_none()
            && self
                .last_poll
                .is_none_or(|t| t.elapsed().as_secs_f32() >= 0.6)
        {
            let m = self.monitor.sample();
            self.target_cpu = m.cpu_percent;
            self.target_ram = m.ram_percent;
            self.last_poll = Some(Instant::now());
        }
        let alpha = (ctx.dt * (2.5 + ctx.speed * 1.5)).min(1.0);
        self.smooth_cpu += (self.target_cpu - self.smooth_cpu) * alpha;
        self.smooth_ram += (self.target_ram - self.smooth_ram) * alpha;
        self.pulse_phase = (self.pulse_phase + ctx.dt * 4.0 * ctx.speed.max(0.5)).rem_euclid(TAU);

        let mut cpu_p = gradient_100(CPU_STOPS, self.smooth_cpu);
        let cpu_s_scale = 0.45 + 0.55 * (self.smooth_cpu / 100.0);
        if self.smooth_cpu >= 85.0 {
            let alert = 0.65 + 0.35 * self.pulse_phase.sin();
            cpu_p = clamp_rgb(
                f32::from(cpu_p.0) * alert,
                f32::from(cpu_p.1) * alert,
                f32::from(cpu_p.2) * alert,
            );
        }
        let cpu_s = clamp_rgb(
            f32::from(cpu_p.0) * cpu_s_scale,
            f32::from(cpu_p.1) * cpu_s_scale,
            f32::from(cpu_p.2) * cpu_s_scale,
        );

        let mut ram_p = gradient_100(RAM_STOPS, self.smooth_ram);
        let ram_s_scale = 0.45 + 0.55 * (self.smooth_ram / 100.0);
        if self.smooth_ram >= 88.0 {
            let alert = 0.65 + 0.35 * (self.pulse_phase + PI * 0.5).sin();
            ram_p = clamp_rgb(
                f32::from(ram_p.0) * alert,
                f32::from(ram_p.1) * alert,
                f32::from(ram_p.2) * alert,
            );
        }
        let ram_s = clamp_rgb(
            f32::from(ram_p.0) * ram_s_scale,
            f32::from(ram_p.1) * ram_s_scale,
            f32::from(ram_p.2) * ram_s_scale,
        );

        ModeOutput::Zones4([cpu_p, cpu_s, ram_p, ram_s])
    }
}

// --- 3. Screen Ambilight (Win32 GDI 4-slice capture) ---
pub struct ScreenAmbilightMode {
    pub boost_percent: i32,
    zones: [Rgb; 4],
    override_capture: bool,
    last_capture: Option<Instant>,
}

impl Default for ScreenAmbilightMode {
    fn default() -> Self {
        Self {
            boost_percent: 135,
            zones: [(0, 0, 0); 4],
            override_capture: false,
            last_capture: None,
        }
    }
}

impl ScreenAmbilightMode {
    #[cfg(test)]
    pub fn set_test_slices(&mut self, slices: [Rgb; 4]) {
        self.zones = slices;
        self.override_capture = true;
    }
}

impl RgbMode for ScreenAmbilightMode {
    fn id(&self) -> &'static str {
        "screen_ambilight"
    }
    fn name(&self) -> &'static str {
        "Screen Ambilight"
    }
    fn configure(&mut self, s: &super::ModeSettings) {
        self.boost_percent = s.ambilight_boost.clamp(100, 180);
    }
    fn on_activate(&mut self) {
        self.last_capture = None;
    }
    fn render(&mut self, ctx: &RenderContext<'_>) -> ModeOutput {
        let hz = (5.5 + ctx.speed * 3.0).clamp(4.0, 15.0);
        let interval = 1.0 / hz;
        if !self.override_capture
            && self
                .last_capture
                .is_none_or(|t| t.elapsed().as_secs_f32() >= interval)
        {
            let boost = (self.boost_percent.clamp(100, 180) as f32) / 100.0;
            self.zones = capture_4_slices(boost);
            self.last_capture = Some(Instant::now());
        }
        ModeOutput::Zones4(self.zones)
    }
}

// --- 4. Ripple Type (internal keyboard events injected from Raw Input in Fase 4) ---
const ZONE_CENTERS: [f32; 4] = [2.5, 8.5, 14.5, 20.5];

pub fn map_raw_key_to_loq_zone(vk: u16, make_code: u16, is_e0: bool) -> usize {
    match vk {
        0x10 => {
            if make_code == 0x36 {
                2
            } else {
                0
            }
        }
        0xA0 | 0xA2 | 0xA4 => 0,
        0xA1 | 0xA3 | 0xA5 => 2,
        0x11 | 0x12 => {
            if is_e0 {
                2
            } else {
                0
            }
        }
        0x0D => {
            if is_e0 {
                3
            } else {
                2
            }
        }
        0x1B
        | 0x09
        | 0x14
        | 0x5B
        | 0x70..=0x73
        | 0xC0
        | 0x31..=0x34
        | 0x51
        | 0x57
        | 0x45
        | 0x52
        | 0x41
        | 0x53
        | 0x44
        | 0x46
        | 0x5A
        | 0x58
        | 0x43
        | 0x56 => 0,
        0x20
        | 0x74..=0x77
        | 0x35..=0x38
        | 0x54
        | 0x59
        | 0x55
        | 0x49
        | 0x47
        | 0x48
        | 0x4A
        | 0x4B
        | 0x42
        | 0x4E
        | 0x4D => 1,
        0x08
        | 0x5C
        | 0x5D
        | 0x78..=0x7B
        | 0x39
        | 0x30
        | 0xBD
        | 0xBB
        | 0x4F
        | 0x50
        | 0xDB
        | 0xDD
        | 0xDC
        | 0x4C
        | 0xBA
        | 0xDE
        | 0xBC
        | 0xBE
        | 0xBF => 2,
        0x21..=0x28 | 0x2C..=0x2E | 0x90 | 0x91 | 0x13 | 0x60..=0x6F => 3,
        _ => 1,
    }
}

struct RippleWave {
    origin: f32,
    age: f32,
    color: Rgb,
}

pub struct RippleTypeMode {
    pub base_glow: bool,
    pub use_palette: bool,
    pub accent_color: Rgb,
    ripples: Vec<RippleWave>,
    palette_phase: f32,
    elapsed: f32,
    key_count: u64,
}

impl Default for RippleTypeMode {
    fn default() -> Self {
        Self {
            base_glow: false,
            use_palette: true,
            accent_color: (0, 230, 255),
            ripples: Vec::new(),
            palette_phase: 0.0,
            elapsed: 0.0,
            key_count: 0,
        }
    }
}

impl RippleTypeMode {
    pub fn on_key_event(&mut self, vk: u16, make_code: u16, is_e0: bool, palette: &[Rgb]) {
        self.key_count = self.key_count.saturating_add(1);
        let zone = map_raw_key_to_loq_zone(vk, make_code, is_e0);
        let color = if self.use_palette {
            self.palette_phase = (self.palette_phase + 0.11).rem_euclid(1.0);
            sample_palette(palette, self.palette_phase)
        } else {
            self.accent_color
        };
        if self.ripples.len() >= 14 {
            self.ripples.remove(0);
        }
        self.ripples.push(RippleWave {
            origin: ZONE_CENTERS[zone],
            age: 0.0,
            color,
        });
    }
}

impl RgbMode for RippleTypeMode {
    fn id(&self) -> &'static str {
        "ripple_type"
    }
    fn name(&self) -> &'static str {
        "Ripple Type"
    }
    fn bypass_smoothing(&self) -> bool {
        true
    }
    fn configure(&mut self, s: &super::ModeSettings) {
        self.base_glow = s.reactive_base_glow;
        self.use_palette = s.reactive_use_palette;
        self.accent_color = s.reactive_color;
    }
    fn on_raw_key(&mut self, vk: u16, make_code: u16, is_e0: bool, is_down: bool, palette: &[Rgb]) {
        if is_down {
            self.on_key_event(vk, make_code, is_e0, palette);
        }
    }
    fn on_activate(&mut self) {
        self.ripples.clear();
        self.elapsed = 0.0;
        self.key_count = 0;
    }
    fn status_text(&self) -> Option<String> {
        Some(if self.key_count == 0 {
            "Type to ripple".to_string()
        } else {
            format!("Keys: {}", self.key_count)
        })
    }
    fn render(&mut self, ctx: &RenderContext<'_>) -> ModeOutput {
        self.elapsed += ctx.dt;
        let wave_speed = 11.0 + ctx.speed * 13.0;
        let max_age = (1.9 / ctx.speed.max(0.45)).max(0.55);
        for r in &mut self.ripples {
            r.age += ctx.dt;
        }
        self.ripples.retain(|r| r.age < max_age);

        if !self.base_glow && self.ripples.is_empty() {
            return ModeOutput::Zones24([(0, 0, 0); VIRTUAL_ZONE_COUNT]);
        }

        let mut buf = [[0.0_f32; 3]; VIRTUAL_ZONE_COUNT];
        if self.base_glow {
            for (i, c) in buf.iter_mut().enumerate() {
                let bg = if self.use_palette {
                    ctx.sample_palette(
                        (i as f32 / VIRTUAL_ZONE_COUNT as f32 + self.elapsed * 0.04)
                            .rem_euclid(1.0),
                    )
                } else {
                    self.accent_color
                };
                c[0] = f32::from(bg.0) * 0.08;
                c[1] = f32::from(bg.1) * 0.08;
                c[2] = f32::from(bg.2) * 0.08;
            }
        }
        let ring_denom = 2.0 * 3.2 * 3.2;
        for rip in &self.ripples {
            let radius = rip.age * wave_speed;
            let env = (1.0 - rip.age / max_age).powf(1.65);
            let core_env = (-rip.age * (3.5 + ctx.speed * 2.5)).exp();
            for (i, c) in buf.iter_mut().enumerate() {
                let dist = (i as f32 - rip.origin).abs();
                let ring_d = dist - radius;
                let intensity = ((-(ring_d * ring_d) / ring_denom).exp() * env
                    + (-(dist * dist) / 14.0).exp() * core_env * 0.9)
                    .min(1.25);
                if intensity > 0.005 {
                    c[0] += f32::from(rip.color.0) * intensity;
                    c[1] += f32::from(rip.color.1) * intensity;
                    c[2] += f32::from(rip.color.2) * intensity;
                }
            }
        }
        ModeOutput::Zones24(buf.map(|c| {
            let rgb = clamp_rgb(c[0], c[1], c[2]);
            if !self.base_glow && rgb.0 < 6 && rgb.1 < 6 && rgb.2 < 6 {
                (0, 0, 0)
            } else {
                rgb
            }
        }))
    }
}

// --- 5. WPM Heatmap (internal keyboard events injected from Raw Input in Fase 4) ---
const HEATMAP_STOPS: &[(f32, Rgb)] = &[
    (0.00, (14, 58, 190)),
    (0.32, (0, 215, 130)),
    (0.66, (255, 132, 0)),
    (1.00, (255, 22, 18)),
];

fn sample_heatmap(heat: f32) -> Rgb {
    let h = heat.clamp(0.0, 1.0);
    for pair in HEATMAP_STOPS.windows(2) {
        let (h0, c0) = pair[0];
        let (h1, c1) = pair[1];
        if h >= h0 && h <= h1 {
            return lerp_rgb(c0, c1, (h - h0) / (h1 - h0).max(1e-6));
        }
    }
    HEATMAP_STOPS[HEATMAP_STOPS.len() - 1].1
}

pub struct WpmHeatmapMode {
    keystrokes: VecDeque<f32>,
    elapsed: f32,
    smoothed_wpm: f32,
    pulse_energy: f32,
}

impl Default for WpmHeatmapMode {
    fn default() -> Self {
        Self {
            keystrokes: VecDeque::new(),
            elapsed: 0.0,
            smoothed_wpm: 0.0,
            pulse_energy: 0.0,
        }
    }
}

impl WpmHeatmapMode {
    pub fn on_key_down(&mut self, vk: u16) {
        // Ignore modifier & lock keys just like Python `IGNORED_MODIFIER_VKS`.
        if matches!(
            vk,
            0x10 | 0xA0
                | 0xA1
                | 0x11
                | 0xA2
                | 0xA3
                | 0x12
                | 0xA4
                | 0xA5
                | 0x5B
                | 0x5C
                | 0x14
                | 0x90
                | 0x91
        ) {
            return;
        }
        self.keystrokes.push_back(self.elapsed);
        self.pulse_energy = (self.pulse_energy + 0.35).min(1.0);
    }
}

impl RgbMode for WpmHeatmapMode {
    fn id(&self) -> &'static str {
        "wpm_heatmap"
    }
    fn name(&self) -> &'static str {
        "WPM Heatmap"
    }
    fn status_text(&self) -> Option<String> {
        let heat = (self.smoothed_wpm / 95.0).min(1.0);
        let tier = if heat < 0.22 {
            "Cool Blue"
        } else if heat < 0.52 {
            "Steady Green"
        } else if heat < 0.80 {
            "Warm Orange"
        } else {
            "Blazing Red"
        };
        Some(format!(
            "Live Speed: {:.0} WPM  •  {tier}",
            self.smoothed_wpm
        ))
    }
    fn on_raw_key(
        &mut self,
        vk: u16,
        _make_code: u16,
        _is_e0: bool,
        is_down: bool,
        _palette: &[Rgb],
    ) {
        if is_down {
            self.on_key_down(vk);
        }
    }
    fn on_activate(&mut self) {
        self.keystrokes.clear();
        self.elapsed = 0.0;
        self.smoothed_wpm = 0.0;
        self.pulse_energy = 0.0;
    }
    fn render(&mut self, ctx: &RenderContext<'_>) -> ModeOutput {
        self.elapsed += ctx.dt;
        let window = 8.0_f32;
        let cutoff = self.elapsed - window;
        while self.keystrokes.front().is_some_and(|&ts| ts < cutoff) {
            self.keystrokes.pop_front();
        }
        let raw_wpm = (self.keystrokes.len() as f32 / 5.0) * (60.0 / window);
        let tau = if raw_wpm >= self.smoothed_wpm {
            0.45
        } else {
            1.25
        };
        let alpha = 1.0 - (-(ctx.dt.max(0.001)) / tau).exp();
        self.smoothed_wpm += (raw_wpm - self.smoothed_wpm) * alpha;
        if self.smoothed_wpm < 0.4 && self.keystrokes.is_empty() {
            self.smoothed_wpm = 0.0;
        }
        let pulse = self.pulse_energy;
        self.pulse_energy = (self.pulse_energy - ctx.dt * 2.2).max(0.0);

        let heat = (self.smoothed_wpm / 95.0).min(1.0);
        let t = self.elapsed * (1.2 + heat * 3.2);
        let mut out = [(0, 0, 0); VIRTUAL_ZONE_COUNT];
        for (i, slot) in out.iter_mut().enumerate() {
            let u = i as f32 / (VIRTUAL_ZONE_COUNT - 1) as f32;
            let center_bias = (1.0 - (u - 0.48).abs() * 1.4) * 0.12 * heat;
            let shimmer = 0.045 * (u * 5.2 - t).sin() * (0.35 + heat);
            let rgb = sample_heatmap((heat + center_bias + shimmer).clamp(0.0, 1.0));
            let bright = 0.42 + 0.58 * (0.25 + 0.75 * heat) + pulse * 0.14;
            *slot = clamp_rgb(
                f32::from(rgb.0) * bright,
                f32::from(rgb.1) * bright,
                f32::from(rgb.2) * bright,
            );
        }
        ModeOutput::Zones24(out)
    }
}
