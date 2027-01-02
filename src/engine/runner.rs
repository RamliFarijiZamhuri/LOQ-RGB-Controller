//! Background RGB rendering & hardware pacing thread (adaptive sleep, sleep/wake & hot-plug reconnect).

use std::sync::mpsc::{Receiver, RecvTimeoutError};
use std::sync::{Arc, Mutex};
use std::thread;
use std::time::{Duration, Instant};

use crate::app_state::{
    apply_profile, extract_mode_settings, mode_sort_order, save_mode_settings,
    switch_mode_with_settings, AppCommand, SharedStatus,
};
use crate::config::{default_config_path, AppConfig};
use crate::drivers::transport::HidApiTransport;
use crate::drivers::DriverManager;
use crate::engine::palettes::get_palette;
use crate::engine::RgbEngine;
use crate::modes::{all_modes, RgbMode};
use crate::platform::power::is_sleep_gap;
use crate::platform::raw_input::InternalKeyEvent;

struct EngineState {
    cfg: AppConfig,
    cfg_path: std::path::PathBuf,
    manager: DriverManager<HidApiTransport>,
    engine: RgbEngine,
    modes: Vec<Box<dyn RgbMode>>,
    active_idx: Option<usize>,
    is_off: bool,
    gui_visible: bool,
    need_static_send: bool,
    shared: Arc<Mutex<SharedStatus>>,
    on_show_gui: Arc<dyn Fn() + Send + Sync>,
    on_toggle_gui: Arc<dyn Fn() + Send + Sync>,
    on_quit_gui: Arc<dyn Fn() + Send + Sync>,
    on_config_sync: Arc<dyn Fn(AppConfig) + Send + Sync>,
}

impl EngineState {
    fn find_mode_idx(&self, id: &str) -> Option<usize> {
        self.modes.iter().position(|m| m.id() == id)
    }

    fn update_device_status(&self) {
        let (label, conn, err) = if self.manager.is_connected() {
            (self.manager.kind().label().to_string(), true, String::new())
        } else {
            (
                "No device".to_string(),
                false,
                self.manager.last_error().unwrap_or_default().to_string(),
            )
        };
        if let Ok(mut guard) = self.shared.lock() {
            guard.device_label = label;
            guard.device_error = err;
            guard.connected = conn;
        }
    }

    fn sync_shared_meta(&self) {
        if let Ok(mut guard) = self.shared.lock() {
            guard.active_mode = self.cfg.active_mode.clone();
            guard.active_profile = self.cfg.active_profile.clone();
            guard.brightness = self.cfg.brightness;
            guard.is_off = self.is_off;
        }
    }

    fn apply_new_cfg(&mut self, mut new_cfg: AppConfig) {
        let prev_mode = self.cfg.active_mode.clone();
        let prev_off = self.is_off;
        new_cfg.sanitize();
        self.cfg = new_cfg;
        self.engine.brightness_level = self.cfg.brightness;
        self.engine.speed_level = self.cfg.speed;
        self.engine.smoothness_percent = self.cfg.smoothness;
        self.engine.palette_name = self.cfg.palette.clone();
        let settings = extract_mode_settings(&self.cfg);
        for m in &mut self.modes {
            m.configure(&settings);
        }
        self.is_off = self.cfg.active_mode == "off" || self.cfg.active_profile == "off";
        let new_idx = self.find_mode_idx(&self.cfg.active_mode);
        if self.is_off {
            if !prev_off {
                if let Some(i) = self.active_idx {
                    self.modes[i].on_deactivate();
                }
                if self.manager.is_connected() {
                    let _ = self.manager.turn_off();
                }
                self.engine.reset_cache();
                if let Ok(mut guard) = self.shared.lock() {
                    guard.preview_24 = [(0, 0, 0); 24];
                    guard.status_text.clear();
                }
            }
        } else {
            if prev_mode != self.cfg.active_mode || prev_off {
                if !prev_off {
                    if let Some(i) = self.active_idx {
                        self.modes[i].on_deactivate();
                    }
                }
                if let Some(i) = new_idx {
                    self.modes[i].on_activate();
                }
                self.engine.reset_cache();
            }
            self.active_idx = new_idx.or(self.active_idx);
            self.need_static_send = true;
        }
        self.sync_shared_meta();
    }

    fn persist_and_apply(&mut self, next: AppConfig) {
        let _ = next.save_to(&self.cfg_path);
        (self.on_config_sync)(next.clone());
        self.apply_new_cfg(next);
    }

