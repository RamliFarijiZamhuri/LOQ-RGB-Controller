#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

slint::include_modules!();

mod ambilight;
mod app_state;
mod audio;
mod autostart;
mod config;
mod diagnose;
mod drivers;
mod engine;
mod engine_loop;
mod hotkeys;
mod ipc;
mod log;
mod modes;
mod palettes;
mod power;
mod raw_input;
mod sysmon;
mod updater;
mod win_shell;

use std::cell::RefCell;
use std::rc::Rc;
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::mpsc::{self};
use std::sync::{Arc, Mutex};
use std::time::Duration;

use app_state::{
    apply_profile, extra_bool, extra_str, find_preset, get_accent_color, get_accent_use_palette,
    get_dual_right_color, get_zone_colors, mode_short_desc, mode_sort_order,
    save_current_into_profile, set_accent_color, set_accent_use_palette, set_dual_right_color,
    set_extra_bool, set_extra_str, set_static_colors_rgb, set_zone_colors, static_colors_rgb,
    AppCommand, SharedStatus, APP_VERSION,
};
use autostart::{apply_autostart, AutostartOps, WindowsAutostartOps};
use config::{default_config_path, AppConfig};
use drivers::base::Rgb;
use drivers::transport::HidApiTransport;
use drivers::DriverManager;
use hotkeys::HotkeyEvent;
use ipc::{send_pipe_command, InstanceMutex, MUTEX_NAME, PIPE_NAME};
use slint::{Color, ComponentHandle, Model, ModelRc, Timer, TimerMode, VecModel};
use win_shell::{
    pick_color_dialog_async, reregister_raw_input_keyboard, spawn_ipc_pipe_server,
    spawn_raw_input_power_thread, TrayController,
};

fn to_color(c: Rgb) -> Color {
    Color::from_rgb_u8(c.0, c.1, c.2)
}

fn zones_model(zones: [Rgb; 4]) -> ModelRc<Color> {
    let vec: Vec<Color> = zones.iter().copied().map(to_color).collect();
    ModelRc::from(Rc::new(VecModel::from(vec)))
}

fn parse_cli_ipc_command(args: &[String]) -> Option<String> {
    let mut i = 1;
    while i < args.len() {
        match args[i].as_str() {
            "--off" => return Some("OFF".to_string()),
            "--on" => return Some("ON".to_string()),
            "--toggle" => return Some("TOGGLE".to_string()),
            "--mode" => {
                if let Some(val) = args.get(i + 1) {
                    return Some(format!("MODE:{val}"));
                }
            }
            "--profile" => {
                if let Some(val) = args.get(i + 1) {
                    return Some(format!("PROFILE:{val}"));
                }
            }
            _ => {}
        }
        i += 1;
    }
    None
}

fn build_mode_items(
    modes_meta: &[(&'static str, &'static str)],
    cfg: &AppConfig,
    fav_only: bool,
) -> Vec<ModeItem> {
    modes_meta
        .iter()
        .filter(|(id, _)| !fav_only || cfg.favorite_modes.iter().any(|f| f == id))
        .map(|(id, name)| ModeItem {
            id: (*id).into(),
            name: (*name).into(),
            desc: mode_short_desc(id).into(),
            fav: cfg.favorite_modes.iter().any(|f| f == id),
            active: cfg.active_mode == *id && cfg.active_profile != "off",
        })
        .collect()
}

fn empty_mode_item() -> ModeItem {
    ModeItem {
        id: "".into(),
        name: "".into(),
        desc: "".into(),
        fav: false,
        active: false,
    }
}

fn build_mode_rows_2(items: &[ModeItem]) -> ModelRc<ModePair> {
    let empty = empty_mode_item();
    let mut pairs = Vec::with_capacity(items.len().div_ceil(2));
    for chunk in items.chunks(2) {
        pairs.push(ModePair {
            left: chunk[0].clone(),
            right: chunk.get(1).cloned().unwrap_or_else(|| empty.clone()),
            has_right: chunk.len() > 1,
        });
    }
    ModelRc::from(Rc::new(VecModel::from(pairs)))
}

fn build_mode_rows_3(items: &[ModeItem]) -> ModelRc<ModeTriple> {
    let empty = empty_mode_item();
    let mut triples = Vec::with_capacity(items.len().div_ceil(3));
    for chunk in items.chunks(3) {
        triples.push(ModeTriple {
            a: chunk[0].clone(),
            b: chunk.get(1).cloned().unwrap_or_else(|| empty.clone()),
            c: chunk.get(2).cloned().unwrap_or_else(|| empty.clone()),
            has_b: chunk.len() > 1,
            has_c: chunk.len() > 2,
        });
    }
    ModelRc::from(Rc::new(VecModel::from(triples)))
}

fn palette_lock_state(cfg: &AppConfig) -> (bool, &'static str) {
    let mid = cfg.active_mode.as_str();
    match mid {
        "ripple_type" => {
            if cfg.reactive_use_palette {
                (true, "")
            } else {
                (false, "(Custom)")
            }
        }
        "pulse_scanner" | "breathing_glow" | "heartbeat" | "matrix_pulse" | "dual_clash"
        | "step_ladder" | "audio_visualizer" => {
            if get_accent_use_palette(cfg, mid) {
                (true, "")
            } else {
                (false, "(Custom)")
            }
        }
        _ if is_fixed_palette_mode(mid) => (false, "(Auto)"),
        _ => (true, ""),
    }
}

fn is_fixed_palette_mode(mode_id: &str) -> bool {
    matches!(
        mode_id,
        "cyberpunk_wave"
            | "campfire"
            | "police_strobe"
            | "system_monitor"
            | "screen_ambilight"
            | "wpm_heatmap"
            | "static"
    )
}

/// Build exact logical-pixel SVG path for `AnimatedHaloSlider` (`fit: preserve`, 0..knob center).
fn build_wave_commands(smoothness: i32, phase: f32, full_w: f32) -> String {
    use std::fmt::Write;
    let ratio = (smoothness.clamp(0, 100) as f32) / 100.0;
    if ratio <= 0.0 {
        return String::new();
    }
    let cy = 11.0_f32;
    let roughness = 1.0 - ratio;
    let tx = (ratio * (full_w - 14.0) + 7.0).clamp(0.0, full_w);
    let fill_w = tx.max(4.0);
    let amp = 5.4 * roughness.powf(1.15);

    let mut out = String::with_capacity(512);
    let _ = write!(out, "M 0.0 {cy:.1}");
    if amp > 0.15 && fill_w > 6.0 {
        let freq = 0.16 + 0.24 * roughness;
        let step = 4.0_f32;
        let mut x = step;
        while x < tx {
            let t_norm = (x / fill_w).clamp(0.0, 1.0);
            let edge_fade = (t_norm * std::f32::consts::PI).sin();
            let y = cy + (x * freq - phase).sin() * amp * (0.2 + 0.8 * edge_fade);
            let _ = write!(out, " L {x:.1} {y:.1}");
            x += step;
        }
    }
    let _ = write!(out, " L {tx:.1} {cy:.1}");
    out
}

