//! Hardware-agnostic HID transport trait so drivers can be unit-tested without real USB devices.
#![allow(dead_code)] // Remove once Fase 1 drivers consume HidTransport.

use thiserror::Error;

#[derive(Debug, Error)]
pub enum HidError {
    #[error("HID device not found")]
    NotFound,
    #[error("HID access denied (check Legion Space / Windows Dynamic Lighting)")]
    AccessDenied,
    #[error("HID write failed: {0}")]
    WriteFailed(String),
}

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
    fn enumerate(&self, vendor_id: u16) -> Vec<HidDeviceInfo>;
    fn open(&mut self, path: &str) -> Result<(), HidError>;
    fn send_feature_report(&mut self, report: &[u8]) -> Result<(), HidError>;
    fn close(&mut self);
}

#[cfg(test)]
pub mod mock {
    use super::*;

    #[derive(Default)]
    pub struct MockTransport {
        pub devices: Vec<HidDeviceInfo>,
        pub opened_path: Option<String>,
        pub sent_reports: Vec<Vec<u8>>,
        pub fail_open: Option<HidError>,
    }

    impl HidTransport for MockTransport {
        fn enumerate(&self, vendor_id: u16) -> Vec<HidDeviceInfo> {
            self.devices
                .iter()
                .filter(|d| d.vendor_id == vendor_id)
                .cloned()
                .collect()
        }

        fn open(&mut self, path: &str) -> Result<(), HidError> {
            if self.fail_open.is_some() {
                return Err(HidError::AccessDenied);
            }
            self.opened_path = Some(path.to_string());
            Ok(())
        }

        fn send_feature_report(&mut self, report: &[u8]) -> Result<(), HidError> {
            if self.opened_path.is_none() {
                return Err(HidError::NotFound);
            }
            self.sent_reports.push(report.to_vec());
            Ok(())
        }

        fn close(&mut self) {
            self.opened_path = None;
        }
    }
}
