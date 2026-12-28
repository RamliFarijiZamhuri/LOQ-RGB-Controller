//! Auto-detecting multi-device driver manager (24-Zone LampArray first, then 4-Zone ITE).

pub mod base;
pub mod ite_4zone;
pub mod lamparray_24zone;
pub mod transport;

use std::time::{Duration, Instant};

use base::{Rgb, VENDOR_ID};
use transport::{HidDeviceInfo, HidError, HidTransport};

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum ActiveDriverKind {
    LampArray24Zone,
    Ite4Zone,
}

impl ActiveDriverKind {
    pub fn label(self) -> &'static str {
        match self {
            Self::LampArray24Zone => "LampArray 24-Zone",
            Self::Ite4Zone => "ITE 4-Zone",
        }
    }

    pub fn zone_count(self) -> usize {
        match self {
            Self::LampArray24Zone => 24,
            Self::Ite4Zone => 4,
        }
    }
}

pub struct DriverManager<T: HidTransport> {
    transport: T,
    kind: ActiveDriverKind,
    connected: bool,
    device_info: Option<HidDeviceInfo>,
    last_error: Option<String>,
    last_write_time: Option<Instant>,
}

impl<T: HidTransport> DriverManager<T> {
    pub fn new(transport: T) -> Self {
        Self {
            transport,
            kind: ActiveDriverKind::Ite4Zone,
            connected: false,
            device_info: None,
            last_error: None,
            last_write_time: None,
        }
    }

    pub fn kind(&self) -> ActiveDriverKind {
        self.kind
    }

    pub fn is_connected(&self) -> bool {
        self.connected
    }

    pub fn device_info(&self) -> Option<&HidDeviceInfo> {
        self.device_info.as_ref()
    }

    pub fn last_error(&self) -> Option<&str> {
        self.last_error.as_deref()
    }

    #[cfg(test)]
    pub fn transport(&self) -> &T {
        &self.transport
    }

    pub fn connect(&mut self) -> bool {
        self.connect_inner(false, lamparray_24zone::promote_windows_lighting)
    }

    pub fn connect_force(&mut self) -> bool {
        self.connect_inner(true, lamparray_24zone::promote_windows_lighting)
    }

    pub(crate) fn connect_inner(&mut self, force: bool, promote: impl FnOnce() -> bool) -> bool {
        if self.try_connect_once() {
            return true;
        }
        if !force || self.last_error.as_deref() != Some(lamparray_24zone::DYNAMIC_LIGHTING_HINT) {
            return false;
        }
        // If Legion Lighting Controller sits at slot #1, promote WindowsLighting once and retry.
        if promote() {
            tracing::info!("Promoted WindowsLighting to priority #1; retrying LampArray connect.");
            std::thread::sleep(Duration::from_millis(100));
            return self.try_connect_once();
        }
        false
    }

    fn try_connect_once(&mut self) -> bool {
        self.disconnect();
        let devices = match self.transport.enumerate(VENDOR_ID) {
            Ok(d) => d,
            Err(e) => {
                self.last_error = Some(e.to_string());
                return false;
            }
        };

        // Priority 1: 24-Zone LampArray (stay on it with actionable hint if blocked).
        let lamp_matches: Vec<_> = devices
            .into_iter()
            .filter(|d| {
                lamparray_24zone::is_lamparray_candidate(d) || ite_4zone::is_4zone_candidate(d)
            })
            .collect();

        let lamp_only: Vec<_> = lamp_matches
            .iter()
            .filter(|d| lamparray_24zone::is_lamparray_candidate(d))
            .cloned()
            .collect();

        if !lamp_only.is_empty() {
            self.kind = ActiveDriverKind::LampArray24Zone;
            for cand in lamp_only {
                if self.transport.open(&cand.path).is_ok() {
                    let ctrl = lamparray_24zone::build_control_report(false);
                    if self.transport.send_feature_report(&ctrl).is_ok() {
                        self.connected = true;
                        self.device_info = Some(cand);
                        self.last_error = None;
                        return true;
                    }
                    self.transport.close();
                }
            }
            self.last_error = Some(lamparray_24zone::DYNAMIC_LIGHTING_HINT.to_string());
            return false;
        }

        // Priority 2: 4-Zone ITE (0xC9xx PID family).
        self.kind = ActiveDriverKind::Ite4Zone;
        let ite_only: Vec<_> = lamp_matches
            .into_iter()
            .filter(ite_4zone::is_4zone_candidate)
            .collect();

        if ite_only.is_empty() {
            self.last_error = Some(format!(
                "Device not found (VID 0x{VENDOR_ID:04X}, usage_page 0x{:04X}, usage 0x{:04X})",
                ite_4zone::TARGET_USAGE_PAGE,
                ite_4zone::TARGET_USAGE
            ));
            return false;
        }

        for cand in ite_only {
            if self.transport.open(&cand.path).is_ok() {
                self.connected = true;
                self.device_info = Some(cand);
                self.last_error = None;
                return true;
            }
        }
        self.last_error = Some(HidError::AccessDenied.to_string());
        false
    }