fn sync_ui_from_config(
    ui: &MainWindow,
    cfg: &AppConfig,
    modes_meta: &[(&'static str, &'static str)],
    fav_only: bool,
) {
    let is_off = cfg.active_mode == "off" || cfg.active_profile == "off";
    ui.set_active_profile(cfg.active_profile.clone().into());
    ui.set_active_mode(cfg.active_mode.clone().into());
    ui.set_is_off(is_off);
    ui.set_fav_filter(fav_only);
    ui.set_brightness(cfg.brightness);
    ui.set_speed(cfg.speed);
    ui.set_smoothness(cfg.smoothness);
    let span_w = if ui.get_is_wide() { 348.0 } else { 312.0 };
    ui.set_smoothness_wave_cmds(build_wave_commands(cfg.smoothness, 0.0, span_w).into());
    let (pal_enabled, pal_hint) = palette_lock_state(cfg);
    ui.set_palette_enabled(pal_enabled);
    ui.set_palette_hint(pal_hint.into());
    ui.set_fps(cfg.fps);
    ui.set_palette(cfg.palette.clone().into());
    ui.set_autostart_enabled(cfg.start_with_windows);
    ui.set_tray_enabled(cfg.show_tray_icon);
    let items = build_mode_items(modes_meta, cfg, fav_only);
    ui.set_mode_rows(build_mode_rows_2(&items));
    ui.set_mode_rows_3(build_mode_rows_3(&items));

    ui.set_static_sync_all(cfg.static_sync_all);
    ui.set_static_colors(zones_model(static_colors_rgb(cfg)));
    ui.set_wave_flow_right(cfg.wave_direction != "left");
    ui.set_reactive_use_palette(cfg.reactive_use_palette);
    ui.set_reactive_base_glow(cfg.reactive_base_glow);
    ui.set_reactive_color(to_color((
        cfg.reactive_color[0],
        cfg.reactive_color[1],
        cfg.reactive_color[2],
    )));
    ui.set_pulse_cylon(extra_str(cfg, "pulse_submode", "pulse_center") == "cylon_scanner");
    ui.set_pulse_use_palette(get_accent_use_palette(cfg, "pulse_scanner"));
    ui.set_pulse_accent(to_color(get_accent_color(cfg, "pulse_scanner")));
    ui.set_aurora_raindrop(extra_str(cfg, "aurora_submode", "aurora") == "raindrop");
    ui.set_ambilight_boost(cfg.ambilight_boost);

    let mode_id = cfg.active_mode.as_str();
    ui.set_mode_use_palette(get_accent_use_palette(cfg, mode_id));
    ui.set_mode_accent(to_color(get_accent_color(cfg, mode_id)));
    ui.set_dual_right_color(to_color(get_dual_right_color(cfg)));
    ui.set_dual_sync_both(extra_bool(cfg, "dual_clash_sync_both", false));
    ui.set_audio_left_right(extra_str(cfg, "audio_style", "center_out") == "left_right");
    ui.set_audio_sync_all(extra_bool(cfg, "audio_sync_all", false));
    ui.set_audio_zone_colors(zones_model(get_zone_colors(cfg, "audio_zone_colors")));
    ui.set_step_sync_all(extra_bool(cfg, "step_ladder_sync_all", false));
    ui.set_step_zone_colors(zones_model(get_zone_colors(cfg, "step_ladder_zone_colors")));
}

fn check_latest_github_release() -> Result<(String, bool), String> {
    let api_url = format!(
        "https://api.github.com/repos/{}/releases/latest",
        updater::DEFAULT_REPO
    );
    let agent: ureq::Agent = ureq::Agent::config_builder()
        .timeout_global(Some(Duration::from_secs(6)))
        .build()
        .into();
    let resp = agent
        .get(&api_url)
        .header(
            "User-Agent",
            concat!("LOQ-RGB-Controller/", env!("CARGO_PKG_VERSION")),
        )
        .header("Accept", "application/vnd.github+json")
        .call()
        .map_err(|e| format!("Offline: {e}"))?;
    let json: serde_json::Value = resp
        .into_body()
        .read_json()
        .map_err(|e| format!("Bad response: {e}"))?;
    let tag = json
        .get("tag_name")
        .and_then(serde_json::Value::as_str)
        .ok_or_else(|| "Missing tag_name".to_string())?;
    let newer = updater::is_newer_version(APP_VERSION, tag);
    Ok((tag.to_string(), newer))
}

