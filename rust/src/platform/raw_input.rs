//! Windows Raw Input internal keyboard filter (`\ACPI#` and `VID_048D` only).
//! External USB / Bluetooth keyboards and injected events (`hDevice == 0`) are ignored.

use std::sync::atomic::{AtomicIsize, Ordering};
use std::sync::mpsc::Sender;
use std::sync::OnceLock;
use std::thread;

use windows::core::PCWSTR;
use windows::Win32::Foundation::{HANDLE, HWND, LPARAM, LRESULT, WPARAM};
use windows::Win32::System::LibraryLoader::GetModuleHandleW;
use windows::Win32::UI::Input::{
    GetRawInputData, GetRawInputDeviceInfoW, RegisterRawInputDevices, HRAWINPUT, RAWINPUT,
    RAWINPUTDEVICE, RAWINPUTHEADER, RIDEV_DEVNOTIFY, RIDEV_INPUTSINK, RIDI_DEVICENAME, RID_INPUT,
};
use windows::Win32::UI::WindowsAndMessaging::{
    CreateWindowExW, DefWindowProcW, GetMessageW, RegisterClassW, TranslateMessage, CS_HREDRAW,
    CS_VREDRAW, GIDC_REMOVAL, HWND_MESSAGE, MSG, WM_INPUT, WM_INPUT_DEVICE_CHANGE, WNDCLASSW,
};

use crate::platform::power::is_resume_event;

static RAW_KEY_TX: OnceLock<Sender<InternalKeyEvent>> = OnceLock::new();
static RAW_INPUT_HWND: AtomicIsize = AtomicIsize::new(0);
static RAW_DEVICE_CACHE: OnceLock<std::sync::Mutex<std::collections::HashMap<isize, bool>>> =
    OnceLock::new();
static RESUME_TX: OnceLock<Sender<()>> = OnceLock::new();

use crate::platform::to_wide;

pub const INTERNAL_PATH_TOKENS: &[&str] = &["\\ACPI#", "VID_048D"];

