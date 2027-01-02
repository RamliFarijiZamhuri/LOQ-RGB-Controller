//! Shared app state, mode metadata, presets, and Python-compatible `config.json` helpers.

use std::collections::BTreeMap;

use serde_json::{json, Value};

use crate::config::AppConfig;
use crate::drivers::base::Rgb;
use crate::modes::ModeSettings;

pub const APP_VERSION: &str = match option_env!("LOQ_APP_VERSION") {
    Some(v) if !v.is_empty() => v,
    _ => concat!("v", env!("CARGO_PKG_VERSION")),
};
pub const APP_CHANGELOG: &str = "\
• Music Visualizer: Smoothness slider now works, with smoother beat response and softer brightness fade.\n\
• What's New notice: Click the ! button next to the version to view changes in this release.\n\
• CLI diagnostics: --diagnose now prints directly in CMD and PowerShell.\n\
• Windows polish: Embedded app icon for shortcuts/Explorer and automatic v2.0.0 shortcut cleanup.";
pub const PROFILE_IDS: &[&str] = &["profile_1", "profile_2", "profile_3", "profile_4"];

pub const STATIC_PRESETS: &[(&str, [Rgb; 4])] = &[
    (
        "LOQ Cyan",
        [(0, 220, 255), (0, 180, 255), (0, 140, 255), (0, 220, 255)],
    ),
    (
        "Cyberpunk",
        [(0, 240, 255), (110, 40, 255), (255, 0, 180), (255, 20, 120)],
    ),
    (
        "Warm White",
        [
            (255, 220, 170),
            (255, 220, 170),
            (255, 220, 170),
            (255, 220, 170),
        ],
    ),
    (
        "Inferno",
        [(255, 20, 0), (255, 90, 0), (255, 160, 0), (255, 220, 40)],
    ),
    (
        "Emerald",
        [(0, 255, 120), (0, 230, 160), (0, 200, 140), (0, 255, 100)],
    ),
    (
        "Sunset",
        [(255, 60, 90), (255, 110, 50), (210, 50, 180), (90, 40, 255)],
    ),
];

pub fn find_preset(name: &str) -> Option<[Rgb; 4]> {
    STATIC_PRESETS
        .iter()
        .find(|(n, _)| *n == name)
        .map(|(_, c)| *c)
}

pub fn mode_sort_order(id: &str) -> u32 {
    match id {
        "static" => 10,
        "smooth_wave" => 15,
        "cyberpunk_wave" => 20,
        "ripple_type" => 30,
        "pulse_scanner" => 35,
        "aurora_rain" => 40,
        "screen_ambilight" => 45,
        "system_monitor" => 50,
        "audio_visualizer" => 52,
        "color_cycle" => 60,
        "breathing_glow" => 65,
        "wpm_heatmap" => 70,
        "campfire" => 75,
        "lightning_storm" => 80,
        "heartbeat" => 85,
        "matrix_pulse" => 90,
        "starlight" => 95,
        "police_strobe" => 100,
        "glitch_cyber" => 105,
        "party_burst" => 110,
        "meteor_shower" => 115,
        "dual_clash" => 120,
        "quantum_ripple" => 125,
        "step_ladder" => 130,
        _ => 999,
    }
}

pub fn mode_short_desc(id: &str) -> &'static str {
    match id {
        "static" => "Custom color per zone",
        "smooth_wave" => "Continuous 24-zone color wave",
        "cyberpunk_wave" => "Cyan to magenta neon wave",
        "color_cycle" => "Smooth full-keyboard hue cycle",
        "breathing_glow" => "Gamma-curved palette fade",
        "heartbeat" => "Double-pulse palette rhythm",
        "dual_clash" => "Opposing orbs collide and rebound",
        "step_ladder" => "Rung-by-rung climbing wave",
        "aurora_rain" => "Polar drift or soft raindrops",
        "campfire" => "Flickering embers and sparks",
        "glitch_cyber" => "Calm base with neon glitch bursts",
        "lightning_storm" => "Dark clouds and sharp strikes",
        "matrix_pulse" => "Green digital pulse streams",
        "meteor_shower" => "Streaking meteors with fading trails",
        "party_burst" => "Energetic random zone color bursts",
        "police_strobe" => "Alternating red and blue flash",
        "pulse_scanner" => "Center pulse or Cylon scan",
        "quantum_ripple" => "Interfering sinusoidal wave field",
        "starlight" => "Soft random star twinkles",
        "audio_visualizer" => "Live audio volume peak meter",
        "system_monitor" => "CPU and RAM usage gauge",
        "screen_ambilight" => "Live match to display edge",
        "ripple_type" => "Ripples on internal keypresses",
        "wpm_heatmap" => "Color shifts with typing speed",
        _ => "Built-in RGB lighting mode",
    }
}