fn main() -> anyhow::Result<()> {
    let _log_guard = log::init_logging();
    let args: Vec<String> = std::env::args().collect();

    if args.iter().any(|a| a == "--diagnose") {
        let mut transport = HidApiTransport::new();
        diagnose::run_diagnose(&mut transport)?;
        return Ok(());
    }

    if args.iter().any(|a| a == "--smoke-test") {
        let mut manager = DriverManager::new(HidApiTransport::new());
        if !manager.connect() {
            anyhow::bail!(
                "Smoke test failed: {}",
                manager.last_error().unwrap_or("unknown error")
            );
        }
        if let Some(info) = manager.device_info() {
            println!(
                "Smoke test on {} (PID=0x{:04X}, {} zones, connected={})",
                manager.kind().label(),
                info.product_id,
                manager.kind().zone_count(),
                manager.is_connected()
            );
        }
        for level in 1..=4 {
            let ok = manager.send_frame_4zone([(0, 200, 255); 4], level, 4);
            println!(
                "  Brightness {level}/4 -> {}",
                if ok { "OK" } else { "FAIL" }
            );
            std::thread::sleep(Duration::from_millis(600));
        }
        let off_ok = manager.turn_off();
        println!("  Hardware Off   -> {}", if off_ok { "OK" } else { "FAIL" });
        return Ok(());
    }

    if args.iter().any(|a| a == "--demo") {
        let mut manager = DriverManager::new(HidApiTransport::new());
        if !manager.connect() {
            anyhow::bail!(
                "Demo failed: {}",
                manager.last_error().unwrap_or("unknown error")
            );
        }
        let mut engine = engine::RgbEngine::default();
        let mut mode_list = modes::all_modes();
        let total = mode_list.len();
        let wave = mode_list
            .iter_mut()
            .find(|m| m.id() == "smooth_wave")
            .expect("smooth_wave mode exists");
        wave.on_activate();
        println!(
            "Running '{}' on {} for 3s ({total} modes loaded)...",
            wave.name(),
            manager.kind().label(),
        );
        let start = std::time::Instant::now();
        while start.elapsed() < Duration::from_secs(3) {
            let (frame_24, should_send) = engine.step(wave.as_mut(), 0.016);
            if should_send {
                let _ = manager.send_frame_24(&frame_24, engine.brightness_level, false);
            }
            std::thread::sleep(Duration::from_millis(16));
        }
        wave.on_deactivate();
        engine.reset_cache();
        return Ok(());
    }

    if args.iter().any(|a| a == "--probe-sensors") {
        let mut meter = audio::AudioPeakMeter::new();
        let peak = meter.read();
        meter.close();
        let mut sys = sysmon::SysMonitor::default();
        let _ = sys.sample();
        std::thread::sleep(Duration::from_millis(180));
        let m = sys.sample();
        let amb = ambilight::capture_4_slices(1.35);
        println!(
            "Audio    : avail={} master={:.2} L={:.2} R={:.2}",
            peak.available, peak.master, peak.left, peak.right
        );
        println!(
            "SysMon   : CPU={:.1}% RAM={:.1}%",
            m.cpu_percent, m.ram_percent
        );
        println!("Ambilight: {amb:?}");
        return Ok(());
    }

    // Single-instance guard: forward command over Named Pipe when primary already runs.
    let _instance_guard = match InstanceMutex::try_acquire(MUTEX_NAME)? {
        Some(g) => g,
        None => {
            let cmd = parse_cli_ipc_command(&args).unwrap_or_else(|| "SHOW".to_string());
            let _ = send_pipe_command(PIPE_NAME, &cmd);
            return Ok(());
        }
    };

    let start_minimized = args.iter().any(|a| a == "--minimized");
    let cfg_path = default_config_path();
    let mut cfg = AppConfig::load_from(&cfg_path);

    // Sync auto-start config state with real Windows Task Scheduler / Run key state.
    let auto_ops = WindowsAutostartOps;
    let real_autostart = auto_ops.is_task_enabled() || auto_ops.is_registry_enabled();
    if cfg.start_with_windows != real_autostart {
        cfg.start_with_windows = real_autostart;
        let _ = cfg.save_to(&cfg_path);
    }

    // Apply optional one-shot CLI overrides on cold start.
    if let Some(cmd) = parse_cli_ipc_command(&args) {
        if let Some((verb, arg)) = ipc::parse_ipc_command(&cmd) {
            match verb.as_str() {
                "OFF" => {
                    cfg.active_profile = "off".into();
                    cfg.active_mode = "off".into();
                }
                "ON" => {
                    let last = cfg.last_active_profile.clone();
                    apply_profile(&mut cfg, &last);
                }
                "MODE" => {
                    cfg.active_mode = arg.clone();
                    cfg.last_active_mode = arg;
                }
                "PROFILE" => apply_profile(&mut cfg, &arg),
                _ => {}
            }
            cfg.sanitize();
            let _ = cfg.save_to(&cfg_path);
        }
    }

    let mut modes_meta: Vec<(&'static str, &'static str)> = modes::all_modes()
        .into_iter()
        .map(|m| (m.id(), m.name()))
        .collect();
    modes_meta.sort_by_key(|(id, _)| mode_sort_order(id));

    let (cmd_tx, cmd_rx) = mpsc::channel::<AppCommand>();
    let (key_tx, key_rx) = mpsc::channel();
    let (resume_tx, resume_rx) = mpsc::channel();
    let (hotkey_tx, hotkey_rx) = mpsc::channel();
    let (wake_tx, wake_rx) = mpsc::channel::<bool>(); // true = show GUI, false = quit

    let shared = Arc::new(Mutex::new(SharedStatus::default()));
    let cfg_mirror = Arc::new(Mutex::new(cfg.clone()));
    let gui_created = Arc::new(AtomicBool::new(false));
    let ui_weak_slot: Arc<Mutex<Option<slint::Weak<MainWindow>>>> = Arc::new(Mutex::new(None));
    let timer_active_slot: Arc<Mutex<bool>> = Arc::new(Mutex::new(false));

    // Forward global hotkeys into engine command channel + flash physical keycaps.
    let hk_cmd = cmd_tx.clone();
    let hk_weak = Arc::clone(&ui_weak_slot);
    std::thread::spawn(move || {
        while let Ok(ev) = hotkey_rx.recv() {
            let cmd = match ev {
                HotkeyEvent::CycleMode => AppCommand::CycleMode,
                HotkeyEvent::BrightnessUp => AppCommand::StepBrightness(1),
                HotkeyEvent::BrightnessDown => AppCommand::StepBrightness(-1),
            };
            if let Some(weak) = hk_weak.lock().ok().and_then(|g| g.clone()) {
                let _ = slint::invoke_from_event_loop(move || {
                    if let Some(w) = weak.upgrade() {
                        match ev {
                            HotkeyEvent::CycleMode => w.set_flash_cycle(true),
                            HotkeyEvent::BrightnessUp => w.set_flash_up(true),
                            HotkeyEvent::BrightnessDown => w.set_flash_down(true),
                        }
                        let w2 = w.as_weak();
                        Timer::single_shot(Duration::from_millis(220), move || {
                            if let Some(u) = w2.upgrade() {
                                match ev {
                                    HotkeyEvent::CycleMode => u.set_flash_cycle(false),
                                    HotkeyEvent::BrightnessUp => u.set_flash_up(false),
                                    HotkeyEvent::BrightnessDown => u.set_flash_down(false),
                                }
                            }
                        });
                    }
                });
            }
            if hk_cmd.send(cmd).is_err() {
                break;
            }
        }
    });
    let _hk_thread = hotkeys::spawn_hotkey_thread(hotkey_tx);
    let _ipc_thread = spawn_ipc_pipe_server(cmd_tx.clone());
    let _raw_thread = spawn_raw_input_power_thread(key_tx, resume_tx);
    let tray = Arc::new(TrayController::spawn(
        cfg.show_tray_icon,
        modes_meta.clone(),
        cmd_tx.clone(),
    ));

    let wake_show = wake_tx.clone();
    let gui_created_show = Arc::clone(&gui_created);
    let weak_for_show = Arc::clone(&ui_weak_slot);
    let timer_for_show = Arc::clone(&timer_active_slot);
    let cmd_for_show = cmd_tx.clone();
    let on_show_gui: Arc<dyn Fn() + Send + Sync> = Arc::new(move || {
        if gui_created_show.load(Ordering::SeqCst) {
            if let Ok(mut g) = timer_for_show.lock() {
                *g = true;
            }
            let _ = cmd_for_show.send(AppCommand::SetGuiVisible(true));
            let weak_opt = weak_for_show.lock().ok().and_then(|g| g.clone());
            if let Some(weak) = weak_opt {
                let _ = slint::invoke_from_event_loop(move || {
                    if let Some(w) = weak.upgrade() {
                        let _ = w.show();
                    }
                });
            }
        } else {
            let _ = wake_show.send(true);
        }
    });

    let wake_quit = wake_tx.clone();
    let gui_created_quit = Arc::clone(&gui_created);
    let on_quit_gui: Arc<dyn Fn() + Send + Sync> = Arc::new(move || {
        if gui_created_quit.load(Ordering::SeqCst) {
            let _ = slint::invoke_from_event_loop(|| {
                let _ = slint::quit_event_loop();
            });
        } else {
            let _ = wake_quit.send(false);
        }
    });

    let mirror_cb = Arc::clone(&cfg_mirror);
    let weak_for_sync = Arc::clone(&ui_weak_slot);
    let meta_for_sync = modes_meta.clone();
    let on_config_sync: Arc<dyn Fn(AppConfig) + Send + Sync> = Arc::new(move |new_cfg| {
        if let Ok(mut m) = mirror_cb.lock() {
            *m = new_cfg.clone();
        }
        let weak_opt = weak_for_sync.lock().ok().and_then(|g| g.clone());
        let meta = meta_for_sync.clone();
        if let Some(weak) = weak_opt {
            let _ = slint::invoke_from_event_loop(move || {
                if let Some(w) = weak.upgrade() {
                    let fav = w.get_fav_filter();
                    sync_ui_from_config(&w, &new_cfg, &meta, fav);
                }
            });
        }
    });

    let engine_thread = engine_loop::spawn_engine_thread(
        cfg.clone(),
        cmd_rx,
        key_rx,
        resume_rx,
        Arc::clone(&shared),
        on_show_gui,
        on_quit_gui,
        on_config_sync,
    );

    // Lazy GUI: when launched with `--minimized`, Slint MainWindow is NOT allocated until first open.
    if start_minimized {
        tracing::info!("Started minimized (tray/background mode; GUI deferred)");
        if wake_rx.recv() != Ok(true) {
            tray.shutdown();
            let _ = engine_thread.join();
            return Ok(());
        }
    }

    // Create MainWindow on demand.
    let ui = MainWindow::new()?;
    // winit overwrites process-wide keyboard Raw Input registration during EventLoop::new().
    reregister_raw_input_keyboard();
    gui_created.store(true, Ordering::SeqCst);
    if let Ok(mut slot) = ui_weak_slot.lock() {
        *slot = Some(ui.as_weak());
    }
    if let Ok(mut t) = timer_active_slot.lock() {
        *t = true;
    }

    let initial_cfg = cfg_mirror.lock().map(|g| g.clone()).unwrap_or(cfg);
    let ui_cfg = Rc::new(RefCell::new(initial_cfg));
    let fav_only = Rc::new(RefCell::new(false));
    let meta_rc = Rc::new(modes_meta);

    ui.set_app_version(APP_VERSION.into());
    sync_ui_from_config(&ui, &ui_cfg.borrow(), &meta_rc, *fav_only.borrow());
    let _ = cmd_tx.send(AppCommand::SetGuiVisible(true));

    // Helper: persist config, sync UI, and push update to engine thread.
    let commit_cfg = {
        let ui_weak = ui.as_weak();
        let meta = Rc::clone(&meta_rc);
        let fav = Rc::clone(&fav_only);
        let mirror = Arc::clone(&cfg_mirror);
        let tx = cmd_tx.clone();
        let path = cfg_path.clone();
        move |mut c: AppConfig, save_profile: bool| {
            if save_profile && c.active_profile != "off" && c.active_mode != "off" {
                let pid = c.active_profile.clone();
                save_current_into_profile(&mut c, &pid);
            }
            c.sanitize();
            let _ = c.save_to(&path);
            if let Ok(mut m) = mirror.lock() {
                *m = c.clone();
            }
            if let Some(w) = ui_weak.upgrade() {
                sync_ui_from_config(&w, &c, &meta, *fav.borrow());
            }
            let _ = tx.send(AppCommand::ApplyConfig(Box::new(c)));
        }
    };

    // Preview + device-status + live animations timer (stops cleanly when window is hidden!).
    let preview_model = Rc::new(VecModel::from(vec![Color::from_rgb_u8(0, 0, 0); 24]));
    let zone4_model = Rc::new(VecModel::from(vec![Color::from_rgb_u8(0, 0, 0); 4]));
    let bar_h_model = Rc::new(VecModel::from(vec![10.0_f32; 4]));
    ui.set_preview_zones(ModelRc::from(preview_model.clone()));
    ui.set_live_4zones(ModelRc::from(zone4_model.clone()));
    ui.set_live_bar_heights(ModelRc::from(bar_h_model.clone()));
    let wave_phase = Rc::new(RefCell::new(0.0_f32));
    let sweep_state = Rc::new(RefCell::new(-1.0_f32));
    let last_mode_seen = Rc::new(RefCell::new(ui_cfg.borrow().active_mode.clone()));
    let last_wide_seen = Rc::new(RefCell::new(ui.get_is_wide()));
    type ColorApplyFn = Box<dyn FnOnce(&mut AppConfig, Rgb) + Send + 'static>;
    let (pick_tx, pick_rx) = mpsc::channel::<(Rgb, ColorApplyFn)>();
    let preview_timer = Rc::new(Timer::default());
    {
        let ui_weak = ui.as_weak();
        let shared_t = Arc::clone(&shared);
        let pm = preview_model.clone();
        let z4m = zone4_model.clone();
        let bhm = bar_h_model.clone();
        let active_flag = Arc::clone(&timer_active_slot);
        let sw = Rc::clone(&sweep_state);
        let lms = Rc::clone(&last_mode_seen);
        let lws = Rc::clone(&last_wide_seen);
        let wp_t = Rc::clone(&wave_phase);
        let cfg_t = Rc::clone(&ui_cfg);
        let commit_t = commit_cfg.clone();
        preview_timer.start(TimerMode::Repeated, Duration::from_millis(50), move || {
            while let Ok((picked, apply)) = pick_rx.try_recv() {
                let mut cfg = cfg_t.borrow_mut();
                apply(&mut cfg, picked);
                let next = cfg.clone();
                drop(cfg);
                commit_t(next, false);
            }
            if !active_flag.lock().map(|g| *g).unwrap_or(false) {
                return;
            }
            let Some(w) = ui_weak.upgrade() else { return };
            if !w.window().is_visible() {
                return;
            }

            // Recompute slider wave span immediately when crossing wide/compact breakpoint
            let cur_wide = w.get_is_wide();
            if *lws.borrow() != cur_wide {
                *lws.borrow_mut() = cur_wide;
                let span_w = if cur_wide { 348.0 } else { 312.0 };
                w.set_smoothness_wave_cmds(
                    build_wave_commands(w.get_smoothness(), *wp_t.borrow(), span_w).into(),
                );
            }

            // Animate deck light sweep (280ms) on mode/profile change
            let cur_mode = w.get_active_mode().to_string();
            if *lms.borrow() != cur_mode {
                *lms.borrow_mut() = cur_mode;
                *sw.borrow_mut() = -0.2;
            }
            let mut sp = *sw.borrow();
            if (-0.2..=1.2).contains(&sp) {
                sp += 0.16;
                *sw.borrow_mut() = if sp > 1.2 { -1.0 } else { sp };
                w.set_deck_sweep_pos(*sw.borrow());
            }

            if let Ok(st) = shared_t.lock() {
                if w.get_device_label().as_str() != st.device_label {
                    let sub = if st.device_label.contains("24-Zone") {
                        "24-Zone Controller"
                    } else {
                        "4-Zone Controller"
                    };
                    w.set_device_subtitle(sub.into());
                    w.set_device_label(st.device_label.clone().into());
                }
                if w.get_device_connected() != st.connected {
                    w.set_device_connected(st.connected);
                }
                if w.get_device_error().as_str() != st.device_error {
                    w.set_device_error(st.device_error.clone().into());
                }
                let next_vec: Vec<Color> = st.preview_24.iter().copied().map(to_color).collect();
                let changed = next_vec
                    .iter()
                    .enumerate()
                    .any(|(i, c)| pm.row_data(i) != Some(*c));
                if changed {
                    pm.set_vec(next_vec);
                    let z4 = engine::downsample_24_to_4(&st.preview_24);
                    z4m.set_vec(z4.iter().copied().map(to_color).collect::<Vec<_>>());
                    let heights: Vec<f32> = z4
                        .iter()
                        .map(|&(r, g, b)| {
                            if u16::from(r) + u16::from(g) + u16::from(b) == 0 {
                                8.0
                            } else {
                                let lum = (0.299 * f32::from(r)
                                    + 0.587 * f32::from(g)
                                    + 0.114 * f32::from(b))
                                    / 255.0;
                                6.0 + lum * 8.0
                            }
                        })
                        .collect();
                    bhm.set_vec(heights);

                    let avg_r = (z4.iter().map(|c| u16::from(c.0)).sum::<u16>() / 4) as u8;
                    let avg_g = (z4.iter().map(|c| u16::from(c.1)).sum::<u16>() / 4) as u8;
                    let avg_b = (z4.iter().map(|c| u16::from(c.2)).sum::<u16>() / 4) as u8;
                    if u16::from(avg_r) + u16::from(avg_g) + u16::from(avg_b) > 12 {
                        w.set_deck_border_tint(Color::from_argb_u8(52, avg_r, avg_g, avg_b));
                    } else {
                        w.set_deck_border_tint(Color::from_argb_u8(22, 238, 240, 244));
                    }

                    let (ar, ag, ab) = z4[1];
                    let accent = if (u16::from(ar) + u16::from(ag) + u16::from(ab)) > 45 {
                        to_color((ar, ag, ab))
                    } else {
                        Color::from_rgb_u8(59, 130, 246)
                    };
                    w.set_live_accent(accent);
                }
            }
        });
    }

    // Wire UI callbacks
    {
        let tx = cmd_tx.clone();
        let ui_weak = ui.as_weak();
        ui.on_reconnect_clicked(move || {
            if let Some(w) = ui_weak.upgrade() {
                w.set_refresh_flash(true);
                let w2 = w.as_weak();
                Timer::single_shot(Duration::from_millis(320), move || {
                    if let Some(u) = w2.upgrade() {
                        u.set_refresh_flash(false);
                    }
                });
            }
            let _ = tx.send(AppCommand::Reconnect);
        });
    }
    {
        let ui_weak = ui.as_weak();
        ui.on_check_update_clicked(move || {
            if let Some(w) = ui_weak.upgrade() {
                if w.get_update_label().as_str() == "Checking..." {
                    return;
                }
                w.set_update_label("Checking...".into());
            }
            let weak_bg = ui_weak.clone();
            std::thread::spawn(move || {
                let res = check_latest_github_release();
                let _ = slint::invoke_from_event_loop(move || {
                    if let Some(w) = weak_bg.upgrade() {
                        match res {
                            Ok((tag, true)) => {
                                w.set_update_ready(true);
                                w.set_update_label(format!("Update {tag}").into());
                            }
                            Ok((_tag, false)) => {
                                w.set_update_ready(false);
                                w.set_update_label("Up to date".into());
                            }
                            Err(_) => {
                                w.set_update_ready(false);
                                w.set_update_label("Offline".into());
                            }
                        }
                    }
                });
            });
        });
    }
    {
        let c = Rc::clone(&ui_cfg);
        let commit = commit_cfg.clone();
        ui.on_profile_selected(move |prof| {
            let mut cfg = c.borrow_mut();
            let p = prof.as_str();
            if p == "off" {
                cfg.active_profile = "off".into();
                cfg.active_mode = "off".into();
                commit(cfg.clone(), false);
            } else {
                apply_profile(&mut cfg, p);
                commit(cfg.clone(), false);
            }
        });
    }
    {
        let c = Rc::clone(&ui_cfg);
        let commit = commit_cfg.clone();
        ui.on_turn_on_clicked(move || {
            let mut cfg = c.borrow_mut();
            let last = cfg.last_active_profile.clone();
            apply_profile(&mut cfg, &last);
            commit(cfg.clone(), false);
        });
    }
    {
        let ui_weak = ui.as_weak();
        let c = Rc::clone(&ui_cfg);
        let fav = Rc::clone(&fav_only);
        let meta = Rc::clone(&meta_rc);
        ui.on_fav_filter_toggled(move |checked| {
            *fav.borrow_mut() = checked;
            if let Some(w) = ui_weak.upgrade() {
                sync_ui_from_config(&w, &c.borrow(), &meta, checked);
            }
        });
    }
    {
        let c = Rc::clone(&ui_cfg);
        let commit = commit_cfg.clone();
        ui.on_mode_selected(move |id| {
            let mut cfg = c.borrow_mut();
            cfg.active_mode = id.to_string();
            cfg.last_active_mode = id.to_string();
            if cfg.active_profile == "off" {
                cfg.active_profile = cfg.last_active_profile.clone();
            }
            commit(cfg.clone(), true);
        });
    }
    {
        let c = Rc::clone(&ui_cfg);
        let commit = commit_cfg.clone();
        ui.on_mode_fav_toggled(move |id| {
            let mut cfg = c.borrow_mut();
            let s = id.to_string();
            if let Some(pos) = cfg.favorite_modes.iter().position(|x| x == &s) {
                cfg.favorite_modes.remove(pos);
            } else {
                cfg.favorite_modes.push(s);
            }
            commit(cfg.clone(), false);
        });
    }
    {
        let c = Rc::clone(&ui_cfg);
        let commit = commit_cfg.clone();
        ui.on_brightness_changed(move |v| {
            let mut cfg = c.borrow_mut();
            cfg.brightness = v.clamp(1, 4);
            commit(cfg.clone(), true);
        });
    }
    {
        let c = Rc::clone(&ui_cfg);
        let commit = commit_cfg.clone();
        ui.on_speed_changed(move |v| {
            let mut cfg = c.borrow_mut();
            cfg.speed = v.clamp(1, 4);
            commit(cfg.clone(), true);
        });
    }
    {
        let c = Rc::clone(&ui_cfg);
        let commit = commit_cfg.clone();
        let ui_weak = ui.as_weak();
        let wp = Rc::clone(&wave_phase);
        ui.on_smoothness_changed(move |v| {
            let clamped = v.clamp(0, 100);
            let mut cfg = c.borrow_mut();
            cfg.smoothness = clamped;
            commit(cfg.clone(), true);
            let mut ph = wp.borrow_mut();
            *ph = (*ph + 0.35) % std::f32::consts::TAU;
            if let Some(w) = ui_weak.upgrade() {
                let span_w = if w.get_is_wide() { 348.0 } else { 312.0 };
                w.set_smoothness_wave_cmds(build_wave_commands(clamped, *ph, span_w).into());
            }
        });
    }
    {
        let c = Rc::clone(&ui_cfg);
        let commit = commit_cfg.clone();
        ui.on_fps_changed(move |v| {
            let mut cfg = c.borrow_mut();
            cfg.fps = v.clamp(15, 60);
            commit(cfg.clone(), false);
        });
    }
    {
        let c = Rc::clone(&ui_cfg);
        let commit = commit_cfg.clone();
        ui.on_palette_changed(move |p| {
            let mut cfg = c.borrow_mut();
            cfg.palette = p.to_string();
            commit(cfg.clone(), true);
        });
    }
    {
        let c = Rc::clone(&ui_cfg);
        let commit = commit_cfg.clone();
        ui.on_autostart_toggled(move |enabled| {
            let exe = std::env::current_exe().unwrap_or_default();
            let mut ops = WindowsAutostartOps;
            let res = apply_autostart(&mut ops, enabled, &exe);
            let mut cfg = c.borrow_mut();
            cfg.start_with_windows = res.is_ok() && enabled;
            commit(cfg.clone(), false);
        });
    }
    {
        let c = Rc::clone(&ui_cfg);
        let commit = commit_cfg.clone();
        let tray_c = Arc::clone(&tray);
        ui.on_tray_toggled(move |enabled| {
            tray_c.set_visible(enabled);
            let mut cfg = c.borrow_mut();
            cfg.show_tray_icon = enabled;
            commit(cfg.clone(), false);
        });
    }

    // Contextual option callbacks
    {
        let c = Rc::clone(&ui_cfg);
        let commit = commit_cfg.clone();
        ui.on_static_sync_toggled(move |v| {
            let mut cfg = c.borrow_mut();
            cfg.static_sync_all = v;
            if v {
                let first = static_colors_rgb(&cfg)[0];
                set_static_colors_rgb(&mut cfg, [first; 4]);
            }
            commit(cfg.clone(), false);
        });
    }
    {
        let c = Rc::clone(&ui_cfg);
        let tx = pick_tx.clone();
        ui.on_static_zone_clicked(move |idx| {
            let z = (idx as usize).min(3);
            let cur = static_colors_rgb(&c.borrow())[z];
            let tx = tx.clone();
            pick_color_dialog_async(cur, move |picked| {
                let apply: ColorApplyFn = Box::new(move |cfg, col| {
                    let mut cols = static_colors_rgb(cfg);
                    if cfg.static_sync_all {
                        cols = [col; 4];
                    } else {
                        cols[z] = col;
                    }
                    set_static_colors_rgb(cfg, cols);
                });
                let _ = tx.send((picked, apply));
            });
        });
    }
    {
        let c = Rc::clone(&ui_cfg);
        let commit = commit_cfg.clone();
        ui.on_preset_clicked(move |name| {
            let Some(colors) = find_preset(name.as_str()) else {
                return;
            };
            let mut cfg = c.borrow_mut();
            match cfg.active_mode.as_str() {
                "audio_visualizer" => {
                    set_zone_colors(&mut cfg, "audio_zone_colors", colors);
                    set_accent_use_palette(&mut cfg, "audio_visualizer", false);
                    set_extra_bool(&mut cfg, "audio_sync_all", false);
                }
                "step_ladder" => {
                    set_zone_colors(&mut cfg, "step_ladder_zone_colors", colors);
                    set_accent_use_palette(&mut cfg, "step_ladder", false);
                    set_extra_bool(&mut cfg, "step_ladder_sync_all", false);
                }
                _ => {
                    set_static_colors_rgb(&mut cfg, colors);
                    cfg.static_sync_all = false;
                }
            }
            commit(cfg.clone(), false);
        });
    }
    {
        let c = Rc::clone(&ui_cfg);
        let commit = commit_cfg.clone();
        ui.on_wave_dir_changed(move |right| {
            let mut cfg = c.borrow_mut();
            cfg.wave_direction = if right { "right" } else { "left" }.into();
            commit(cfg.clone(), false);
        });
    }
    {
        let c = Rc::clone(&ui_cfg);
        let commit = commit_cfg.clone();
        ui.on_reactive_palette_toggled(move |v| {
            let mut cfg = c.borrow_mut();
            cfg.reactive_use_palette = v;
            commit(cfg.clone(), false);
        });
    }
    {
        let c = Rc::clone(&ui_cfg);
        let commit = commit_cfg.clone();
        ui.on_reactive_glow_toggled(move |v| {
            let mut cfg = c.borrow_mut();
            cfg.reactive_base_glow = v;
            commit(cfg.clone(), false);
        });
    }
    {
        let c = Rc::clone(&ui_cfg);
        let tx = pick_tx.clone();
        ui.on_reactive_accent_clicked(move || {
            let rc = c.borrow().reactive_color;
            let tx = tx.clone();
            pick_color_dialog_async((rc[0], rc[1], rc[2]), move |picked| {
                let apply: ColorApplyFn = Box::new(move |cfg, col| {
                    cfg.reactive_color = [col.0, col.1, col.2];
                });
                let _ = tx.send((picked, apply));
            });
        });
    }
    {
        let c = Rc::clone(&ui_cfg);
        let commit = commit_cfg.clone();
        ui.on_pulse_style_changed(move |cylon| {
            let mut cfg = c.borrow_mut();
            set_extra_str(
                &mut cfg,
                "pulse_submode",
                if cylon {
                    "cylon_scanner"
                } else {
                    "pulse_center"
                },
            );
            commit(cfg.clone(), false);
        });
    }
    {
        let c = Rc::clone(&ui_cfg);
        let commit = commit_cfg.clone();
        ui.on_mode_palette_toggled(move |v| {
            let mut cfg = c.borrow_mut();
            let mid = cfg.active_mode.clone();
            set_accent_use_palette(&mut cfg, &mid, v);
            // Match Python: turning Palette ON disables Sync for multi-color modes.
            if v {
                match mid.as_str() {
                    "dual_clash" => set_extra_bool(&mut cfg, "dual_clash_sync_both", false),
                    "audio_visualizer" => set_extra_bool(&mut cfg, "audio_sync_all", false),
                    "step_ladder" => set_extra_bool(&mut cfg, "step_ladder_sync_all", false),
                    _ => {}
                }
            }
            commit(cfg.clone(), false);
        });
    }
    {
        let c = Rc::clone(&ui_cfg);
        let tx = pick_tx.clone();
        ui.on_mode_accent_clicked(move || {
            let mid = c.borrow().active_mode.clone();
            let cur = get_accent_color(&c.borrow(), &mid);
            let tx = tx.clone();
            pick_color_dialog_async(cur, move |picked| {
                let apply: ColorApplyFn = Box::new(move |cfg, col| {
                    set_accent_color(cfg, &mid, col);
                    if mid == "dual_clash" && extra_bool(cfg, "dual_clash_sync_both", false) {
                        set_dual_right_color(cfg, col);
                    }
                });
                let _ = tx.send((picked, apply));
            });
        });
    }
    {
        let c = Rc::clone(&ui_cfg);
        let tx = pick_tx.clone();
        ui.on_dual_right_clicked(move || {
            let cur = get_dual_right_color(&c.borrow());
            let tx = tx.clone();
            pick_color_dialog_async(cur, move |picked| {
                let apply: ColorApplyFn = Box::new(move |cfg, col| {
                    set_dual_right_color(cfg, col);
                    if extra_bool(cfg, "dual_clash_sync_both", false) {
                        set_accent_color(cfg, "dual_clash", col);
                    }
                });
                let _ = tx.send((picked, apply));
            });
        });
    }
    {
        let c = Rc::clone(&ui_cfg);
        let commit = commit_cfg.clone();
        ui.on_dual_sync_toggled(move |v| {
            let mut cfg = c.borrow_mut();
            set_extra_bool(&mut cfg, "dual_clash_sync_both", v);
            if v {
                set_accent_use_palette(&mut cfg, "dual_clash", false);
                let left = get_accent_color(&cfg, "dual_clash");
                set_dual_right_color(&mut cfg, left);
            }
            commit(cfg.clone(), false);
        });
    }
    {
        let c = Rc::clone(&ui_cfg);
        let commit = commit_cfg.clone();
        ui.on_aurora_style_changed(move |rain| {
            let mut cfg = c.borrow_mut();
            set_extra_str(
                &mut cfg,
                "aurora_submode",
                if rain { "raindrop" } else { "aurora" },
            );
            commit(cfg.clone(), false);
        });
    }
    {
        let c = Rc::clone(&ui_cfg);
        let commit = commit_cfg.clone();
        ui.on_ambilight_boost_changed(move |v| {
            let mut cfg = c.borrow_mut();
            cfg.ambilight_boost = v.clamp(100, 180);
            commit(cfg.clone(), false);
        });
    }
    {
        let c = Rc::clone(&ui_cfg);
        let commit = commit_cfg.clone();
        ui.on_audio_style_changed(move |lr| {
            let mut cfg = c.borrow_mut();
            set_extra_str(
                &mut cfg,
                "audio_style",
                if lr { "left_right" } else { "center_out" },
            );
            commit(cfg.clone(), false);
        });
    }
    {
        let c = Rc::clone(&ui_cfg);
        let commit = commit_cfg.clone();
        ui.on_audio_sync_toggled(move |v| {
            let mut cfg = c.borrow_mut();
            set_extra_bool(&mut cfg, "audio_sync_all", v);
            if v {
                set_accent_use_palette(&mut cfg, "audio_visualizer", false);
                let first = get_zone_colors(&cfg, "audio_zone_colors")[0];
                set_zone_colors(&mut cfg, "audio_zone_colors", [first; 4]);
            }
            commit(cfg.clone(), false);
        });
    }
    {
        let c = Rc::clone(&ui_cfg);
        let tx = pick_tx.clone();
        ui.on_audio_zone_clicked(move |idx| {
            let z = (idx as usize).min(3);
            let cur = get_zone_colors(&c.borrow(), "audio_zone_colors")[z];
            let tx = tx.clone();
            pick_color_dialog_async(cur, move |picked| {
                let apply: ColorApplyFn = Box::new(move |cfg, col| {
                    let mut cols = get_zone_colors(cfg, "audio_zone_colors");
                    if extra_bool(cfg, "audio_sync_all", false) {
                        cols = [col; 4];
                    } else {
                        cols[z] = col;
                    }
                    set_zone_colors(cfg, "audio_zone_colors", cols);
                });
                let _ = tx.send((picked, apply));
            });
        });
    }
    {
        let c = Rc::clone(&ui_cfg);
        let commit = commit_cfg.clone();
        ui.on_step_sync_toggled(move |v| {
            let mut cfg = c.borrow_mut();
            set_extra_bool(&mut cfg, "step_ladder_sync_all", v);
            if v {
                set_accent_use_palette(&mut cfg, "step_ladder", false);
                let first = get_zone_colors(&cfg, "step_ladder_zone_colors")[0];
                set_zone_colors(&mut cfg, "step_ladder_zone_colors", [first; 4]);
            }
            commit(cfg.clone(), false);
        });
    }
    {
        let c = Rc::clone(&ui_cfg);
        let tx = pick_tx.clone();
        ui.on_step_zone_clicked(move |idx| {
            let z = (idx as usize).min(3);
            let cur = get_zone_colors(&c.borrow(), "step_ladder_zone_colors")[z];
            let tx = tx.clone();
            pick_color_dialog_async(cur, move |picked| {
                let apply: ColorApplyFn = Box::new(move |cfg, col| {
                    let mut cols = get_zone_colors(cfg, "step_ladder_zone_colors");
                    if extra_bool(cfg, "step_ladder_sync_all", false) {
                        cols = [col; 4];
                    } else {
                        cols[z] = col;
                    }
                    set_zone_colors(cfg, "step_ladder_zone_colors", cols);
                });
                let _ = tx.send((picked, apply));
            });
        });
    }

    // Hide (pause preview timer, zero CPU) & Quit
    let hide_window = {
        let ui_weak = ui.as_weak();
        let tx = cmd_tx.clone();
        let active_flag = Arc::clone(&timer_active_slot);
        move || {
            if let Ok(mut g) = active_flag.lock() {
                *g = false;
            }
            let _ = tx.send(AppCommand::SetGuiVisible(false));
            if let Some(w) = ui_weak.upgrade() {
                let _ = w.hide();
            }
        }
    };
    {
        let hw = hide_window.clone();
        ui.on_hide_clicked(hw);
    }
    {
        let hw = hide_window.clone();
        ui.window().on_close_requested(move || {
            hw();
            slint::CloseRequestResponse::KeepWindowShown
        });
    }
    {
        let tx = cmd_tx.clone();
        ui.on_quit_clicked(move || {
            let _ = tx.send(AppCommand::Quit);
        });
    }

    ui.show()?;
    slint::run_event_loop_until_quit()?;

    drop(preview_timer);
    tray.shutdown();
    let _ = cmd_tx.send(AppCommand::Quit);
    let _ = engine_thread.join();
    Ok(())
}

