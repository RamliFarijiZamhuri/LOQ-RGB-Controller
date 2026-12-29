//! Native Win32 color picker dialog and System Tray icon controller.

use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::mpsc::Sender;
use std::sync::{Arc, OnceLock};
use std::thread;

use windows::core::PCWSTR;
use windows::Win32::Foundation::{COLORREF, HWND, LPARAM, LRESULT, POINT, WPARAM};
use windows::Win32::Graphics::Gdi::{CreateBitmap, DeleteObject};
use windows::Win32::System::LibraryLoader::GetModuleHandleW;
use windows::Win32::UI::Controls::Dialogs::{ChooseColorW, CC_FULLOPEN, CC_RGBINIT, CHOOSECOLORW};
use windows::Win32::UI::Shell::{
    Shell_NotifyIconW, NIF_ICON, NIF_MESSAGE, NIF_TIP, NIM_ADD, NIM_DELETE, NOTIFYICONDATAW,
};
use windows::Win32::UI::WindowsAndMessaging::{
    AppendMenuW, CreateIconIndirect, CreatePopupMenu, CreateWindowExW, DefWindowProcW, DestroyIcon,
    DestroyMenu, GetCursorPos, GetMessageW, PostMessageW, RegisterClassW, SetForegroundWindow,
    TrackPopupMenu, ICONINFO, MF_POPUP, MF_SEPARATOR, MF_STRING, MSG, TPM_BOTTOMALIGN,
    TPM_LEFTALIGN, WM_APP, WM_COMMAND, WM_DESTROY, WM_LBUTTONUP, WM_RBUTTONUP, WNDCLASSW,
};

use crate::app_state::{AppCommand, PROFILE_IDS};
use crate::drivers::base::Rgb;

const WM_TRAY_ICON: u32 = WM_APP + 42;
const CMD_OPEN: usize = 1001;
const CMD_TOGGLE_OFF: usize = 1002;
const CMD_QUIT: usize = 1003;
const CMD_PROFILE_BASE: usize = 1100;
const CMD_MODE_BASE: usize = 1200;

static TRAY_CMD_TX: OnceLock<Sender<AppCommand>> = OnceLock::new();
static TRAY_MODE_IDS: OnceLock<Vec<(&'static str, &'static str)>> = OnceLock::new();
static PICKER_OPEN: AtomicBool = AtomicBool::new(false);
static CUSTOM_COLORS: OnceLock<std::sync::Mutex<[COLORREF; 16]>> = OnceLock::new();

use crate::platform::to_wide;

thread_local! {
    static RESIZE_TICK: std::cell::RefCell<Option<std::rc::Rc<dyn Fn()>>> = const { std::cell::RefCell::new(None) };
}

/// Register a UI-thread tick invoked during Windows' modal resize/move loop so live preview
/// animations keep running and layouts repaint smoothly while dragging window borders.
pub fn set_resize_tick(cb: std::rc::Rc<dyn Fn()>) {
    RESIZE_TICK.with(|slot| *slot.borrow_mut() = Some(cb));
}

