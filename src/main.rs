#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

slint::include_modules!();

mod app_state;
mod config;
mod diagnose;
mod drivers;
mod engine;
mod log;
mod modes;
mod platform;
mod ui_wiring;
mod updater;

#[cfg(test)]
mod tests;

use std::cell::RefCell;
use std::rc::Rc;
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::mpsc::{self};
use std::sync::{Arc, Mutex};
use std::time::Duration;

use app_state::{
    apply_profile, extra_bool, extra_str, get_accent_color, get_accent_use_palette,
    get_dual_right_color, get_zone_colors, mode_short_desc, mode_sort_order,
    save_current_into_profile, save_mode_settings, static_colors_rgb, AppCommand, SharedStatus,
    APP_CHANGELOG, APP_VERSION,
};
use config::{default_config_path, AppConfig};
use drivers::base::Rgb;
use drivers::transport::HidApiTransport;
use drivers::DriverManager;
use platform::autostart::{AutostartOps, WindowsAutostartOps};
use platform::hotkeys::{self, HotkeyEvent};
use platform::ipc::{
    self, send_pipe_command, spawn_ipc_pipe_server, InstanceMutex, MUTEX_NAME, PIPE_NAME,
};
use platform::raw_input::{reregister_raw_input_keyboard, spawn_raw_input_power_thread};
use platform::win_shell::TrayController;
use slint::{Color, ComponentHandle, Model, ModelRc, Timer, TimerMode, VecModel};

