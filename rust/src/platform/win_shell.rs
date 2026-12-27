//! Native Win32 helpers: color picker dialog, Named Pipe IPC server, Raw Input + power listener, and System Tray icon.

use std::ffi::OsStr;
use std::os::windows::ffi::OsStrExt;
use std::sync::atomic::{AtomicBool, AtomicIsize, Ordering};
use std::sync::mpsc::Sender;
use std::sync::{Arc, OnceLock};
use std::thread;

use windows::core::PCWSTR;
use windows::Win32::Foundation::{COLORREF, HANDLE, HWND, LPARAM, LRESULT, POINT, WPARAM};
use windows::Win32::Graphics::Gdi::{CreateBitmap, DeleteObject};
use windows::Win32::Storage::FileSystem::{ReadFile, WriteFile, PIPE_ACCESS_DUPLEX};
use windows::Win32::System::LibraryLoader::GetModuleHandleW;
use windows::Win32::System::Pipes::{
    ConnectNamedPipe, CreateNamedPipeW, DisconnectNamedPipe, PIPE_READMODE_BYTE, PIPE_TYPE_BYTE,
    PIPE_WAIT,
};
use windows::Win32::UI::Controls::Dialogs::{ChooseColorW, CC_FULLOPEN, CC_RGBINIT, CHOOSECOLORW};
use windows::Win32::UI::Input::{
    GetRawInputData, RegisterRawInputDevices, HRAWINPUT, RAWINPUT, RAWINPUTDEVICE, RAWINPUTHEADER,
    RIDEV_INPUTSINK, RID_INPUT,
};
use windows::Win32::UI::Shell::{
    Shell_NotifyIconW, NIF_ICON, NIF_MESSAGE, NIF_TIP, NIM_ADD, NIM_DELETE, NOTIFYICONDATAW,
};
use windows::Win32::UI::WindowsAndMessaging::{
    AppendMenuW, CreateIconIndirect, CreatePopupMenu, CreateWindowExW, DefWindowProcW, DestroyIcon,
    DestroyMenu, GetCursorPos, GetMessageW, PostMessageW, RegisterClassW, SetForegroundWindow,
    TrackPopupMenu, TranslateMessage, CS_HREDRAW, CS_VREDRAW, HWND_MESSAGE, ICONINFO, MF_POPUP,
    MF_SEPARATOR, MF_STRING, MSG, TPM_BOTTOMALIGN, TPM_LEFTALIGN, WM_APP, WM_COMMAND, WM_DESTROY,
    WM_INPUT, WM_LBUTTONUP, WM_RBUTTONUP, WNDCLASSW,
};

use crate::app_state::{AppCommand, PROFILE_IDS};
use crate::drivers::base::Rgb;
use crate::platform::ipc::{parse_ipc_command, PIPE_NAME};
use crate::platform::power::is_resume_event;
use crate::platform::raw_input::{is_internal_keyboard_path, lookup_device_name, InternalKeyEvent};

const WM_TRAY_ICON: u32 = WM_APP + 42;
const CMD_OPEN: usize = 1001;
const CMD_TOGGLE_OFF: usize = 1002;
const CMD_QUIT: usize = 1003;
const CMD_PROFILE_BASE: usize = 1100;
const CMD_MODE_BASE: usize = 1200;

static RAW_KEY_TX: OnceLock<Sender<InternalKeyEvent>> = OnceLock::new();
static RAW_INPUT_HWND: AtomicIsize = AtomicIsize::new(0);
static RAW_DEVICE_CACHE: OnceLock<std::sync::Mutex<std::collections::HashMap<isize, bool>>> =
    OnceLock::new();
static RESUME_TX: OnceLock<Sender<()>> = OnceLock::new();
static TRAY_CMD_TX: OnceLock<Sender<AppCommand>> = OnceLock::new();
static TRAY_MODE_IDS: OnceLock<Vec<(&'static str, &'static str)>> = OnceLock::new();
static PICKER_OPEN: AtomicBool = AtomicBool::new(false);
static CUSTOM_COLORS: OnceLock<std::sync::Mutex<[COLORREF; 16]>> = OnceLock::new();

fn to_wide(s: &str) -> Vec<u16> {
    OsStr::new(s).encode_wide().chain(Some(0)).collect()
}

