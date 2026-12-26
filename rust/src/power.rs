#![allow(dead_code)]
//! Power broadcast & sleep/wake gap helpers for automatic HID reconnection.

use std::time::Duration;

pub const WM_POWERBROADCAST: u32 = 0x0218;
pub const PBT_APMRESUMEAUTOMATIC: usize = 0x0012;
pub const PBT_APMRESUMESUSPEND: usize = 0x0007;
pub const SLEEP_GAP_THRESHOLD: Duration = Duration::from_secs(1);

pub fn is_resume_event(msg: u32, wparam: usize) -> bool {
    msg == WM_POWERBROADCAST && matches!(wparam, PBT_APMRESUMEAUTOMATIC | PBT_APMRESUMESUSPEND)
}

pub fn is_sleep_gap(frame_gap: Duration) -> bool {
    frame_gap > SLEEP_GAP_THRESHOLD
}
