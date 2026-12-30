//! Lightweight Windows CPU & RAM reader via Win32 (`GetSystemTimes` + `GlobalMemoryStatusEx`).
//! Zero external crate dependency (keeps binary slim for `< 5 MB` installer target).

use windows::Win32::Foundation::FILETIME;
use windows::Win32::System::SystemInformation::{GlobalMemoryStatusEx, MEMORYSTATUSEX};
use windows::Win32::System::Threading::GetSystemTimes;

#[derive(Debug, Clone, Copy, Default)]
pub struct SysMetrics {
    pub cpu_percent: f32,
    pub ram_percent: f32,
}

fn ft_to_u64(ft: FILETIME) -> u64 {
    (u64::from(ft.dwHighDateTime) << 32) | u64::from(ft.dwLowDateTime)
}

#[derive(Default)]
pub struct SysMonitor {
    prev_idle: u64,
    prev_total: u64,
    primed: bool,
}

impl SysMonitor {
    pub fn sample(&mut self) -> SysMetrics {
        let mut ram_percent = 0.0_f32;
        let mut mem = MEMORYSTATUSEX {
            dwLength: std::mem::size_of::<MEMORYSTATUSEX>() as u32,
            ..Default::default()
        };
        unsafe {
            if GlobalMemoryStatusEx(&mut mem).is_ok() {
                ram_percent = (mem.dwMemoryLoad as f32).clamp(0.0, 100.0);
            }
        }

        let (mut idle_ft, mut kernel_ft, mut user_ft) = (
            FILETIME::default(),
            FILETIME::default(),
            FILETIME::default(),
        );
        let mut cpu_percent = 0.0_f32;
        unsafe {
            if GetSystemTimes(Some(&mut idle_ft), Some(&mut kernel_ft), Some(&mut user_ft)).is_ok()
            {
                let idle = ft_to_u64(idle_ft);
                let total = ft_to_u64(kernel_ft).saturating_add(ft_to_u64(user_ft));
                if self.primed {
                    let d_idle = idle.saturating_sub(self.prev_idle);
                    let d_total = total.saturating_sub(self.prev_total);
                    if d_total > 0 {
                        let busy = d_total.saturating_sub(d_idle);
                        cpu_percent = ((busy as f32 / d_total as f32) * 100.0).clamp(0.0, 100.0);
                    }
                }
                self.prev_idle = idle;
                self.prev_total = total;
                self.primed = true;
            }
        }

        SysMetrics {
            cpu_percent,
            ram_percent,
        }
    }
}
