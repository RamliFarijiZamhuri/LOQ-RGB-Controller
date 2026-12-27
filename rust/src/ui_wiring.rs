//! Slint GUI callback wiring (profiles, modes, sliders, contextual pickers, toggles, window controls).

use std::cell::{Cell, RefCell};
use std::rc::Rc;
use std::sync::mpsc::Sender;
use std::sync::{Arc, Mutex};
use std::time::{Duration, Instant};

use slint::{ComponentHandle, Timer};

use crate::app_state::{
    apply_profile, extra_bool, find_preset, get_accent_color, get_dual_right_color,
    get_zone_colors, set_accent_color, set_accent_use_palette, set_dual_right_color,
    set_extra_bool, set_extra_str, set_static_colors_rgb, set_zone_colors, static_colors_rgb,
    switch_mode_with_settings, AppCommand, APP_VERSION,
};
use crate::config::AppConfig;
use crate::drivers::base::Rgb;
use crate::platform::autostart::{apply_autostart, WindowsAutostartOps};
use crate::platform::win_shell::{pick_color_dialog_async, TrayController};
use crate::updater::{
    check_latest_github_release, download_and_verify_installer, launch_installer_silent,
    open_release_url, UpdateInfo,
};
use crate::{build_wave_commands, sync_ui_from_config, MainWindow};

pub type ColorApplyFn = Box<dyn FnOnce(&mut AppConfig, Rgb) + Send + 'static>;

const UPDATE_RECHECK_COOLDOWN: Duration = Duration::from_secs(7200);

thread_local! {
    static PENDING_UPDATE: RefCell<Option<UpdateInfo>> = const { RefCell::new(None) };
    static LAST_UPDATE_OK: Cell<Option<Instant>> = const { Cell::new(None) };
    static UPDATE_CHECKING: Cell<bool> = const { Cell::new(false) };
}

/// Trigger a background GitHub release check (silent when `manual == false`, 2h cooldown after success).
pub(crate) fn maybe_check_updates(ui_weak: slint::Weak<MainWindow>, manual: bool) {
    if UPDATE_CHECKING.with(Cell::get) || PENDING_UPDATE.with(|slot| slot.borrow().is_some()) {
        return;
    }
    if !manual
        && LAST_UPDATE_OK.with(|slot| {
            slot.get()
                .is_some_and(|t| t.elapsed() < UPDATE_RECHECK_COOLDOWN)
        })
    {
        return;
    }
    if manual {
        if let Some(u) = ui_weak.upgrade() {
            u.set_update_label("Checking...".into());
        }
    }
    UPDATE_CHECKING.with(|slot| slot.set(true));
    std::thread::spawn(move || {
        let res = check_latest_github_release(APP_VERSION);
        let _ = slint::invoke_from_event_loop(move || {
            UPDATE_CHECKING.with(|slot| slot.set(false));
            let Some(u) = ui_weak.upgrade() else { return };
            match res {
                Ok((tag, Some(info))) => {
                    LAST_UPDATE_OK.with(|slot| slot.set(Some(Instant::now())));
                    PENDING_UPDATE.with(|slot| *slot.borrow_mut() = Some(info));
                    u.set_update_ready(true);
                    u.set_update_label(format!("Update {tag}").into());
                }
                Ok((_tag, None)) => {
                    LAST_UPDATE_OK.with(|slot| slot.set(Some(Instant::now())));
                    PENDING_UPDATE.with(|slot| *slot.borrow_mut() = None);
                    u.set_update_ready(false);
                    if manual {
                        u.set_update_label("Up to date".into());
                    }
                }
                Err(err) => {
                    // Leave LAST_UPDATE_OK unset so the next restore retries when back online.
                    tracing::warn!("Update check failed: {err}");
                    PENDING_UPDATE.with(|slot| *slot.borrow_mut() = None);
                    u.set_update_ready(false);
                    if manual {
                        u.set_update_label("Offline".into());
                    }
                }
            }
        });
    });
}

#[allow(clippy::too_many_arguments)]
pub fn wire_ui_callbacks<F>(
    ui: &MainWindow,
    ui_cfg: Rc<RefCell<AppConfig>>,
    fav_only: Rc<RefCell<bool>>,
    meta_rc: Rc<Vec<(&'static str, &'static str)>>,
    wave_phase: Rc<RefCell<f32>>,
    cmd_tx: Sender<AppCommand>,
    pick_tx: Sender<(Rgb, ColorApplyFn)>,
    timer_active_slot: Arc<Mutex<bool>>,
    tray: Arc<TrayController>,
    commit_cfg: F,
) where
    F: Fn(AppConfig, bool) + Clone + 'static,
{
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
        let tx_quit = cmd_tx.clone();
        ui.on_check_update_clicked(move || {
            let Some(w) = ui_weak.upgrade() else { return };
            let lbl = w.get_update_label();
            let s = lbl.as_str();
            if s == "Checking..." || s.starts_with("Downloading") || s == "Installing..." {
                return;
            }
            // 2nd click when a verified update release is known: download with %, verify SHA-256, launch.
            let pending_opt = PENDING_UPDATE.with(|slot| slot.borrow().clone());
            if let Some(info) = pending_opt {
                if w.get_update_ready() {
                    w.set_update_label("Downloading 0%".into());
                    let weak_bg = ui_weak.clone();
                    let tx = tx_quit.clone();
                    let retry_tag = info.tag.clone();
                    let fallback_url = info.release_url.clone();
                    std::thread::spawn(move || {
                        let weak_prog = weak_bg.clone();
                        let res = download_and_verify_installer(&info, move |pct| {
                            let wp = weak_prog.clone();
                            let _ = slint::invoke_from_event_loop(move || {
                                if let Some(u) = wp.upgrade() {
                                    u.set_update_label(format!("Downloading {pct}%").into());
                                }
                            });
                        })
                        .and_then(|path| {
                            let wi = weak_bg.clone();
                            let _ = slint::invoke_from_event_loop(move || {
                                if let Some(u) = wi.upgrade() {
                                    u.set_update_label("Installing...".into());
                                }
                            });
                            launch_installer_silent(&path)
                        });
                        match res {
                            Ok(()) => {
                                let _ = tx.send(AppCommand::Quit);
                            }
                            Err(err) => {
                                tracing::error!("Auto-update failed: {err}");
                                open_release_url(&fallback_url);
                                let _ = slint::invoke_from_event_loop(move || {
                                    if let Some(u) = weak_bg.upgrade() {
                                        // Restore retryable Update label (matches Python _on_update_failed).
                                        u.set_update_ready(true);
                                        u.set_update_label(format!("Update {retry_tag}").into());
                                    }
                                });
                            }
                        }
                    });
                    return;
                }
            }
            maybe_check_updates(ui_weak.clone(), true);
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
            switch_mode_with_settings(&mut cfg, id.as_str());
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
}