    fn handle_cmd(&mut self, cmd: AppCommand) -> bool {
        match cmd {
            AppCommand::ApplyConfig(new_cfg) => self.apply_new_cfg(*new_cfg),
            AppCommand::SetGuiVisible(v) => self.gui_visible = v,
            AppCommand::Reconnect => {
                if !self.manager.is_connected() {
                    let _ = self.manager.connect_force();
                    self.update_device_status();
                    self.engine.reset_cache();
                    self.need_static_send = true;
                }
            }
            AppCommand::TurnOn => {
                if self.is_off {
                    let mut next = self.cfg.clone();
                    let last = next.last_active_profile.clone();
                    apply_profile(&mut next, &last);
                    self.persist_and_apply(next);
                }
            }
            AppCommand::ToggleOff => {
                let mut next = self.cfg.clone();
                if self.is_off {
                    let last = next.last_active_profile.clone();
                    apply_profile(&mut next, &last);
                } else {
                    next.active_profile = "off".to_string();
                    next.active_mode = "off".to_string();
                }
                self.persist_and_apply(next);
            }
            AppCommand::CycleMode => {
                // Match Python _on_hotkey_cycle_mode():
                // - Sorted grid order (mode_sort_order)
                // - >= 2 favorites -> cycle Favorites -> Off -> first Favorite
                // - < 2 favorites  -> cycle all modes -> Off -> first mode
                let mut next = self.cfg.clone();
                let all_ids: Vec<&'static str> = self.modes.iter().map(|m| m.id()).collect();
                let fav_ids: Vec<&'static str> = all_ids
                    .iter()
                    .copied()
                    .filter(|id| next.favorite_modes.iter().any(|f| f == id))
                    .collect();
                let cycle_ids = if fav_ids.len() >= 2 { fav_ids } else { all_ids };
                if let Some(&first_id) = cycle_ids.first() {
                    if self.is_off {
                        switch_mode_with_settings(&mut next, first_id);
                    } else if let Some(pos) =
                        cycle_ids.iter().position(|&id| id == self.cfg.active_mode)
                    {
                        if pos + 1 < cycle_ids.len() {
                            switch_mode_with_settings(&mut next, cycle_ids[pos + 1]);
                        } else {
                            next.active_profile = "off".to_string();
                            next.active_mode = "off".to_string();
                        }
                    } else {
                        switch_mode_with_settings(&mut next, first_id);
                    }
                    self.persist_and_apply(next);
                }
            }
            AppCommand::SelectMode(id) => {
                if self.modes.iter().any(|m| m.id() == id) {
                    let mut next = self.cfg.clone();
                    switch_mode_with_settings(&mut next, &id);
                    self.persist_and_apply(next);
                }
            }
            AppCommand::SelectProfile(prof) => {
                let mut next = self.cfg.clone();
                if prof == "off" {
                    next.active_profile = "off".to_string();
                    next.active_mode = "off".to_string();
                } else {
                    apply_profile(&mut next, &prof);
                }
                self.persist_and_apply(next);
            }
            AppCommand::StepBrightness(delta) => {
                let mut next = self.cfg.clone();
                next.brightness = (next.brightness + delta).clamp(1, 4);
                let active = next.active_mode.clone();
                save_mode_settings(&mut next, &active);
                self.persist_and_apply(next);
            }
            AppCommand::ShowWindow => (self.on_show_gui)(),
            AppCommand::ToggleWindow => (self.on_toggle_gui)(),
            AppCommand::Quit => {
                (self.on_quit_gui)();
                return true;
            }
        }
        false
    }
}

