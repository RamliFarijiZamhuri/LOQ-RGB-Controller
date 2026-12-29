//! Two-way Python-compatible JSON config storage (`%APPDATA%\LOQ-RGB-Controller\config.json`).
//! Unknown fields are preserved via `#[serde(flatten)]` so rollback to Python v2.1.0 stays lossless.

use std::collections::BTreeMap;
use std::fs;
use std::path::{Path, PathBuf};

use serde::{Deserialize, Serialize};
use serde_json::Value;

pub const CURRENT_CONFIG_VERSION: i32 = 3;

const VALID_PALETTES: &[&str] = &["Rainbow", "Cyberpunk", "Vaporwave", "Pastel"];

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct AppConfig {
    #[serde(default = "default_version")]
    pub config_version: i32,
    #[serde(default = "default_profile_1")]
    pub active_profile: String,
    #[serde(default = "default_profile_1")]
    pub last_active_profile: String,
    #[serde(default = "default_active_mode")]
    pub active_mode: String,
    #[serde(default = "default_active_mode")]
    pub last_active_mode: String,
    #[serde(default = "default_favorites")]
    pub favorite_modes: Vec<String>,
    #[serde(default = "default_fps")]
    pub fps: i32,
    #[serde(default = "default_level")]
    pub brightness: i32,
    #[serde(default = "default_level")]
    pub speed: i32,
    #[serde(default = "default_smoothness")]
    pub smoothness: i32,
    #[serde(default = "default_palette")]
    pub palette: String,
    #[serde(default)]
    pub start_with_windows: bool,
    #[serde(default)]
    pub show_tray_icon: bool,
    #[serde(default)]
    pub turn_off_on_exit: bool,
    #[serde(default = "default_zone_colors")]
    pub static_colors: [[u8; 3]; 4],
    #[serde(default)]
    pub static_sync_all: bool,
    #[serde(default = "default_wave_direction")]
    pub wave_direction: String,
    #[serde(default)]
    pub reactive_base_glow: bool,
    #[serde(default = "default_reactive_color")]
    pub reactive_color: [u8; 3],
    #[serde(default = "default_true")]
    pub reactive_use_palette: bool,
    #[serde(default = "default_boost")]
    pub ambilight_boost: i32,
    /// Preserve every unknown or Python-specific field (profiles, accent maps, audio/step colors, etc.).
    #[serde(flatten)]
    pub extra: BTreeMap<String, Value>,
}

fn default_version() -> i32 {
    CURRENT_CONFIG_VERSION
}
fn default_profile_1() -> String {
    "profile_1".to_string()
}
fn default_active_mode() -> String {
    "ripple_type".to_string()
}
fn default_favorites() -> Vec<String> {
    vec!["smooth_wave".to_string(), "ripple_type".to_string()]
}
fn default_fps() -> i32 {
    60
}
fn default_level() -> i32 {
    4
}
fn default_smoothness() -> i32 {
    55
}
fn default_palette() -> String {
    "Cyberpunk".to_string()
}
fn default_wave_direction() -> String {
    "right".to_string()
}
fn default_reactive_color() -> [u8; 3] {
    [0, 230, 255]
}
fn default_true() -> bool {
    true
}
fn default_boost() -> i32 {
    135
}
fn default_zone_colors() -> [[u8; 3]; 4] {
    [[0, 212, 255], [0, 150, 255], [130, 80, 255], [255, 40, 180]]
}

impl Default for AppConfig {
    fn default() -> Self {
        Self {
            config_version: CURRENT_CONFIG_VERSION,
            active_profile: default_profile_1(),
            last_active_profile: default_profile_1(),
            active_mode: default_active_mode(),
            last_active_mode: default_active_mode(),
            favorite_modes: default_favorites(),
            fps: default_fps(),
            brightness: default_level(),
            speed: default_level(),
            smoothness: default_smoothness(),
            palette: default_palette(),
            start_with_windows: false,
            show_tray_icon: false,
            turn_off_on_exit: false,
            static_colors: default_zone_colors(),
            static_sync_all: false,
            wave_direction: default_wave_direction(),
            reactive_base_glow: false,
            reactive_color: default_reactive_color(),
            reactive_use_palette: true,
            ambilight_boost: default_boost(),
            extra: BTreeMap::new(),
        }
    }
}