#[cfg(test)]
mod tests {
    use crate::diagnose::build_diagnose_report;
    use crate::drivers::ite_4zone::{build_feature_report, build_off_report, REPORT_LENGTH};
    use crate::drivers::lamparray_24zone::{
        build_control_report, build_frame_packets, build_off_report as build_lamp_off,
        DYNAMIC_LIGHTING_HINT, LAMP_ARRAY_PACKET_SIZE,
    };
    use crate::drivers::transport::{mock::MockTransport, HidDeviceInfo};
    use crate::drivers::{ActiveDriverKind, DriverManager};

    fn fake_4zone() -> HidDeviceInfo {
        HidDeviceInfo {
            vendor_id: 0x048D,
            product_id: 0xC993,
            usage_page: 0xFF89,
            usage: 0x00CC,
            interface_number: 0,
            product_string: "ITE Device(8295)".to_string(),
            path: "mock://4zone".to_string(),
        }
    }

    fn fake_24zone() -> HidDeviceInfo {
        HidDeviceInfo {
            vendor_id: 0x048D,
            product_id: 0xC693,
            usage_page: 0x0059,
            usage: 0x0001,
            interface_number: 0,
            product_string: "ITE Device(8295) LampArray".to_string(),
            path: "mock://24zone".to_string(),
        }
    }