thread_local! {
    static UI_CFG_REF: RefCell<Option<Rc<RefCell<AppConfig>>>> = const { RefCell::new(None) };
}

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
            "--cmd" => {
                if let Some(val) = args.get(i + 1) {
                    let up = val.trim().to_ascii_uppercase();
                    if matches!(up.as_str(), "ON" | "OFF" | "TOGGLE" | "SHOW") {
                        return Some(up);
                    }
                }
            }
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
pub(crate) fn build_wave_commands(smoothness: i32, phase: f32, full_w: f32) -> String {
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

pub(crate) fn sync_ui_from_config(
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

#[cfg(windows)]
fn enable_per_monitor_dpi_awareness() {
    use windows::Win32::UI::HiDpi::{
        SetProcessDpiAwarenessContext, DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE,
        DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2,
    };
    unsafe {
        if SetProcessDpiAwarenessContext(DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2).is_err() {
            let _ = SetProcessDpiAwarenessContext(DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE);
        }
    }
}

#[cfg(windows)]
fn attach_parent_console() {
    use windows::Win32::System::Console::{AttachConsole, ATTACH_PARENT_PROCESS};
    let _ = unsafe { AttachConsole(ATTACH_PARENT_PROCESS) };
}

fn main() -> anyhow::Result<()> {
    // Must run before any Win32 HWND (Raw Input / Tray / winit) is created so DPI stays Per-Monitor V2.
    #[cfg(windows)]
    enable_per_monitor_dpi_awareness();
    let _log_guard = log::init_logging();
    let args: Vec<String> = std::env::args().collect();

    #[cfg(windows)]
    if args.iter().any(|a| {
        matches!(
            a.as_str(),
            "--diagnose" | "--smoke-test" | "--demo" | "--probe-sensors"
        )
    }) {
        attach_parent_console();
    }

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
        let mut meter = platform::audio::AudioPeakMeter::new();
        let peak = meter.read();
        meter.close();
        let mut sys = platform::sysmon::SysMonitor::default();
        let _ = sys.sample();
        std::thread::sleep(Duration::from_millis(180));
        let m = sys.sample();
        let amb = platform::ambilight::capture_4_slices(1.35);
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
                        ui_wiring::maybe_check_updates(w.as_weak(), false);
                    }
                });
            }
        } else {
            let _ = wake_show.send(true);
        }
    });

    let wake_toggle = wake_tx.clone();
    let gui_created_toggle = Arc::clone(&gui_created);
    let weak_for_toggle = Arc::clone(&ui_weak_slot);
    let timer_for_toggle = Arc::clone(&timer_active_slot);
    let cmd_for_toggle = cmd_tx.clone();
    let on_toggle_gui: Arc<dyn Fn() + Send + Sync> = Arc::new(move || {
        if gui_created_toggle.load(Ordering::SeqCst) {
            let weak_opt = weak_for_toggle.lock().ok().and_then(|g| g.clone());
            let timer_t = Arc::clone(&timer_for_toggle);
            let tx_t = cmd_for_toggle.clone();
            if let Some(weak) = weak_opt {
                let _ = slint::invoke_from_event_loop(move || {
                    if let Some(w) = weak.upgrade() {
                        if w.window().is_visible() {
                            if let Ok(mut g) = timer_t.lock() {
                                *g = false;
                            }
                            let _ = tx_t.send(AppCommand::SetGuiVisible(false));
                            let _ = w.hide();
                        } else {
                            if let Ok(mut g) = timer_t.lock() {
                                *g = true;
                            }
                            let _ = tx_t.send(AppCommand::SetGuiVisible(true));
                            let _ = w.show();
                            ui_wiring::maybe_check_updates(w.as_weak(), false);
                        }
                    }
                });
            }
        } else {
            let _ = wake_toggle.send(true);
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
                UI_CFG_REF.with(|slot| {
                    if let Some(rc) = slot.borrow().as_ref() {
                        if let Ok(mut cur) = rc.try_borrow_mut() {
                            *cur = new_cfg.clone();
                        }
                    }
                });
                if let Some(w) = weak.upgrade() {
                    let fav = w.get_fav_filter();
                    sync_ui_from_config(&w, &new_cfg, &meta, fav);
                }
            });
        }
    });

    let engine_thread = engine::runner::spawn_engine_thread(
        cfg.clone(),
        cmd_rx,
        key_rx,
        resume_rx,
        Arc::clone(&shared),
        on_show_gui,
        on_toggle_gui,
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
    UI_CFG_REF.with(|slot| *slot.borrow_mut() = Some(Rc::clone(&ui_cfg)));
    let fav_only = Rc::new(RefCell::new(false));
    let meta_rc = Rc::new(modes_meta);

    ui.set_app_version(APP_VERSION.into());
    ui.set_whats_new_notes(APP_CHANGELOG.into());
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
            let active = c.active_mode.clone();
            save_mode_settings(&mut c, &active);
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
    let dpi_guard_installed = Rc::new(RefCell::new(false));
    let (pick_tx, pick_rx) = mpsc::channel::<(Rgb, ui_wiring::ColorApplyFn)>();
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
        let dgi = Rc::clone(&dpi_guard_installed);
        let wp_t = Rc::clone(&wave_phase);
        let cfg_t = Rc::clone(&ui_cfg);
        let commit_t = commit_cfg.clone();
        let preview_tick: Rc<dyn Fn()> = Rc::new(move || {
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
            if !*dgi.borrow() && platform::win_shell::install_dpi_drag_fix("LOQ RGB Controller") {
                *dgi.borrow_mut() = true;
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
                if w.get_live_status().as_str() != st.status_text {
                    w.set_live_status(st.status_text.clone().into());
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
        platform::win_shell::set_resize_tick(Rc::clone(&preview_tick));
        preview_timer.start(TimerMode::Repeated, Duration::from_millis(50), move || {
            preview_tick();
        });
    }

    ui_wiring::wire_ui_callbacks(
        &ui,
        &ui_cfg,
        &fav_only,
        &meta_rc,
        &wave_phase,
        &cmd_tx,
        &pick_tx,
        &timer_active_slot,
        &tray,
        commit_cfg,
    );

    ui.show()?;
    let _ = platform::win_shell::install_dpi_drag_fix("LOQ RGB Controller");
    ui_wiring::maybe_check_updates(ui.as_weak(), false);
    slint::run_event_loop_until_quit()?;

    drop(preview_timer);
    tray.shutdown();
    let _ = cmd_tx.send(AppCommand::Quit);
    let _ = engine_thread.join();
    Ok(())
}