/// Non-blocking native Windows color picker dialog (`ChooseColorW`) on a worker thread,
/// keeping the Slint event loop and live preview animation responsive while picking colors.
pub fn pick_color_dialog_async(initial: Rgb, on_picked: impl FnOnce(Rgb) + Send + 'static) {
    if PICKER_OPEN
        .compare_exchange(false, true, Ordering::SeqCst, Ordering::SeqCst)
        .is_err()
    {
        return;
    }
    thread::spawn(move || {
        let colors =
            CUSTOM_COLORS.get_or_init(|| std::sync::Mutex::new([COLORREF(0x0026_282F); 16]));
        let mut local = colors
            .lock()
            .map(|g| *g)
            .unwrap_or([COLORREF(0x0026_282F); 16]);
        let init_ref = COLORREF(
            u32::from(initial.0) | (u32::from(initial.1) << 8) | (u32::from(initial.2) << 16),
        );
        let picked = unsafe {
            let mut cc = CHOOSECOLORW {
                lStructSize: std::mem::size_of::<CHOOSECOLORW>() as u32,
                rgbResult: init_ref,
                lpCustColors: local.as_mut_ptr(),
                Flags: CC_FULLOPEN | CC_RGBINIT,
                ..Default::default()
            };
            if ChooseColorW(&mut cc).as_bool() {
                let v = cc.rgbResult.0;
                Some((
                    (v & 0xFF) as u8,
                    ((v >> 8) & 0xFF) as u8,
                    ((v >> 16) & 0xFF) as u8,
                ))
            } else {
                None
            }
        };
        if let Ok(mut g) = colors.lock() {
            *g = local;
        }
        PICKER_OPEN.store(false, Ordering::SeqCst);
        if let Some(rgb) = picked {
            on_picked(rgb);
        }
    });
}

/// Single-instance Named Pipe server handling validated `SHOW`/`ON`/`OFF`/`TOGGLE`/`MODE:*`/`PROFILE:*`.
pub fn spawn_ipc_pipe_server(cmd_tx: Sender<AppCommand>) -> thread::JoinHandle<()> {
    thread::spawn(move || {
        let pipe_w = to_wide(PIPE_NAME);
        loop {
            let handle: HANDLE = unsafe {
                let h = CreateNamedPipeW(
                    PCWSTR(pipe_w.as_ptr()),
                    PIPE_ACCESS_DUPLEX,
                    PIPE_TYPE_BYTE | PIPE_READMODE_BYTE | PIPE_WAIT,
                    4,
                    256,
                    256,
                    0,
                    None,
                );
                if h.is_invalid() {
                    thread::sleep(std::time::Duration::from_millis(500));
                    continue;
                }
                h
            };

            let connected = unsafe { ConnectNamedPipe(handle, None).is_ok() };
            if connected {
                let mut buf = [0u8; 160];
                let mut read = 0u32;
                let ok_read =
                    unsafe { ReadFile(handle, Some(&mut buf), Some(&mut read), None).is_ok() };
                let reply = if ok_read && read > 0 {
                    let line = String::from_utf8_lossy(&buf[..read as usize]);
                    if let Some((verb, arg)) = parse_ipc_command(&line) {
                        let dispatched = match verb.as_str() {
                            "SHOW" => cmd_tx.send(AppCommand::ShowWindow).is_ok(),
                            "TOGGLE" => cmd_tx.send(AppCommand::ToggleOff).is_ok(),
                            "OFF" => cmd_tx.send(AppCommand::SelectProfile("off".into())).is_ok(),
                            "ON" => cmd_tx.send(AppCommand::TurnOn).is_ok(),
                            "MODE" => cmd_tx.send(AppCommand::SelectMode(arg)).is_ok(),
                            "PROFILE" => cmd_tx.send(AppCommand::SelectProfile(arg)).is_ok(),
                            _ => false,
                        };
                        if dispatched {
                            "OK\n"
                        } else {
                            "ERR\n"
                        }
                    } else {
                        "ERR\n"
                    }
                } else {
                    "ERR\n"
                };
                let mut written = 0u32;
                let _ =
                    unsafe { WriteFile(handle, Some(reply.as_bytes()), Some(&mut written), None) };
            }
            unsafe {
                let _ = DisconnectNamedPipe(handle);
                let _ = windows::Win32::Foundation::CloseHandle(handle);
            }
        }
    })
}