pub fn is_internal_keyboard_path(device_path: &str) -> bool {
    if device_path.is_empty() {
        return false;
    }
    let upper = device_path.to_ascii_uppercase();
    INTERNAL_PATH_TOKENS.iter().any(|tok| upper.contains(tok))
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct InternalKeyEvent {
    pub vk: u16,
    pub make_code: u16,
    pub is_down: bool,
    pub is_e0: bool,
}

/// Resolve Raw Input device name for `hdevice` (returns `None` on injected/transient errors).
pub fn lookup_device_name(hdevice: HANDLE) -> Option<String> {
    if hdevice.is_invalid() || hdevice.0.is_null() {
        return None;
    }
    unsafe {
        let mut len = 0u32;
        if GetRawInputDeviceInfoW(Some(hdevice), RIDI_DEVICENAME, None, &mut len) == u32::MAX
            || len == 0
        {
            return None;
        }
        let mut buf = vec![0u16; len as usize + 1];
        let mut cap = buf.len() as u32;
        let got = GetRawInputDeviceInfoW(
            Some(hdevice),
            RIDI_DEVICENAME,
            Some(buf.as_mut_ptr().cast()),
            &mut cap,
        );
        if got == 0 || got == u32::MAX {
            return None;
        }
        let end = buf.iter().position(|&c| c == 0).unwrap_or(buf.len());
        Some(String::from_utf16_lossy(&buf[..end]))
    }
}

unsafe extern "system" fn raw_input_wnd_proc(
    hwnd: HWND,
    msg: u32,
    wparam: WPARAM,
    lparam: LPARAM,
) -> LRESULT {
    if is_resume_event(msg, wparam.0) {
        if let Some(cache) = RAW_DEVICE_CACHE.get() {
            if let Ok(mut m) = cache.lock() {
                m.clear();
            }
        }
        if let Some(tx) = RESUME_TX.get() {
            let _ = tx.send(());
        }
        return LRESULT(0);
    }
    if msg == WM_INPUT_DEVICE_CHANGE && wparam.0 as u32 == GIDC_REMOVAL {
        // Evict removed hDevice so Windows handle reuse cannot misclassify a new keyboard.
        if let Some(cache) = RAW_DEVICE_CACHE.get() {
            if let Ok(mut m) = cache.lock() {
                m.remove(&lparam.0);
            }
        }
        return LRESULT(0);
    }
    if msg == WM_INPUT {
        let mut raw = RAWINPUT::default();
        let mut size = std::mem::size_of::<RAWINPUT>() as u32;
        let header_size = std::mem::size_of::<RAWINPUTHEADER>() as u32;
        let hraw = HRAWINPUT(lparam.0 as *mut core::ffi::c_void);
        let got = GetRawInputData(
            hraw,
            RID_INPUT,
            Some((&mut raw as *mut RAWINPUT).cast()),
            &mut size,
            header_size,
        );
        if got != u32::MAX && got >= header_size && raw.header.dwType == 1 {
            // RIM_TYPEKEYBOARD == 1; ignore Windows 0x00/0xFF sentinel events.
            let kb = raw.data.keyboard;
            if kb.VKey != 0 && kb.VKey != 0xFF {
                let hdev = raw.header.hDevice;
                let key = hdev.0 as isize;
                let cache = RAW_DEVICE_CACHE
                    .get_or_init(|| std::sync::Mutex::new(std::collections::HashMap::new()));
                let cached = cache.lock().ok().and_then(|m| m.get(&key).copied());
                let is_internal = match cached {
                    Some(v) => v,
                    None => {
                        if let Some(path) = lookup_device_name(hdev) {
                            let internal = is_internal_keyboard_path(&path);
                            tracing::info!(
                                "RawInput keyboard detected [{}]: {}",
                                if internal {
                                    "INTERNAL"
                                } else {
                                    "EXTERNAL (ignored)"
                                },
                                path
                            );
                            if let Ok(mut m) = cache.lock() {
                                m.insert(key, internal);
                            }
                            internal
                        } else {
                            false
                        }
                    }
                };
                if is_internal {
                    let is_down = (kb.Flags & 0x01) == 0; // RI_KEY_BREAK == 0x01
                    let is_e0 = (kb.Flags & 0x02) != 0; // RI_KEY_E0 == 0x02
                    if let Some(tx) = RAW_KEY_TX.get() {
                        let _ = tx.send(InternalKeyEvent {
                            vk: kb.VKey,
                            make_code: kb.MakeCode,
                            is_down,
                            is_e0,
                        });
                    }
                }
            }
        }
        return LRESULT(0);
    }
    DefWindowProcW(hwnd, msg, wparam, lparam)
}

/// Re-claim process-wide Raw Input keyboard sink after `winit` creates its EventLoop
/// (winit calls `RegisterRawInputDevices` for usage 0x01/0x06 in `EventLoop::new`, overwriting ours).
pub fn reregister_raw_input_keyboard() {
    let raw = RAW_INPUT_HWND.load(Ordering::SeqCst);
    if raw == 0 {
        return;
    }
    let hwnd = HWND(raw as *mut core::ffi::c_void);
    let rid = [RAWINPUTDEVICE {
        usUsagePage: 0x01,
        usUsage: 0x06,
        dwFlags: RIDEV_INPUTSINK | RIDEV_DEVNOTIFY,
        hwndTarget: hwnd,
    }];
    unsafe {
        match RegisterRawInputDevices(&rid, std::mem::size_of::<RAWINPUTDEVICE>() as u32) {
            Ok(()) => tracing::info!("RawInput keyboard sink re-registered after winit init"),
            Err(err) => tracing::error!("RawInput re-register failed: {err}"),
        }
    }
}

/// Hidden message-only window hosting both Raw Input (internal keyboard only) & `WM_POWERBROADCAST`.
pub fn spawn_raw_input_power_thread(
    key_tx: Sender<InternalKeyEvent>,
    resume_tx: Sender<()>,
) -> thread::JoinHandle<()> {
    let _ = RAW_KEY_TX.set(key_tx);
    let _ = RESUME_TX.set(resume_tx);

    thread::spawn(move || unsafe {
        let hinst = GetModuleHandleW(None).unwrap_or_default();
        let class_name = to_wide("LOQ_RGB_RawInputHost_v1");
        let wc = WNDCLASSW {
            style: CS_HREDRAW | CS_VREDRAW,
            lpfnWndProc: Some(raw_input_wnd_proc),
            hInstance: hinst.into(),
            lpszClassName: PCWSTR(class_name.as_ptr()),
            ..Default::default()
        };
        let atom = RegisterClassW(&wc);
        if atom == 0 {
            tracing::error!("RawInput RegisterClassW failed");
        }

        let hwnd = match CreateWindowExW(
            Default::default(),
            PCWSTR(class_name.as_ptr()),
            PCWSTR(class_name.as_ptr()),
            Default::default(),
            0,
            0,
            0,
            0,
            Some(HWND_MESSAGE),
            None,
            Some(hinst.into()),
            None,
        ) {
            Ok(h) => h,
            Err(err) => {
                tracing::error!("RawInput CreateWindowExW failed: {err}");
                return;
            }
        };

        RAW_INPUT_HWND.store(hwnd.0 as isize, Ordering::SeqCst);
        let rid = [RAWINPUTDEVICE {
            usUsagePage: 0x01,
            usUsage: 0x06,
            dwFlags: RIDEV_INPUTSINK,
            hwndTarget: hwnd,
        }];
        if let Err(err) =
            RegisterRawInputDevices(&rid, std::mem::size_of::<RAWINPUTDEVICE>() as u32)
        {
            tracing::error!("RegisterRawInputDevices failed: {err}");
            return;
        }
        tracing::info!("RawInput internal keyboard listener active");

        let mut msg = MSG::default();
        while GetMessageW(&mut msg, None, 0, 0).0 > 0 {
            let _ = TranslateMessage(&msg);
            let _ = windows::Win32::UI::WindowsAndMessaging::DispatchMessageW(&msg);
        }
    })
}