    #[test]
    fn ite_4zone_report_matches_python_bytes() {
        let pkt = build_feature_report(
            [(255, 0, 128), (0, 200, 0), (0, 0, 255), (100, 100, 100)],
            2, // 50% scale
            4,
            false,
        );
        assert_eq!(pkt.len(), REPORT_LENGTH);
        assert_eq!(&pkt[0..5], &[0xCC, 0x16, 0x01, 0x04, 0x02]);
        assert_eq!(&pkt[5..17], &[128, 0, 64, 0, 100, 0, 0, 0, 128, 50, 50, 50]);
        assert!(pkt[17..].iter().all(|&b| b == 0));

        let off = build_off_report();
        assert_eq!(&off[0..5], &[0xCC, 0x16, 0x00, 0x01, 0x00]);
        assert!(off[5..].iter().all(|&b| b == 0));

        // All-black frame must emit true Hardware Off
        let black = build_feature_report([(0, 0, 0); 4], 4, 4, false);
        assert_eq!(black, off);
    }

    #[test]
    fn lamparray_24zone_reports_match_python_bytes() {
        assert_eq!(build_control_report(false), [0x06, 0x00]);
        assert_eq!(build_control_report(true), [0x06, 0x01]);

        let solid = build_frame_packets(&[(0, 200, 255); 24], 4);
        assert_eq!(solid.len(), 1);
        assert_eq!(solid[0].len(), LAMP_ARRAY_PACKET_SIZE);
        assert_eq!(solid[0][0], 0x05);
        assert_eq!(solid[0][1], 0x01);
        assert_eq!(&solid[0][2..6], &[0, 0, 23, 0]);
        assert_eq!(&solid[0][6..10], &[0, 200, 255, 0x01]);

        let mut grad = [(0u8, 0u8, 0u8); 24];
        grad[0] = (255, 0, 0);
        let multi = build_frame_packets(&grad, 4);
        assert_eq!(multi.len(), 3);
        assert_eq!(multi[0][0], 0x04);
        assert_eq!(multi[0][1], 0x08);
        assert_eq!(multi[0][2], 0x00);
        assert_eq!(multi[1][2], 0x00);
        assert_eq!(multi[2][2], 0x01); // commit flag on 3rd packet
        assert_eq!(&multi[0][19..23], &[255, 0, 0, 0x01]);

        let off = build_lamp_off();
        assert_eq!(off[0], 0x05);
        assert_eq!(&off[6..10], &[0, 0, 0, 0x01]);
    }