#[derive(Debug, Clone)]
pub enum AppCommand {
    ApplyConfig(Box<AppConfig>),
    SetGuiVisible(bool),
    Reconnect,
    TurnOn,
    ToggleOff,
    CycleMode,
    SelectMode(String),
    SelectProfile(String),
    StepBrightness(i32),
    ShowWindow,
    ToggleWindow,
    Quit,
}

#[derive(Debug, Clone)]
pub struct SharedStatus {
    pub device_label: String,
    pub device_error: String,
    pub status_text: String,
    pub connected: bool,
    pub active_mode: String,
    pub active_profile: String,
    pub brightness: i32,
    pub is_off: bool,
    pub preview_24: [Rgb; 24],
}

impl Default for SharedStatus {
    fn default() -> Self {
        Self {
            device_label: "Connecting...".to_string(),
            device_error: String::new(),
            status_text: String::new(),
            connected: false,
            active_mode: "smooth_wave".to_string(),
            active_profile: "profile_1".to_string(),
            brightness: 4,
            is_off: false,
            preview_24: [(0, 0, 0); 24],
        }
    }
}

fn parse_rgb_value(v: &Value, default: Rgb) -> Rgb {
    let Some(arr) = v.as_array() else {
        return default;
    };
    if arr.len() != 3 {
        return default;
    }
    let ch = |idx: usize, d: u8| -> u8 {
        arr[idx]
            .as_i64()
            .map(|n| n.clamp(0, 255) as u8)
            .unwrap_or(d)
    };
    (ch(0, default.0), ch(1, default.1), ch(2, default.2))
}

fn parse_zone_colors(v: Option<&Value>, default: [Rgb; 4]) -> [Rgb; 4] {
    let Some(arr) = v.and_then(Value::as_array) else {
        return default;
    };
    if arr.len() != 4 {
        return default;
    }
    [
        parse_rgb_value(&arr[0], default[0]),
        parse_rgb_value(&arr[1], default[1]),
        parse_rgb_value(&arr[2], default[2]),
        parse_rgb_value(&arr[3], default[3]),
    ]
}

fn rgb_to_json(c: Rgb) -> Value {
    json!([c.0, c.1, c.2])
}

fn zones_to_json(z: [Rgb; 4]) -> Value {
    json!([
        [z[0].0, z[0].1, z[0].2],
        [z[1].0, z[1].1, z[1].2],
        [z[2].0, z[2].1, z[2].2],
        [z[3].0, z[3].1, z[3].2],
    ])
}

pub fn extra_bool(cfg: &AppConfig, key: &str, default: bool) -> bool {
    cfg.extra
        .get(key)
        .and_then(Value::as_bool)
        .unwrap_or(default)
}

pub fn set_extra_bool(cfg: &mut AppConfig, key: &str, val: bool) {
    cfg.extra.insert(key.to_string(), Value::Bool(val));
}

pub fn extra_str<'a>(cfg: &'a AppConfig, key: &str, default: &'a str) -> &'a str {
    cfg.extra
        .get(key)
        .and_then(Value::as_str)
        .unwrap_or(default)
}

pub fn set_extra_str(cfg: &mut AppConfig, key: &str, val: &str) {
    cfg.extra
        .insert(key.to_string(), Value::String(val.to_string()));
}

pub fn default_accent_color(mode_id: &str) -> Rgb {
    match mode_id {
        "breathing_glow" => (37, 99, 235),
        "heartbeat" => (255, 35, 95),
        "matrix_pulse" => (0, 255, 85),
        "dual_clash" => (0, 210, 255),
        "step_ladder" => (0, 212, 255),
        _ => (0, 230, 255),
    }
}

pub fn default_accent_use_palette(mode_id: &str) -> bool {
    mode_id != "matrix_pulse"
}

pub fn get_accent_use_palette(cfg: &AppConfig, mode_id: &str) -> bool {
    cfg.extra
        .get("accent_use_palette")
        .and_then(Value::as_object)
        .and_then(|m| m.get(mode_id))
        .and_then(Value::as_bool)
        .unwrap_or_else(|| default_accent_use_palette(mode_id))
}

pub fn set_accent_use_palette(cfg: &mut AppConfig, mode_id: &str, val: bool) {
    let entry = cfg
        .extra
        .entry("accent_use_palette".to_string())
        .or_insert_with(|| json!({}));
    if !entry.is_object() {
        *entry = json!({});
    }
    if let Some(map) = entry.as_object_mut() {
        map.insert(mode_id.to_string(), Value::Bool(val));
    }
}