/// Prevent `winit 0.30.13` runaway resizing when dragging across mixed-DPI monitors on Windows 11
/// (`rust-windowing/winit#4041` / PR `#4694`). Returns `true` once the subclass is installed
/// (or was already installed), so callers can retry after the event loop creates the HWND.
pub fn install_dpi_drag_fix(window_title: &str) -> bool {
    use std::cell::Cell;
    use windows::core::BOOL;
    use windows::Win32::Foundation::RECT;
    use windows::Win32::Graphics::Gdi::InvalidateRect;
    use windows::Win32::System::Threading::GetCurrentThreadId;
    use windows::Win32::UI::WindowsAndMessaging::{
        CallWindowProcW, EnumThreadWindows, GetWindowTextW, KillTimer, SetTimer, SetWindowLongPtrW,
        SetWindowPos, GWLP_WNDPROC, SWP_NOACTIVATE, SWP_NOZORDER, WM_DPICHANGED, WM_ENTERSIZEMOVE,
        WM_EXITSIZEMOVE, WM_SIZE, WM_TIMER, WNDPROC,
    };

    const TIMER_LIVE_RESIZE: usize = 0x4C4F_5101;

    thread_local! {
        static ORIG_WNDPROC: Cell<isize> = const { Cell::new(0) };
        static IN_SIZE_MOVE: Cell<bool> = const { Cell::new(false) };
        static IN_DPI_CHANGED: Cell<bool> = const { Cell::new(false) };
        static TARGET_TITLE: std::cell::RefCell<String> = const { std::cell::RefCell::new(String::new()) };
        static FOUND_HWND: Cell<isize> = const { Cell::new(0) };
    }

    unsafe extern "system" fn enum_cb(hwnd: HWND, _lparam: LPARAM) -> BOOL {
        let mut buf = [0u16; 256];
        let len = GetWindowTextW(hwnd, &mut buf);
        if len > 0 {
            let text = String::from_utf16_lossy(&buf[..len as usize]);
            let matches = TARGET_TITLE.with(|t| t.borrow().as_str() == text);
            if matches {
                FOUND_HWND.with(|slot| slot.set(hwnd.0 as isize));
                return BOOL(0);
            }
        }
        BOOL(1)
    }

    unsafe extern "system" fn dpi_wndproc(
        hwnd: HWND,
        msg: u32,
        wparam: WPARAM,
        lparam: LPARAM,
    ) -> LRESULT {
        let orig_ptr = ORIG_WNDPROC.with(|c| c.get());
        let orig: WNDPROC = if orig_ptr == 0 {
            None
        } else {
            Some(std::mem::transmute::<
                isize,
                unsafe extern "system" fn(HWND, u32, WPARAM, LPARAM) -> LRESULT,
            >(orig_ptr))
        };

        match msg {
            WM_ENTERSIZEMOVE => {
                IN_SIZE_MOVE.with(|c| c.set(true));
                let _ = SetTimer(Some(hwnd), TIMER_LIVE_RESIZE, 50, None);
            }
            WM_EXITSIZEMOVE => {
                IN_SIZE_MOVE.with(|c| c.set(false));
                let _ = KillTimer(Some(hwnd), TIMER_LIVE_RESIZE);
                let _ = InvalidateRect(Some(hwnd), None, false);
            }
            WM_SIZE if IN_SIZE_MOVE.with(|c| c.get()) => {
                let res = CallWindowProcW(orig, hwnd, msg, wparam, lparam);
                let _ = InvalidateRect(Some(hwnd), None, false);
                return res;
            }
            WM_TIMER if wparam.0 == TIMER_LIVE_RESIZE => {
                RESIZE_TICK.with(|slot| {
                    if let Ok(g) = slot.try_borrow() {
                        if let Some(cb) = g.as_ref() {
                            cb();
                        }
                    }
                });
                let _ = InvalidateRect(Some(hwnd), None, false);
                return LRESULT(0);
            }
            WM_DPICHANGED => {
                let dragging = IN_SIZE_MOVE.with(|c| c.get());
                if dragging {
                    if IN_DPI_CHANGED.with(|c| c.get()) {
                        return LRESULT(0);
                    }
                    let suggested = if lparam.0 != 0 {
                        Some(*(lparam.0 as *const RECT))
                    } else {
                        None
                    };
                    IN_DPI_CHANGED.with(|c| c.set(true));
                    let res = CallWindowProcW(orig, hwnd, msg, wparam, lparam);
                    if let Some(r) = suggested {
                        let _ = SetWindowPos(
                            hwnd,
                            None,
                            r.left,
                            r.top,
                            r.right - r.left,
                            r.bottom - r.top,
                            SWP_NOZORDER | SWP_NOACTIVATE,
                        );
                    }
                    IN_DPI_CHANGED.with(|c| c.set(false));
                    return res;
                }
            }
            _ => {}
        }

        CallWindowProcW(orig, hwnd, msg, wparam, lparam)
    }

    if ORIG_WNDPROC.with(|c| c.get()) != 0 {
        return true;
    }

    TARGET_TITLE.with(|t| *t.borrow_mut() = window_title.to_string());
    FOUND_HWND.with(|s| s.set(0));
    unsafe {
        let _ = EnumThreadWindows(GetCurrentThreadId(), Some(enum_cb), LPARAM(0));
        let raw = FOUND_HWND.with(|s| s.get());
        if raw == 0 {
            return false;
        }
        let hwnd = HWND(raw as *mut core::ffi::c_void);
        let prev = SetWindowLongPtrW(hwnd, GWLP_WNDPROC, dpi_wndproc as *const () as isize);
        if prev != 0 {
            ORIG_WNDPROC.with(|c| c.set(prev));
            tracing::info!("Installed Win32 mixed-DPI drag guard (hwnd=0x{raw:X}, winit#4041)");
            return true;
        }
    }
    false
}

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
                    let _ = tx.send(AppCommand::ToggleWindow);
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
