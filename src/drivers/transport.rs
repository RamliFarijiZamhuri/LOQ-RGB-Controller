//! Hardware-agnostic HID transport trait so drivers can be unit-tested without real USB devices.

use std::ffi::CString;
use std::fmt;

#[derive(Debug)]
pub enum HidError {
    NotFound,
    AccessDenied,
    WriteFailed(String),
}

impl fmt::Display for HidError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            Self::NotFound => f.write_str("HID device not found"),
            Self::AccessDenied => {
                f.write_str("HID access denied (check Legion Space / Windows Dynamic Lighting)")
            }
            Self::WriteFailed(msg) => write!(f, "HID write failed: {msg}"),
        }
    }
}

impl std::error::Error for HidError {}

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct HidDeviceInfo {
    pub vendor_id: u16,
    pub product_id: u16,
    pub usage_page: u16,
    pub usage: u16,
    pub interface_number: i32,
    pub product_string: String,
    pub path: String,
}

pub trait HidTransport: Send {
    fn enumerate(&mut self, vendor_id: u16) -> Result<Vec<HidDeviceInfo>, HidError>;
    fn open(&mut self, path: &str) -> Result<(), HidError>;
    fn send_feature_report(&mut self, report: &[u8]) -> Result<(), HidError>;
    fn close(&mut self);
}

/// Real USB HID transport backed by `hidapi`.
pub struct HidApiTransport {
    api: Option<hidapi::HidApi>,
    device: Option<hidapi::HidDevice>,
}

impl HidApiTransport {
    pub fn new() -> Self {
        Self {
            api: hidapi::HidApi::new().ok(),
            device: None,
        }
    }

    fn ensure_api(&mut self) -> Result<&mut hidapi::HidApi, HidError> {
        match &mut self.api {
            Some(api) => {
                let _ = api.refresh_devices();
            }
            None => {
                self.api =
                    Some(hidapi::HidApi::new().map_err(|e| HidError::WriteFailed(e.to_string()))?);
            }
        }
        Ok(self.api.as_mut().expect("initialized above"))
    }
}

impl Default for HidApiTransport {
    fn default() -> Self {
        Self::new()
    }
}

impl HidTransport for HidApiTransport {
    fn enumerate(&mut self, vendor_id: u16) -> Result<Vec<HidDeviceInfo>, HidError> {
        let api = self.ensure_api()?;
        let out = api
            .device_list()
            .filter(|d| d.vendor_id() == vendor_id)
            .map(|d| HidDeviceInfo {
                vendor_id: d.vendor_id(),
                product_id: d.product_id(),
                usage_page: d.usage_page(),
                usage: d.usage(),
                interface_number: d.interface_number(),
                product_string: d.product_string().unwrap_or("ITE HID").to_string(),
                path: d.path().to_string_lossy().into_owned(),
            })
            .collect();
        Ok(out)
    }

    fn open(&mut self, path: &str) -> Result<(), HidError> {
        self.close();
        let api = self.ensure_api()?;
        let c_path = CString::new(path).map_err(|e| HidError::WriteFailed(e.to_string()))?;
        let dev = api.open_path(&c_path).map_err(|e| {
            let msg = e.to_string();
            if msg.to_lowercase().contains("access") || msg.to_lowercase().contains("denied") {
                HidError::AccessDenied
            } else {
                HidError::WriteFailed(msg)
            }
        })?;
        self.device = Some(dev);
        Ok(())
    }

    fn send_feature_report(&mut self, report: &[u8]) -> Result<(), HidError> {
        let dev = self.device.as_mut().ok_or(HidError::NotFound)?;
        dev.send_feature_report(report)
            .map_err(|e| HidError::WriteFailed(e.to_string()))
    }

    fn close(&mut self) {
        self.device = None;
    }
}

#[cfg(test)]
pub mod mock {
    use super::*;

    #[derive(Default)]
    pub struct MockTransport {
        pub devices: Vec<HidDeviceInfo>,
        pub opened_path: Option<String>,
        pub sent_reports: Vec<Vec<u8>>,
        pub fail_open: bool,
        pub fail_first_report: bool,
    }

    impl HidTransport for MockTransport {
        fn enumerate(&mut self, vendor_id: u16) -> Result<Vec<HidDeviceInfo>, HidError> {
            Ok(self
                .devices
                .iter()
                .filter(|d| d.vendor_id == vendor_id)
                .cloned()
                .collect())
        }

        fn open(&mut self, path: &str) -> Result<(), HidError> {
            if self.fail_open {
                return Err(HidError::AccessDenied);
            }
            self.opened_path = Some(path.to_string());
            Ok(())
        }

        fn send_feature_report(&mut self, report: &[u8]) -> Result<(), HidError> {
            if self.opened_path.is_none() {
                return Err(HidError::NotFound);
            }
            if self.fail_first_report {
                self.fail_first_report = false;
                return Err(HidError::WriteFailed("rejected".to_string()));
            }
            self.sent_reports.push(report.to_vec());
            Ok(())
        }

        fn close(&mut self) {
            self.opened_path = None;
        }
    }
}