pub fn get_accent_color(cfg: &AppConfig, mode_id: &str) -> Rgb {
    let def = default_accent_color(mode_id);
    cfg.extra
        .get("accent_colors")
        .and_then(Value::as_object)
        .and_then(|m| m.get(mode_id))
        .map(|v| parse_rgb_value(v, def))
        .unwrap_or(def)
}

pub fn set_accent_color(cfg: &mut AppConfig, mode_id: &str, color: Rgb) {
    let entry = cfg
        .extra
        .entry("accent_colors".to_string())
        .or_insert_with(|| json!({}));
    if !entry.is_object() {
        *entry = json!({});
    }
    if let Some(map) = entry.as_object_mut() {
        map.insert(mode_id.to_string(), rgb_to_json(color));
    }
}

pub fn get_dual_right_color(cfg: &AppConfig) -> Rgb {
    cfg.extra
        .get("dual_clash_right_color")
        .map(|v| parse_rgb_value(v, (255, 40, 180)))
        .unwrap_or((255, 40, 180))
}

pub fn set_dual_right_color(cfg: &mut AppConfig, color: Rgb) {
    cfg.extra
        .insert("dual_clash_right_color".to_string(), rgb_to_json(color));
}

pub fn get_zone_colors(cfg: &AppConfig, key: &str) -> [Rgb; 4] {
    let def = [(0, 212, 255), (0, 150, 255), (130, 80, 255), (255, 40, 180)];
    parse_zone_colors(cfg.extra.get(key), def)
}

pub fn set_zone_colors(cfg: &mut AppConfig, key: &str, colors: [Rgb; 4]) {
    cfg.extra.insert(key.to_string(), zones_to_json(colors));
}

pub fn static_colors_rgb(cfg: &AppConfig) -> [Rgb; 4] {
    let s = cfg.static_colors;
    [
        (s[0][0], s[0][1], s[0][2]),
        (s[1][0], s[1][1], s[1][2]),
        (s[2][0], s[2][1], s[2][2]),
        (s[3][0], s[3][1], s[3][2]),
    ]
}

pub fn set_static_colors_rgb(cfg: &mut AppConfig, colors: [Rgb; 4]) {
    cfg.static_colors = [
        [colors[0].0, colors[0].1, colors[0].2],
        [colors[1].0, colors[1].1, colors[1].2],
        [colors[2].0, colors[2].1, colors[2].2],
        [colors[3].0, colors[3].1, colors[3].2],
    ];
}

/// Extract runtime `ModeSettings` from `AppConfig` (1:1 with Python `config.json`).
pub fn extract_mode_settings(cfg: &AppConfig) -> ModeSettings {
    let mut accent_use_palette = BTreeMap::new();
    let mut accent_colors = BTreeMap::new();
    for id in [
        "pulse_scanner",
        "breathing_glow",
        "heartbeat",
        "matrix_pulse",
        "dual_clash",
        "step_ladder",
        "audio_visualizer",
    ] {
        accent_use_palette.insert(id.to_string(), get_accent_use_palette(cfg, id));
        accent_colors.insert(id.to_string(), get_accent_color(cfg, id));
    }
    ModeSettings {
        static_colors: static_colors_rgb(cfg),
        wave_flow_right: cfg.wave_direction != "left",
        reactive_base_glow: cfg.reactive_base_glow,
        reactive_use_palette: cfg.reactive_use_palette,
        reactive_color: (
            cfg.reactive_color[0],
            cfg.reactive_color[1],
            cfg.reactive_color[2],
        ),
        pulse_cylon: extra_str(cfg, "pulse_submode", "pulse_center") == "cylon_scanner",
        aurora_raindrop: extra_str(cfg, "aurora_submode", "aurora") == "raindrop",
        ambilight_boost: cfg.ambilight_boost,
        dual_clash_right_color: get_dual_right_color(cfg),
        audio_left_right: extra_str(cfg, "audio_style", "center_out") == "left_right",
        audio_zone_colors: get_zone_colors(cfg, "audio_zone_colors"),
        step_ladder_zone_colors: get_zone_colors(cfg, "step_ladder_zone_colors"),
        accent_use_palette,
        accent_colors,
    }
}

/// Persist the 5 right-panel settings (`brightness`, `speed`, `smoothness`, `fps`, `palette`)
/// under `config.json["mode_settings"][mode_id]` (harmlessly ignored by Python v2.1.0).
pub fn save_mode_settings(cfg: &mut AppConfig, mode_id: &str) {
    if mode_id.is_empty() || mode_id == "off" {
        return;
    }
    let entry = cfg
        .extra
        .entry("mode_settings".to_string())
        .or_insert_with(|| json!({}));
    if !entry.is_object() {
        *entry = json!({});
    }
    if let Some(map) = entry.as_object_mut() {
        map.insert(
            mode_id.to_string(),
            json!({
                "brightness": cfg.brightness,
                "speed": cfg.speed,
                "smoothness": cfg.smoothness,
                "fps": cfg.fps,
                "palette": cfg.palette,
            }),
        );
    }
}