    #[test]
    fn driver_manager_prioritizes_24zone_and_keeps_hint_when_blocked() {
        let mock = MockTransport {
            devices: vec![fake_4zone(), fake_24zone()],
            fail_open: true,
            ..Default::default()
        };
        let mut mgr = DriverManager::new(mock);
        assert!(!mgr.connect());
        assert_eq!(mgr.kind(), ActiveDriverKind::LampArray24Zone);
        assert_eq!(mgr.last_error(), Some(DYNAMIC_LIGHTING_HINT));

        let mock_ok = MockTransport {
            devices: vec![fake_4zone(), fake_24zone()],
            ..Default::default()
        };
        let mut mgr_ok = DriverManager::new(mock_ok);
        assert!(mgr_ok.connect());
        assert_eq!(mgr_ok.kind(), ActiveDriverKind::LampArray24Zone);
        assert_eq!(mgr_ok.transport().sent_reports, vec![vec![0x06, 0x00]]);
    }

    #[test]
    fn diagnose_report_marks_both_targets() {
        let report = build_diagnose_report(&[fake_4zone(), fake_24zone()], "Lenovo LOQ 15IRX9");
        assert!(report.contains("[MATCH 4-Zone]"));
        assert!(report.contains("[MATCH 24-Zone LampArray]"));
        assert!(report.contains("1 matching 24-Zone LampArray, 1 matching 4-Zone RGB target."));
    }