    pub fn disconnect(&mut self) {
        self.transport.close();
        self.connected = false;
        self.device_info = None;
        self.last_write_time = None;
    }

    pub fn send_frame_24(&mut self, zones: &[Rgb; 24], brightness: i32, force: bool) -> bool {
        if !self.connected && !self.connect() {
            return false;
        }
        let ok = match self.kind {
            ActiveDriverKind::LampArray24Zone => self.send_packets_24(zones, brightness, force),
            ActiveDriverKind::Ite4Zone => {
                let z4 = crate::engine::downsample_24_to_4(zones);
                let pkt = ite_4zone::build_feature_report(z4, brightness, 4, false);
                self.send_batch_with_d3_retry(&[pkt.as_slice()])
            }
        };
        if !ok {
            self.disconnect();
        }
        ok
    }

    pub fn send_frame_4zone(&mut self, zones: [Rgb; 4], brightness: i32, speed: i32) -> bool {
        if !self.connected && !self.connect() {
            return false;
        }
        let ok = match self.kind {
            ActiveDriverKind::Ite4Zone => {
                let pkt = ite_4zone::build_feature_report(zones, brightness, speed, false);
                self.send_batch_with_d3_retry(&[pkt.as_slice()])
            }
            ActiveDriverKind::LampArray24Zone => {
                let mut v24 = [(0u8, 0u8, 0u8); 24];
                for (i, rgb) in zones.iter().copied().enumerate() {
                    for j in 0..6 {
                        v24[i * 6 + j] = rgb;
                    }
                }
                self.send_packets_24(&v24, brightness, true)
            }
        };
        if !ok {
            self.disconnect();
        }
        ok
    }

    pub fn turn_off(&mut self) -> bool {
        if !self.connected && !self.connect() {
            return false;
        }
        let ok = match self.kind {
            ActiveDriverKind::Ite4Zone => {
                let pkt = ite_4zone::build_off_report();
                self.send_batch_with_d3_retry(&[pkt.as_slice()])
            }
            ActiveDriverKind::LampArray24Zone => {
                let pkt = lamparray_24zone::build_off_report();
                self.send_batch_with_d3_retry(&[pkt.as_slice()])
            }
        };
        if !ok {
            self.disconnect();
        }
        ok
    }

    fn send_batch_with_d3_retry(&mut self, pkts: &[&[u8]]) -> bool {
        let mut ok = pkts
            .iter()
            .all(|pkt| self.transport.send_feature_report(pkt).is_ok());
        // Match Python USB Selective Suspend (D3 -> D0) wake retry after >= 2 s idle.
        if !ok
            && self
                .last_write_time
                .is_some_and(|t| t.elapsed() >= Duration::from_secs(2))
        {
            std::thread::sleep(Duration::from_millis(25));
            ok = pkts
                .iter()
                .all(|pkt| self.transport.send_feature_report(pkt).is_ok());
        }
        if ok {
            self.last_write_time = Some(Instant::now());
        }
        ok
    }

    fn send_packets_24(&mut self, zones: &[Rgb; 24], brightness: i32, force: bool) -> bool {
        let pkts = lamparray_24zone::build_frame_packets(zones, brightness);
        // Match Python MCU pacing: 3-packet Multi >= 28 ms (~35 FPS), 1-packet Range >= 14 ms.
        let min_gap = Duration::from_millis(if pkts.len() >= 3 { 28 } else { 14 });
        if !force && self.last_write_time.is_some_and(|t| t.elapsed() < min_gap) {
            return true;
        }
        let slices: Vec<&[u8]> = pkts.iter().map(|p| p.as_slice()).collect();
        self.send_batch_with_d3_retry(&slices)
    }
}