/// Switch `cfg.active_mode` and restore that mode's saved right-panel settings
/// (defaulting bars to full: brightness=4, speed=4, smoothness=100, fps=60 on first open).
pub fn switch_mode_with_settings(cfg: &mut AppConfig, mode_id: &str) {
    let prev = cfg.active_mode.clone();
    if !prev.is_empty() && prev != "off" {
        save_mode_settings(cfg, &prev);
    }
    if let Some(m) = cfg
        .extra
        .get("mode_settings")
        .and_then(Value::as_object)
        .and_then(|map| map.get(mode_id))
        .and_then(Value::as_object)
    {
        if let Some(v) = m.get("brightness").and_then(Value::as_i64) {
            cfg.brightness = v as i32;
        }
        if let Some(v) = m.get("speed").and_then(Value::as_i64) {
            cfg.speed = v as i32;
        }
        if let Some(v) = m.get("smoothness").and_then(Value::as_i64) {
            cfg.smoothness = v as i32;
        }
        if let Some(v) = m.get("fps").and_then(Value::as_i64) {
            cfg.fps = v as i32;
        }
        if let Some(v) = m.get("palette").and_then(Value::as_str) {
            cfg.palette = v.to_string();
        }
    } else {
        cfg.brightness = 4;
        cfg.speed = 4;
        cfg.smoothness = 100;
        cfg.fps = 60;
    }
    cfg.active_mode = mode_id.to_string();
    cfg.last_active_mode = mode_id.to_string();
    if cfg.active_profile == "off" {
        cfg.active_profile = cfg.last_active_profile.clone();
    }
    save_mode_settings(cfg, mode_id);
}

pub fn save_current_into_profile(cfg: &mut AppConfig, profile_id: &str) {
    if !PROFILE_IDS.contains(&profile_id) || cfg.active_mode == "off" {
        return;
    }
    let entry = cfg
        .extra
        .entry("profiles".to_string())
        .or_insert_with(|| json!({}));
    if !entry.is_object() {
        *entry = json!({});
    }
    if let Some(map) = entry.as_object_mut() {
        map.insert(
            profile_id.to_string(),
            json!({
                "mode": cfg.active_mode,
                "palette": cfg.palette,
                "speed": cfg.speed,
                "brightness": cfg.brightness,
                "smoothness": cfg.smoothness,
            }),
        );
    }
}

pub fn apply_profile(cfg: &mut AppConfig, profile_id: &str) {
    if !PROFILE_IDS.contains(&profile_id) {
        return;
    }
    let (def_mode, def_pal, def_spd, def_bri, def_sm) = match profile_id {
        "profile_2" => ("ripple_type", "Rainbow", 4, 4, 0),
        "profile_3" => ("aurora_rain", "Vaporwave", 2, 4, 75),
        "profile_4" => ("screen_ambilight", "Cyberpunk", 3, 4, 60),
        _ => ("smooth_wave", "Cyberpunk", 4, 4, 55),
    };
    let prof = cfg
        .extra
        .get("profiles")
        .and_then(Value::as_object)
        .and_then(|m| m.get(profile_id))
        .and_then(Value::as_object);

    if let Some(p) = prof {
        cfg.active_mode = p
            .get("mode")
            .and_then(Value::as_str)
            .unwrap_or(def_mode)
            .to_string();
        cfg.palette = p
            .get("palette")
            .and_then(Value::as_str)
            .unwrap_or(def_pal)
            .to_string();
        cfg.speed = p
            .get("speed")
            .and_then(Value::as_i64)
            .map(|n| n as i32)
            .unwrap_or(def_spd);
        cfg.brightness = p
            .get("brightness")
            .and_then(Value::as_i64)
            .map(|n| n as i32)
            .unwrap_or(def_bri);
        cfg.smoothness = p
            .get("smoothness")
            .and_then(Value::as_i64)
            .map(|n| n as i32)
            .unwrap_or(def_sm);
    } else {
        cfg.active_mode = def_mode.to_string();
        cfg.palette = def_pal.to_string();
        cfg.speed = def_spd;
        cfg.brightness = def_bri;
        cfg.smoothness = def_sm;
    }
    cfg.active_profile = profile_id.to_string();
    cfg.last_active_profile = profile_id.to_string();
    cfg.last_active_mode = cfg.active_mode.clone();
    cfg.sanitize();
    let active = cfg.active_mode.clone();
    save_mode_settings(cfg, &active);
}