    #[test]
    fn driver_manager_send_and_turn_off_both_kinds() {
        let mut ite = DriverManager::new(MockTransport {
            devices: vec![fake_4zone()],
            ..Default::default()
        });
        assert!(ite.send_frame_4zone([(0, 200, 255); 4], 4, 4));
        assert_eq!(ite.kind(), ActiveDriverKind::Ite4Zone);
        assert!(ite.turn_off());
        assert_eq!(ite.transport().sent_reports.len(), 2);
        assert_eq!(ite.transport().sent_reports[1][2], 0x00);

        let mut lamp = DriverManager::new(MockTransport {
            devices: vec![fake_24zone()],
            ..Default::default()
        });
        assert!(lamp.send_frame_4zone(
            [(255, 0, 0), (0, 255, 0), (0, 0, 255), (255, 255, 0)],
            4,
            4
        ));
        // Unforced multi-packet write within 28 ms skips cleanly without disconnecting.
        let mut multi = [(0, 0, 0); 24];
        multi[0] = (255, 0, 0);
        assert!(lamp.send_frame_24(&multi, 4, false));
        assert!(lamp.is_connected());
        assert_eq!(lamp.transport().sent_reports.len(), 4);
        assert!(lamp.turn_off());
        // 1 control (0x06) + 3 multi (0x04) + 1 range off (0x05)
        assert_eq!(lamp.transport().sent_reports.len(), 5);
        assert_eq!(lamp.transport().sent_reports[4][0], 0x05);

        let mut failing = DriverManager::new(MockTransport {
            devices: vec![fake_4zone()],
            fail_first_report: true,
            ..Default::default()
        });
        assert!(!failing.send_frame_4zone([(255, 0, 0); 4], 4, 4));
        assert!(!failing.is_connected());
    }

    #[test]
    fn all_19_core_modes_render_cleanly_across_palettes_and_speeds() {
        use crate::modes::RgbMode;
        let mut list = crate::modes::core_modes();
        assert_eq!(list.len(), 19);
        for mode in &mut list {
            assert!(!mode.id().is_empty() && !mode.name().is_empty());
            mode.on_activate();
            for &palette in crate::palettes::PALETTE_NAMES {
                for &speed in &[0.45, 0.90, 1.40, 2.00] {
                    for &dt in &[0.0, 0.016, 0.05, 0.25] {
                        let ctx = crate::modes::RenderContext::new(dt, speed, palette);
                        let _ = mode.render(&ctx);
                    }
                }
            }
        }
        // Exercise alternate sub-modes (raindrop & cylon scanner) + custom accent paths
        let ctx = crate::modes::RenderContext::new(0.05, 1.4, "Cyberpunk");
        let mut aurora = crate::modes::effects::AuroraRainMode::default();
        aurora.raindrop = true;
        aurora.on_activate();
        for _ in 0..20 {
            let _ = aurora.render(&ctx);
        }
        let mut cylon = crate::modes::effects::PulseScannerMode::default();
        cylon.cylon = true;
        cylon.use_palette = false;
        cylon.accent_color = (0, 200, 255);
        cylon.on_activate();
        for _ in 0..20 {
            let _ = cylon.render(&ctx);
        }
    }

    #[test]
    fn engine_sampling_diffing_and_smoothing_behave_correctly() {
        let z4 = [(255, 0, 0), (0, 255, 0), (0, 0, 255), (100, 100, 100)];
        let z24 = crate::engine::upsample_4_to_24(&z4);
        assert_eq!(crate::engine::downsample_24_to_4(&z24), z4);

        let a = [(10, 20, 30)];
        assert!(crate::engine::frames_exceed_threshold(&a, None, 2));
        assert!(!crate::engine::frames_exceed_threshold(
            &[(11, 20, 30)],
            Some(&a),
            2
        ));
        assert!(crate::engine::frames_exceed_threshold(
            &[(0, 20, 30)],
            Some(&[(1, 20, 30)]),
            2
        ));

        let mut eng = crate::engine::RgbEngine::default();
        let mut st = crate::modes::wave::StaticMode::default();
        let (f1, send1) = eng.step(&mut st, 0.016);
        assert!(send1);
        assert_eq!(f1[0], (0, 240, 255));
        let (_f2, send2) = eng.step(&mut st, 0.016);
        assert!(!send2);
        eng.reset_cache();
        let (_f3, send3) = eng.step(&mut st, 0.016);
        assert!(send3);
    }

