#![allow(dead_code)]
//! Global Win32 hotkeys (`RegisterHotKey` + `MOD_NOREPEAT`) on a dedicated zero-CPU message pump.
//! Shortcuts: Ctrl+Alt+Space (Cycle/Off), Ctrl+Alt+Up (Brightness+), Ctrl+Alt+Down (Brightness-).

use std::sync::mpsc::Sender;
use std::thread;

use windows::Win32::Foundation::HWND;
use windows::Win32::UI::Input::KeyboardAndMouse::{
    RegisterHotKey, UnregisterHotKey, HOT_KEY_MODIFIERS, MOD_ALT, MOD_CONTROL, MOD_NOREPEAT,
    VK_DOWN, VK_SPACE, VK_UP,
};
use windows::Win32::UI::WindowsAndMessaging::{
    GetMessageW, PeekMessageW, MSG, PM_NOREMOVE, WM_HOTKEY,
};

pub const HOTKEY_ID_CYCLE: i32 = 1;
pub const HOTKEY_ID_BRIGHTNESS_UP: i32 = 2;
pub const HOTKEY_ID_BRIGHTNESS_DOWN: i32 = 3;

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum HotkeyEvent {
    CycleMode,
    BrightnessUp,
    BrightnessDown,
}

pub fn spawn_hotkey_thread(tx: Sender<HotkeyEvent>) -> thread::JoinHandle<()> {
    thread::spawn(move || unsafe {
        let mut msg = MSG::default();
        let _ = PeekMessageW(&mut msg, None, 0, 0, PM_NOREMOVE);
        let mods: HOT_KEY_MODIFIERS = MOD_CONTROL | MOD_ALT | MOD_NOREPEAT;
        let _ = RegisterHotKey(
            Some(HWND::default()),
            HOTKEY_ID_CYCLE,
            mods,
            u32::from(VK_SPACE.0),
        );
        let _ = RegisterHotKey(
            Some(HWND::default()),
            HOTKEY_ID_BRIGHTNESS_UP,
            mods,
            u32::from(VK_UP.0),
        );
        let _ = RegisterHotKey(
            Some(HWND::default()),
            HOTKEY_ID_BRIGHTNESS_DOWN,
            mods,
            u32::from(VK_DOWN.0),
        );

        while GetMessageW(&mut msg, None, 0, 0).0 > 0 {
            if msg.message == WM_HOTKEY {
                let ev = match msg.wParam.0 as i32 {
                    HOTKEY_ID_CYCLE => Some(HotkeyEvent::CycleMode),
                    HOTKEY_ID_BRIGHTNESS_UP => Some(HotkeyEvent::BrightnessUp),
                    HOTKEY_ID_BRIGHTNESS_DOWN => Some(HotkeyEvent::BrightnessDown),
                    _ => None,
                };
                if let Some(e) = ev {
                    if tx.send(e).is_err() {
                        break;
                    }
                }
            }
        }

        let _ = UnregisterHotKey(Some(HWND::default()), HOTKEY_ID_CYCLE);
        let _ = UnregisterHotKey(Some(HWND::default()), HOTKEY_ID_BRIGHTNESS_UP);
        let _ = UnregisterHotKey(Some(HWND::default()), HOTKEY_ID_BRIGHTNESS_DOWN);
    })
}