pub fn app_data_dir() -> PathBuf {
    let base = std::env::var_os("APPDATA")
        .map(PathBuf::from)
        .unwrap_or_else(std::env::temp_dir);
    base.join("LOQ-RGB-Controller")
}

pub fn default_config_path() -> PathBuf {
    app_data_dir().join("config.json")
}

fn sanitize_mode_id(raw: &str, fallback: &str) -> String {
    let trimmed = raw.trim();
    match trimmed.to_ascii_lowercase().as_str() {
        "reactive_typing" => "ripple_type".to_string(),
        "audio visualizer" => "audio_visualizer".to_string(),
        "" => fallback.to_string(),
        _ => trimmed.to_string(),
    }
}

impl AppConfig {
    pub fn sanitize(&mut self) -> bool {
        let mut changed = false;

        let active = if self.active_mode.trim().eq_ignore_ascii_case("off") {
            "off".to_string()
        } else {
            sanitize_mode_id(&self.active_mode, "smooth_wave")
        };
        if active != self.active_mode {
            self.active_mode = active;
            changed = true;
        }

        let mut last = sanitize_mode_id(&self.last_active_mode, "smooth_wave");
        if last.eq_ignore_ascii_case("off") {
            last = "smooth_wave".to_string();
        }
        if last != self.last_active_mode {
            self.last_active_mode = last;
            changed = true;
        }

        if !VALID_PALETTES.contains(&self.palette.as_str()) {
            self.palette = default_palette();
            changed = true;
        }

        for (val, low, high) in [
            (&mut self.brightness, 1, 4),
            (&mut self.speed, 1, 4),
            (&mut self.smoothness, 0, 100),
            (&mut self.fps, 10, 60),
            (&mut self.ambilight_boost, 100, 180),
        ] {
            let clamped = (*val).clamp(low, high);
            if clamped != *val {
                *val = clamped;
                changed = true;
            }
        }

        if self.config_version < 2 {
            self.brightness = 4;
            self.speed = 4;
            self.reactive_base_glow = false;
            changed = true;
        }
        if self.config_version < CURRENT_CONFIG_VERSION {
            self.config_version = CURRENT_CONFIG_VERSION;
            changed = true;
        }
        changed
    }

    /// Load config from disk; creates a `.corrupt.bak` if invalid JSON and `.bak` before migrating.
    pub fn load_from(path: &Path) -> Self {
        if !path.exists() {
            return Self::default();
        }
        let Ok(raw) = fs::read_to_string(path) else {
            return Self::default();
        };
        let Ok(mut cfg) = serde_json::from_str::<AppConfig>(&raw) else {
            let bak = path.with_file_name("config.json.corrupt.bak");
            let _ = fs::copy(path, bak);
            return Self::default();
        };
        let orig_ver = cfg.config_version;
        if cfg.sanitize() {
            if orig_ver < CURRENT_CONFIG_VERSION {
                let bak = path.with_file_name("config.json.bak");
                if !bak.exists() {
                    let _ = fs::copy(path, bak);
                }
            }
            let _ = cfg.save_to(path);
        }
        cfg
    }

    /// Atomic save: write temp file in the same directory, then rename over target.
    pub fn save_to(&self, path: &Path) -> anyhow::Result<()> {
        if let Some(parent) = path.parent() {
            fs::create_dir_all(parent)?;
        }
        let tmp = path.with_file_name(format!(".config.{}.tmp", std::process::id()));
        let json = serde_json::to_string_pretty(self)?;
        if let Err(err) = fs::write(&tmp, json) {
            let _ = fs::remove_file(&tmp);
            return Err(err.into());
        }
        if let Err(err) = fs::rename(&tmp, path) {
            // Windows rename may need target removed only if FS rejects overwrite; std::fs::rename handles replace on NTFS.
            let _ = fs::remove_file(&tmp);
            return Err(err.into());
        }
        Ok(())
    }
}