    #[test]
    fn all_24_modes_and_reactive_inputs_work() {
        use crate::audio::AudioPeak;
        use crate::modes::reactive::{
            map_raw_key_to_loq_zone, AudioVisualizerMode, RippleTypeMode, ScreenAmbilightMode,
            SystemMonitorMode, WpmHeatmapMode,
        };
        use crate::modes::{ModeOutput, RenderContext, RgbMode};
        use crate::sysmon::SysMetrics;

        assert_eq!(crate::modes::all_modes().len(), 24);
        assert_eq!(map_raw_key_to_loq_zone(0x10, 0x2A, false), 0); // LShift
        assert_eq!(map_raw_key_to_loq_zone(0x10, 0x36, false), 2); // RShift
        assert_eq!(map_raw_key_to_loq_zone(0x0D, 0x1C, false), 2); // Main Enter
        assert_eq!(map_raw_key_to_loq_zone(0x0D, 0x1C, true), 3); // Numpad Enter

        let ctx = RenderContext::new(0.05, 1.4, "Cyberpunk");

        let mut vis = AudioVisualizerMode::default();
        vis.set_test_peak(AudioPeak {
            master: 0.7,
            left: 0.8,
            right: 0.4,
            available: true,
        });
        assert!(matches!(vis.render(&ctx), ModeOutput::Zones24(_)));

        let mut sys = SystemMonitorMode::default();
        sys.set_test_metrics(SysMetrics {
            cpu_percent: 90.0,
            ram_percent: 92.0,
        });
        assert!(matches!(sys.render(&ctx), ModeOutput::Zones4(_)));

        let mut amb = ScreenAmbilightMode::default();
        amb.set_test_slices([(10, 20, 30), (40, 50, 60), (70, 80, 90), (100, 110, 120)]);
        assert_eq!(
            amb.render(&ctx),
            ModeOutput::Zones4([(10, 20, 30), (40, 50, 60), (70, 80, 90), (100, 110, 120)])
        );

        let mut rip = RippleTypeMode::default();
        assert_eq!(rip.render(&ctx), ModeOutput::Zones24([(0, 0, 0); 24]));
        rip.on_key_event(0x41, 0x1E, false, crate::palettes::CYBERPUNK);
        assert_ne!(rip.render(&ctx), ModeOutput::Zones24([(0, 0, 0); 24]));

        let mut wpm = WpmHeatmapMode::default();
        for _ in 0..10 {
            wpm.on_key_down(0x41);
        }
        wpm.on_key_down(0x10); // Shift ignored
        assert!(matches!(wpm.render(&ctx), ModeOutput::Zones24(_)));
    }

    #[test]
    fn config_preserves_unknown_python_fields_and_migrates_safely() {
        let dir = std::env::temp_dir().join(format!("loq-cfg-test-{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&dir);
        std::fs::create_dir_all(&dir).unwrap();
        let path = dir.join("config.json");

        // Real-style Python v2.1.0 JSON with extra fields and legacy mode id
        let input = r#"{
            "config_version": 2,
            "active_mode": "reactive_typing",
            "brightness": 99,
            "palette": "InvalidPalette",
            "profiles": { "profile_1": { "mode": "smooth_wave" } },
            "audio_sync_all": true
        }"#;
        std::fs::write(&path, input).unwrap();
        let loaded = crate::config::AppConfig::load_from(&path);
        assert_eq!(loaded.config_version, crate::config::CURRENT_CONFIG_VERSION);
        assert_eq!(loaded.active_mode, "ripple_type");
        assert_eq!(loaded.brightness, 4);
        assert_eq!(loaded.palette, "Cyberpunk");
        assert!(loaded.extra.contains_key("profiles"));
        assert!(loaded.extra.contains_key("audio_sync_all"));
        assert!(dir.join("config.json.bak").exists());

        // Round-trip preserves Python fields verbatim
        let saved = std::fs::read_to_string(&path).unwrap();
        assert!(saved.contains("audio_sync_all"));
        assert!(saved.contains("profile_1"));
        let _ = std::fs::remove_dir_all(&dir);
    }

    #[test]
    fn ipc_autostart_power_and_raw_input_guards() {
        use crate::autostart::{apply_autostart, AutostartOps};
        use crate::ipc::parse_ipc_command;
        use crate::power::{
            is_resume_event, is_sleep_gap, PBT_APMRESUMEAUTOMATIC, WM_POWERBROADCAST,
        };
        use crate::raw_input::is_internal_keyboard_path;

        assert_eq!(
            parse_ipc_command("mode:smooth_wave"),
            Some(("MODE".into(), "smooth_wave".into()))
        );
        assert_eq!(parse_ipc_command("show"), Some(("SHOW".into(), "".into())));
        assert_eq!(parse_ipc_command("mode:../../evil"), None);
        assert_eq!(parse_ipc_command("exec:calc"), None);

        assert!(is_resume_event(WM_POWERBROADCAST, PBT_APMRESUMEAUTOMATIC));
        assert!(is_sleep_gap(std::time::Duration::from_millis(1200)));
        assert!(!is_sleep_gap(std::time::Duration::from_millis(50)));

        assert!(is_internal_keyboard_path(r"\\?\ACPI#MSFT0001#4&123#{guid}"));
        assert!(is_internal_keyboard_path(
            r"\\?\HID#VID_048D&PID_C993#{guid}"
        ));
        assert!(!is_internal_keyboard_path(
            r"\\?\HID#VID_1A2C&PID_0001#{guid}"
        ));
        assert!(!is_internal_keyboard_path(""));

        struct MockAuto {
            fail_task: bool,
            task: bool,
            reg: bool,
        }
        impl AutostartOps for MockAuto {
            fn set_task(&mut self, en: bool, _e: &str, _a: &str) -> Result<(), String> {
                if en && self.fail_task {
                    return Err("denied".into());
                }
                self.task = en;
                Ok(())
            }
            fn set_registry(&mut self, en: bool, _c: &str) -> Result<(), String> {
                self.reg = en;
                Ok(())
            }
            fn is_task_enabled(&self) -> bool {
                self.task
            }
            fn is_registry_enabled(&self) -> bool {
                self.reg
            }
        }
        let exe = std::path::Path::new(r"C:\App\LOQ-RGB-Controller.exe");
        let mut ops = MockAuto {
            fail_task: false,
            task: false,
            reg: true,
        };
        assert_eq!(
            apply_autostart(&mut ops, true, exe).unwrap(),
            "task_scheduler"
        );
        assert!(ops.task && !ops.reg); // legacy Run entry cleaned up
        let mut fb = MockAuto {
            fail_task: true,
            task: false,
            reg: false,
        };
        assert_eq!(
            apply_autostart(&mut fb, true, exe).unwrap(),
            "registry_fallback"
        );
        assert!(!fb.task && fb.reg);
        assert_eq!(apply_autostart(&mut fb, false, exe).unwrap(), "disabled");
        assert!(!fb.task && !fb.reg);
    }

    #[test]
    fn updater_semver_sums_and_security_checks() {
        use crate::updater::{
            constant_time_eq, is_newer_version, is_trusted_download_url, parse_sha256sums,
            sha256_hex, verify_signature_soft_fail, SignatureStatus,
        };
        assert!(is_newer_version("v2.1.0", "v2.3.0"));
        assert!(is_newer_version("v2.3.0-dev", "v2.3.0"));
        assert!(!is_newer_version("v2.3.0", "v2.1.0"));
        assert!(is_trusted_download_url(
            "https://github.com/org/repo/releases/x"
        ));
        assert!(!is_trusted_download_url("https://evil.example/Setup.exe"));

        let digest = sha256_hex(b"loq-installer");
        let sums = format!("{digest}  LOQ-RGB-Controller-v2.3.0-Setup.exe\n");
        let got = parse_sha256sums(&sums, "LOQ-RGB-Controller-v2.3.0-Setup.exe").unwrap();
        assert!(constant_time_eq(&got, &digest));
        assert!(!constant_time_eq(&got, &"0".repeat(64)));
        assert_eq!(
            verify_signature_soft_fail(b"x", None),
            SignatureStatus::NotConfigured
        );
    }
}
