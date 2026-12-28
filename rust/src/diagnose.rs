//! Read-only CLI `--diagnose` report matching the Python version's exact format.

use std::fmt::Write as _;
use std::path::PathBuf;

use crate::drivers::base::VENDOR_ID;
use crate::drivers::ite_4zone::{is_4zone_candidate, TARGET_USAGE, TARGET_USAGE_PAGE};
use crate::drivers::lamparray_24zone::{
    is_lamparray_candidate, LAMP_ARRAY_USAGE, LAMP_ARRAY_USAGE_PAGE,
};
use crate::drivers::transport::{HidDeviceInfo, HidTransport};

pub fn build_diagnose_report(devices: &[HidDeviceInfo], model: &str) -> String {
    let mut out = String::new();
    let _ = writeln!(
        out,
        "LOQ RGB Controller Diagnostic Report (v{})",
        env!("CARGO_PKG_VERSION")
    );
    let _ = writeln!(out, "System : {model}");
    let _ = writeln!(out, "Runtime: rust (native)");
    let _ = writeln!(
        out,
        "Targets: 24-Zone LampArray (VID=0x{VENDOR_ID:04X}, UsagePage=0x{LAMP_ARRAY_USAGE_PAGE:04X}, Usage=0x{LAMP_ARRAY_USAGE:04X}) | 4-Zone ITE (VID=0x{VENDOR_ID:04X}, UsagePage=0x{TARGET_USAGE_PAGE:04X}, Usage=0x{TARGET_USAGE:04X})"
    );
    let _ = writeln!(out);
    let _ = writeln!(out, "Detected ITE HID Interfaces (VID 0x{VENDOR_ID:04X}):");

    if devices.is_empty() {
        let _ = writeln!(
            out,
            "  (none found — laptop may use white backlight or non-ITE RGB controller)"
        );
        return out;
    }

    let mut matched_24 = 0usize;
    let mut matched_4 = 0usize;
    for d in devices {
        let tag = if is_lamparray_candidate(d) {
            matched_24 += 1;
            " [MATCH 24-Zone LampArray]"
        } else if is_4zone_candidate(d) {
            matched_4 += 1;
            " [MATCH 4-Zone]"
        } else {
            ""
        };
        let prod = if d.product_string.is_empty() {
            "ITE HID"
        } else {
            &d.product_string
        };
        let _ = writeln!(
            out,
            "  - {prod} | PID=0x{:04X} | UsagePage=0x{:04X} | Usage=0x{:04X} | IF={}{tag}",
            d.product_id, d.usage_page, d.usage, d.interface_number
        );
    }

    let _ = writeln!(out);
    let _ = writeln!(
        out,
        "Summary: {} ITE interface(s) found, {matched_24} matching 24-Zone LampArray, {matched_4} matching 4-Zone RGB target.",
        devices.len()
    );
    out
}

pub fn run_diagnose<T: HidTransport>(transport: &mut T) -> anyhow::Result<PathBuf> {
    let devices = transport.enumerate(VENDOR_ID)?;
    let report = build_diagnose_report(&devices, "Windows PC");
    let base = std::env::var_os("APPDATA")
        .map(PathBuf::from)
        .unwrap_or_else(std::env::temp_dir);
    let out_path = base.join("LOQ-RGB-Controller").join("loq-rgb-diagnose.txt");
    if let Some(parent) = out_path.parent() {
        let _ = std::fs::create_dir_all(parent);
    }
    let saved = std::fs::write(&out_path, &report).is_ok();
    print!("{report}");
    if saved {
        println!("\nSaved report to: {}", out_path.display());
        println!(
            r"Open %APPDATA%\LOQ-RGB-Controller\loq-rgb-diagnose.txt, copy its contents, and paste it into your GitHub Issue."
        );
    } else {
        println!(
            "\nCould not save report to {}. Please copy the output above and paste it into your GitHub Issue.",
            out_path.display()
        );
    }
    Ok(out_path)
}
