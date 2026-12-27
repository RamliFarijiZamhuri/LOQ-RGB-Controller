//! Read-only Windows Core Audio output peak meter (`IAudioMeterInformation`, zero mic access).

use std::time::{Duration, Instant};

use windows::Win32::Foundation::{S_FALSE, S_OK};
use windows::Win32::Media::Audio::Endpoints::IAudioMeterInformation;
use windows::Win32::Media::Audio::{eConsole, eRender, IMMDeviceEnumerator, MMDeviceEnumerator};
use windows::Win32::System::Com::{
    CoCreateInstance, CoInitializeEx, CoUninitialize, CLSCTX_ALL, COINIT_MULTITHREADED,
};

#[derive(Debug, Clone, Copy, Default)]
pub struct AudioPeak {
    pub master: f32,
    pub left: f32,
    pub right: f32,
    pub available: bool,
}

pub struct AudioPeakMeter {
    meter: Option<IAudioMeterInformation>,
    com_owned: bool,
    last_try: Option<Instant>,
}

// MTA-initialized COM pointer guarded by `&mut self` (never shared across threads concurrently).
unsafe impl Send for AudioPeakMeter {}

impl Default for AudioPeakMeter {
    fn default() -> Self {
        Self::new()
    }
}

impl AudioPeakMeter {
    pub fn new() -> Self {
        Self {
            meter: None,
            com_owned: false,
            last_try: None,
        }
    }

    fn ensure_meter(&mut self) -> Option<&IAudioMeterInformation> {
        if self.meter.is_some() {
            return self.meter.as_ref();
        }
        if self
            .last_try
            .is_some_and(|t| t.elapsed() < Duration::from_secs(2))
        {
            return None;
        }
        self.last_try = Some(Instant::now());

        unsafe {
            if !self.com_owned {
                let hr = CoInitializeEx(None, COINIT_MULTITHREADED);
                // Only own CoUninitialize when S_OK or S_FALSE, never on RPC_E_CHANGED_MODE.
                self.com_owned = hr == S_OK || hr == S_FALSE;
            }
            let enumerator: IMMDeviceEnumerator =
                CoCreateInstance(&MMDeviceEnumerator, None, CLSCTX_ALL).ok()?;
            let device = enumerator.GetDefaultAudioEndpoint(eRender, eConsole).ok()?;
            let meter: IAudioMeterInformation = device.Activate(CLSCTX_ALL, None).ok()?;
            self.meter = Some(meter);
        }
        self.meter.as_ref()
    }

    pub fn read(&mut self) -> AudioPeak {
        let Some(meter) = self.ensure_meter() else {
            return AudioPeak::default();
        };
        unsafe {
            let Ok(master) = meter.GetPeakValue() else {
                self.meter = None;
                return AudioPeak::default();
            };
            let master = master.clamp(0.0, 1.0);
            if let Ok(ch_count) = meter.GetMeteringChannelCount() {
                if ch_count >= 2 {
                    let n = (ch_count as usize).min(8);
                    let mut buf = vec![0.0_f32; n];
                    if meter.GetChannelsPeakValues(&mut buf).is_ok() {
                        return AudioPeak {
                            master,
                            left: buf[0].clamp(0.0, 1.0),
                            right: buf[1].clamp(0.0, 1.0),
                            available: true,
                        };
                    }
                }
            }
            AudioPeak {
                master,
                left: master,
                right: master,
                available: true,
            }
        }
    }

    pub fn close(&mut self) {
        self.meter = None;
    }
}

impl Drop for AudioPeakMeter {
    fn drop(&mut self) {
        self.meter = None;
        if self.com_owned {
            unsafe {
                CoUninitialize();
            }
            self.com_owned = false;
        }
    }
}