unsafe extern "system" fn raw_input_wnd_proc(
    hwnd: HWND,
    msg: u32,
    wparam: WPARAM,
    lparam: LPARAM,
) -> LRESULT {
    if is_resume_event(msg, wparam.0) {
        if let Some(tx) = RESUME_TX.get() {
            let _ = tx.send(());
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
        dwFlags: RIDEV_INPUTSINK,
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

/// Create a tiny 16x16 4-zone LOQ RGB icon in memory (no `.ico` file required).
unsafe fn create_loq_tray_icon() -> Option<windows::Win32::UI::WindowsAndMessaging::HICON> {
    let mut pixels = [0u32; 16 * 16]; // BGRA
    let zone_colors: [u32; 4] = [0xFF00_D4FF, 0xFF00_96FF, 0xFF82_50FF, 0xFFFF_28B4];
    for y in 0..16usize {
        for x in 0..16usize {
            let in_pad = (1..15).contains(&x) && (3..13).contains(&y);
            if in_pad {
                if (5..11).contains(&y) && (2..14).contains(&x) {
                    let z = ((x - 2) / 3).min(3);
                    pixels[y * 16 + x] = zone_colors[z];
                } else {
                    pixels[y * 16 + x] = 0xFF1F_2126;
                }
            } else {
                pixels[y * 16 + x] = 0x0000_0000;
            }
        }
    }
    let mask = [0u8; 32]; // 16x16 1bpp
    let hbm_color = CreateBitmap(16, 16, 1, 32, Some(pixels.as_ptr().cast()));
    let hbm_mask = CreateBitmap(16, 16, 1, 1, Some(mask.as_ptr().cast()));
    let info = ICONINFO {
        fIcon: true.into(),
        xHotspot: 0,
        yHotspot: 0,
        hbmMask: hbm_mask,
        hbmColor: hbm_color,
    };
    let hicon = CreateIconIndirect(&info).ok();
    let _ = DeleteObject(hbm_color.into());
    let _ = DeleteObject(hbm_mask.into());
    hicon
}

unsafe fn show_tray_menu(hwnd: HWND) {
    let Ok(menu) = CreatePopupMenu() else {
        return;
    };
    let open_w = to_wide("Open LOQ RGB");
    let toggle_w = to_wide("Turn On / Off");
    let quit_w = to_wide("Quit");
    let _ = AppendMenuW(menu, MF_STRING, CMD_OPEN, PCWSTR(open_w.as_ptr()));
    let _ = AppendMenuW(menu, MF_STRING, CMD_TOGGLE_OFF, PCWSTR(toggle_w.as_ptr()));
    let _ = AppendMenuW(menu, MF_SEPARATOR, 0, None);

    for (idx, _pid) in PROFILE_IDS.iter().enumerate() {
        let label = to_wide(&format!("Profile {}", idx + 1));
        let _ = AppendMenuW(
            menu,
            MF_STRING,
            CMD_PROFILE_BASE + idx,
            PCWSTR(label.as_ptr()),
        );
    }

    if let Some(modes) = TRAY_MODE_IDS.get() {
        if let Ok(sub) = CreatePopupMenu() {
            for (idx, (_id, name)) in modes.iter().enumerate() {
                let mw = to_wide(name);
                let _ = AppendMenuW(sub, MF_STRING, CMD_MODE_BASE + idx, PCWSTR(mw.as_ptr()));
            }
            let modes_lbl = to_wide("Modes");
            let _ = AppendMenuW(menu, MF_POPUP, sub.0 as usize, PCWSTR(modes_lbl.as_ptr()));
        }
    }

    let _ = AppendMenuW(menu, MF_SEPARATOR, 0, None);
    let _ = AppendMenuW(menu, MF_STRING, CMD_QUIT, PCWSTR(quit_w.as_ptr()));

    let mut pt = POINT::default();
    let _ = GetCursorPos(&mut pt);
    let _ = SetForegroundWindow(hwnd);
    let _ = TrackPopupMenu(
        menu,
        TPM_LEFTALIGN | TPM_BOTTOMALIGN,
        pt.x,
        pt.y,
        None,
        hwnd,
        None,
    );
    let _ = DestroyMenu(menu);
}

unsafe extern "system" fn tray_wnd_proc(
    hwnd: HWND,
    msg: u32,
    wparam: WPARAM,
    lparam: LPARAM,
) -> LRESULT {
    match msg {
        WM_TRAY_ICON => {
            let ev = (lparam.0 as u32) & 0xFFFF;
            if ev == WM_LBUTTONUP {
                if let Some(tx) = TRAY_CMD_TX.get() {
                    let _ = tx.send(AppCommand::ShowWindow);
                }
            } else if ev == WM_RBUTTONUP {
                show_tray_menu(hwnd);
            }
            LRESULT(0)
        }
        WM_COMMAND => {
            let id = wparam.0 & 0xFFFF;
            if let Some(tx) = TRAY_CMD_TX.get() {
                match id {
                    CMD_OPEN => {
                        let _ = tx.send(AppCommand::ShowWindow);
                    }
                    CMD_TOGGLE_OFF => {
                        let _ = tx.send(AppCommand::ToggleOff);
                    }
                    CMD_QUIT => {
                        let _ = tx.send(AppCommand::Quit);
                    }
                    x if (CMD_PROFILE_BASE..CMD_PROFILE_BASE + PROFILE_IDS.len()).contains(&x) => {
                        let pid = PROFILE_IDS[x - CMD_PROFILE_BASE];
                        let _ = tx.send(AppCommand::SelectProfile(pid.to_string()));
                    }
                    x if x >= CMD_MODE_BASE => {
                        if let Some(modes) = TRAY_MODE_IDS.get() {
                            if let Some((mid, _)) = modes.get(x - CMD_MODE_BASE) {
                                let _ = tx.send(AppCommand::SelectMode((*mid).to_string()));
                            }
                        }
                    }
                    _ => {}
                }
            }
            LRESULT(0)
        }
        WM_DESTROY => LRESULT(0),
        _ => DefWindowProcW(hwnd, msg, wparam, lparam),
    }
}

/// Handle to dynamically show/hide the Windows system tray icon.
pub struct TrayController {
    visible: Arc<AtomicBool>,
    hwnd: Arc<std::sync::Mutex<Option<isize>>>,
}

impl TrayController {
    pub fn spawn(
        initial_visible: bool,
        modes: Vec<(&'static str, &'static str)>,
        cmd_tx: Sender<AppCommand>,
    ) -> Self {
        let _ = TRAY_CMD_TX.set(cmd_tx);
        let _ = TRAY_MODE_IDS.set(modes);
        let visible = Arc::new(AtomicBool::new(initial_visible));
        let hwnd_slot = Arc::new(std::sync::Mutex::new(None));
        let vis_bg = Arc::clone(&visible);
        let hwnd_bg = Arc::clone(&hwnd_slot);

        thread::spawn(move || unsafe {
            let hinst = GetModuleHandleW(None).unwrap_or_default();
            let class_name = to_wide("LOQ_RGB_TrayHost_v1");
            let wc = WNDCLASSW {
                lpfnWndProc: Some(tray_wnd_proc),
                hInstance: hinst.into(),
                lpszClassName: PCWSTR(class_name.as_ptr()),
                ..Default::default()
            };
            RegisterClassW(&wc);

            let Ok(hwnd) = CreateWindowExW(
                Default::default(),
                PCWSTR(class_name.as_ptr()),
                PCWSTR(class_name.as_ptr()),
                Default::default(),
                0,
                0,
                0,
                0,
                None,
                None,
                Some(hinst.into()),
                None,
            ) else {
                return;
            };
            if let Ok(mut g) = hwnd_bg.lock() {
                *g = Some(hwnd.0 as isize);
            }

            let hicon = create_loq_tray_icon();
            let mut added = false;

            let make_nid = || {
                let mut nid = NOTIFYICONDATAW {
                    cbSize: std::mem::size_of::<NOTIFYICONDATAW>() as u32,
                    hWnd: hwnd,
                    uID: 1,
                    uFlags: NIF_ICON | NIF_MESSAGE | NIF_TIP,
                    uCallbackMessage: WM_TRAY_ICON,
                    hIcon: hicon.unwrap_or_default(),
                    ..Default::default()
                };
                let tip = to_wide("LOQ RGB Controller");
                let len = tip.len().min(nid.szTip.len());
                nid.szTip[..len].copy_from_slice(&tip[..len]);
                nid
            };

            if vis_bg.load(Ordering::Relaxed) {
                let nid = make_nid();
                added = Shell_NotifyIconW(NIM_ADD, &nid).as_bool();
            }

            let mut msg = MSG::default();
            while GetMessageW(&mut msg, None, 0, 0).0 > 0 {
                if msg.message == WM_APP + 100 {
                    let want = vis_bg.load(Ordering::Relaxed);
                    let nid = make_nid();
                    if want && !added {
                        added = Shell_NotifyIconW(NIM_ADD, &nid).as_bool();
                    } else if !want && added {
                        let _ = Shell_NotifyIconW(NIM_DELETE, &nid);
                        added = false;
                    }
                    continue;
                }
                if msg.message == WM_APP + 101 {
                    if added {
                        let nid = make_nid();
                        let _ = Shell_NotifyIconW(NIM_DELETE, &nid);
                    }
                    break;
                }
                let _ = windows::Win32::UI::WindowsAndMessaging::DispatchMessageW(&msg);
            }

            if let Some(ic) = hicon {
                let _ = DestroyIcon(ic);
            }
        });

        Self {
            visible,
            hwnd: hwnd_slot,
        }
    }

    pub fn set_visible(&self, show: bool) {
        self.visible.store(show, Ordering::Relaxed);
        if let Ok(g) = self.hwnd.lock() {
            if let Some(raw) = *g {
                unsafe {
                    let _ = PostMessageW(
                        Some(HWND(raw as *mut core::ffi::c_void)),
                        WM_APP + 100,
                        WPARAM(0),
                        LPARAM(0),
                    );
                }
            }
        }
    }

    pub fn shutdown(&self) {
        if let Ok(g) = self.hwnd.lock() {
            if let Some(raw) = *g {
                unsafe {
                    let _ = PostMessageW(
                        Some(HWND(raw as *mut core::ffi::c_void)),
                        WM_APP + 101,
                        WPARAM(0),
                        LPARAM(0),
                    );
                }
            }
        }
    }
}