#[allow(clippy::too_many_arguments)]
pub fn spawn_engine_thread(
    initial_cfg: AppConfig,
    cmd_rx: Receiver<AppCommand>,
    key_rx: Receiver<InternalKeyEvent>,
    resume_rx: Receiver<()>,
    shared: Arc<Mutex<SharedStatus>>,
    on_show_gui: Arc<dyn Fn() + Send + Sync>,
    on_toggle_gui: Arc<dyn Fn() + Send + Sync>,
    on_quit_gui: Arc<dyn Fn() + Send + Sync>,
    on_config_sync: Arc<dyn Fn(AppConfig) + Send + Sync>,
) -> thread::JoinHandle<()> {
    thread::spawn(move || {
        let mut engine = RgbEngine {
            brightness_level: initial_cfg.brightness,
            speed_level: initial_cfg.speed,
            smoothness_percent: initial_cfg.smoothness,
            palette_name: initial_cfg.palette.clone(),
            ..Default::default()
        };
        let mut modes = all_modes();
        modes.sort_by_key(|m| mode_sort_order(m.id()));
        let settings = extract_mode_settings(&initial_cfg);
        for m in &mut modes {
            m.configure(&settings);
        }
        let active_idx = modes
            .iter()
            .position(|m| m.id() == initial_cfg.active_mode)
            .or_else(|| modes.iter().position(|m| m.id() == "smooth_wave"));
        let is_off = initial_cfg.active_mode == "off" || initial_cfg.active_profile == "off";
        engine.reset_cache();

        let mut st = EngineState {
            cfg: initial_cfg,
            cfg_path: default_config_path(),
            manager: DriverManager::new(HidApiTransport::new()),
            engine,
            modes,
            active_idx,
            is_off,
            gui_visible: false,
            need_static_send: true,
            shared,
            on_show_gui,
            on_toggle_gui,
            on_quit_gui,
            on_config_sync,
        };

        let _ = st.manager.connect_force();
        st.update_device_status();
        if !st.is_off {
            if let Some(idx) = st.active_idx {
                st.modes[idx].on_activate();
            }
        } else if st.manager.is_connected() {
            let _ = st.manager.turn_off();
        }
        st.sync_shared_meta();

        let mut last_tick = Instant::now();
        let mut last_reconnect_try = Instant::now() - Duration::from_secs(10);
        let mut held_ctrl: Option<Instant> = None;
        let mut held_alt: Option<Instant> = None;
        let mod_timeout = Duration::from_millis(2500);

        loop {
            let is_animated = !st.is_off
                && st
                    .active_idx
                    .and_then(|i| st.modes.get(i))
                    .is_some_and(|m| m.is_animated());

            let wait = if !is_animated && !st.need_static_send {
                Duration::from_millis(250)
            } else {
                let fps = st.cfg.fps.clamp(15, 60) as f32;
                Duration::from_secs_f32((1.0 / fps).clamp(0.014, 0.08))
            };

            let first_cmd = match cmd_rx.recv_timeout(wait) {
                Ok(c) => Some(c),
                Err(RecvTimeoutError::Timeout) => None,
                Err(RecvTimeoutError::Disconnected) => break,
            };

            let mut quit = false;
            if let Some(c) = first_cmd {
                quit |= st.handle_cmd(c);
            }
            while let Ok(c) = cmd_rx.try_recv() {
                quit |= st.handle_cmd(c);
            }
            if quit {
                break;
            }

            let now = Instant::now();
            let raw_dt = now.duration_since(last_tick);
            last_tick = now;
            let mut resumed = is_sleep_gap(raw_dt);
            while resume_rx.try_recv().is_ok() {
                resumed = true;
            }
            if resumed {
                tracing::info!("Sleep/wake detected; reconnecting HID device");
                let _ = st.manager.connect_force();
                st.update_device_status();
                st.engine.reset_cache();
                st.need_static_send = true;
            }

            let palette = get_palette(&st.cfg.palette);
            while let Ok(ev) = key_rx.try_recv() {
                if matches!(ev.vk, 0x11 | 0xA2 | 0xA3) {
                    held_ctrl = ev.is_down.then_some(now);
                } else if matches!(ev.vk, 0x12 | 0xA4 | 0xA5) {
                    held_alt = ev.is_down.then_some(now);
                }
                let ctrl_held = held_ctrl.is_some_and(|t| now.duration_since(t) < mod_timeout);
                let alt_held = held_alt.is_some_and(|t| now.duration_since(t) < mod_timeout);
                if ev.is_down && ctrl_held && alt_held {
                    continue;
                }
                if !st.is_off {
                    if let Some(i) = st.active_idx {
                        st.modes[i].on_raw_key(ev.vk, ev.make_code, ev.is_e0, ev.is_down, palette);
                        st.need_static_send = true;
                    }
                }
            }

            if st.is_off {
                continue;
            }

            if !st.manager.is_connected() && last_reconnect_try.elapsed() >= Duration::from_secs(3)
            {
                last_reconnect_try = Instant::now();
                if st.manager.connect() {
                    tracing::info!("Hot-plug reconnected: {}", st.manager.kind().label());
                    st.engine.reset_cache();
                    st.need_static_send = true;
                }
                st.update_device_status();
            }

            if !is_animated && !st.need_static_send {
                continue;
            }

            let dt = raw_dt.as_secs_f32().clamp(0.005, 0.08);
            if let Some(i) = st.active_idx {
                let (frame_24, should_send) = st.engine.step(st.modes[i].as_mut(), dt);
                if st.gui_visible {
                    if let Ok(mut guard) = st.shared.lock() {
                        guard.preview_24 = frame_24;
                        guard.status_text = st.modes[i].status_text().unwrap_or_default();
                    }
                }
                if (should_send || st.need_static_send)
                    && st.manager.is_connected()
                    && !st.manager.send_frame_24(
                        &frame_24,
                        st.engine.brightness_level,
                        !is_animated
                            || st.need_static_send
                            || frame_24.iter().all(|&c| c == (0, 0, 0)),
                    )
                {
                    tracing::warn!("HID write failed; will reconnect");
                    st.update_device_status();
                }
                st.need_static_send = false;
            }
        }

        if let Some(i) = st.active_idx {
            st.modes[i].on_deactivate();
        }
        if st.cfg.turn_off_on_exit && st.manager.is_connected() {
            let _ = st.manager.turn_off();
        }
        st.manager.disconnect();
    })
}
