mod diagnose;
mod drivers;
mod log;

use drivers::transport::HidApiTransport;
use drivers::DriverManager;

fn main() -> anyhow::Result<()> {
    let _log_guard = log::init_logging();
    let args: Vec<String> = std::env::args().collect();

    if args.iter().any(|a| a == "--diagnose") {
        let mut transport = HidApiTransport::new();
        diagnose::run_diagnose(&mut transport)?;
        return Ok(());
    }

    if args.iter().any(|a| a == "--smoke-test") {
        let mut manager = DriverManager::new(HidApiTransport::new());
        if !manager.connect() {
            anyhow::bail!(
                "Smoke test failed: {}",
                manager.last_error().unwrap_or("unknown error")
            );
        }
        if let Some(info) = manager.device_info() {
            println!(
                "Smoke test on {} (PID=0x{:04X}, {} zones, connected={})",
                manager.kind().label(),
                info.product_id,
                manager.kind().zone_count(),
                manager.is_connected()
            );
        }
        for level in 1..=4 {
            let ok = manager.send_frame_4zone([(0, 200, 255); 4], level, 4);
            println!(
                "  Brightness {level}/4 -> {}",
                if ok { "OK" } else { "FAIL" }
            );
            std::thread::sleep(std::time::Duration::from_millis(600));
        }
        let off_ok = manager.turn_off();
        println!("  Hardware Off   -> {}", if off_ok { "OK" } else { "FAIL" });
        return Ok(());
    }

    let mut manager = DriverManager::new(HidApiTransport::new());
    if manager.connect() {
        tracing::info!(
            "Connected to {} ({} zones)",
            manager.kind().label(),
            manager.kind().zone_count()
        );
        println!(
            "Connected: {} ({} zones)",
            manager.kind().label(),
            manager.kind().zone_count()
        );
    } else {
        let err = manager.last_error().unwrap_or("unknown error");
        tracing::warn!("No RGB keyboard connected: {err}");
        println!("Not connected: {err}");
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use crate::diagnose::build_diagnose_report;
    use crate::drivers::ite_4zone::{build_feature_report, build_off_report, REPORT_LENGTH};
    use crate::drivers::lamparray_24zone::{
        build_control_report, build_frame_packets, build_off_report as build_lamp_off,
        DYNAMIC_LIGHTING_HINT, LAMP_ARRAY_PACKET_SIZE,
    };
    use crate::drivers::transport::{mock::MockTransport, HidDeviceInfo};
    use crate::drivers::{ActiveDriverKind, DriverManager};

    fn fake_4zone() -> HidDeviceInfo {
        HidDeviceInfo {
            vendor_id: 0x048D,
            product_id: 0xC993,
            usage_page: 0xFF89,
            usage: 0x00CC,
            interface_number: 0,
            product_string: "ITE Device(8295)".to_string(),
            path: "mock://4zone".to_string(),
        }
    }

    fn fake_24zone() -> HidDeviceInfo {
        HidDeviceInfo {
            vendor_id: 0x048D,
            product_id: 0xC693,
            usage_page: 0x0059,
            usage: 0x0001,
            interface_number: 0,
            product_string: "ITE Device(8295) LampArray".to_string(),
            path: "mock://24zone".to_string(),
        }
    }

    #[test]
    fn ite_4zone_report_matches_python_bytes() {
        let pkt = build_feature_report(
            [(255, 0, 128), (0, 200, 0), (0, 0, 255), (100, 100, 100)],
            2, // 50% scale
            4,
            false,
        );
        assert_eq!(pkt.len(), REPORT_LENGTH);
        assert_eq!(&pkt[0..5], &[0xCC, 0x16, 0x01, 0x04, 0x02]);
        assert_eq!(&pkt[5..17], &[128, 0, 64, 0, 100, 0, 0, 0, 128, 50, 50, 50]);
        assert!(pkt[17..].iter().all(|&b| b == 0));

        let off = build_off_report();
        assert_eq!(&off[0..5], &[0xCC, 0x16, 0x00, 0x01, 0x00]);
        assert!(off[5..].iter().all(|&b| b == 0));

        // All-black frame must emit true Hardware Off
        let black = build_feature_report([(0, 0, 0); 4], 4, 4, false);
        assert_eq!(black, off);
    }

    #[test]
    fn lamparray_24zone_reports_match_python_bytes() {
        assert_eq!(build_control_report(false), [0x06, 0x00]);
        assert_eq!(build_control_report(true), [0x06, 0x01]);

        let solid = build_frame_packets(&[(0, 200, 255); 24], 4);
        assert_eq!(solid.len(), 1);
        assert_eq!(solid[0].len(), LAMP_ARRAY_PACKET_SIZE);
        assert_eq!(solid[0][0], 0x05);
        assert_eq!(solid[0][1], 0x01);
        assert_eq!(&solid[0][2..6], &[0, 0, 23, 0]);
        assert_eq!(&solid[0][6..10], &[0, 200, 255, 0x01]);

        let mut grad = [(0u8, 0u8, 0u8); 24];
        grad[0] = (255, 0, 0);
        let multi = build_frame_packets(&grad, 4);
        assert_eq!(multi.len(), 3);
        assert_eq!(multi[0][0], 0x04);
        assert_eq!(multi[0][1], 0x08);
        assert_eq!(multi[0][2], 0x00);
        assert_eq!(multi[1][2], 0x00);
        assert_eq!(multi[2][2], 0x01); // commit flag on 3rd packet
        assert_eq!(&multi[0][19..23], &[255, 0, 0, 0x01]);

        let off = build_lamp_off();
        assert_eq!(off[0], 0x05);
        assert_eq!(&off[6..10], &[0, 0, 0, 0x01]);
    }

    #[test]
    fn driver_manager_prioritizes_24zone_and_keeps_hint_when_blocked() {
        let mock = MockTransport {
            devices: vec![fake_4zone(), fake_24zone()],
            fail_open: true,
            ..Default::default()
        };
        let mut mgr = DriverManager::new(mock);
        assert!(!mgr.connect());
        assert_eq!(mgr.kind(), ActiveDriverKind::LampArray24Zone);
        assert_eq!(mgr.last_error(), Some(DYNAMIC_LIGHTING_HINT));

        let mock_ok = MockTransport {
            devices: vec![fake_4zone(), fake_24zone()],
            ..Default::default()
        };
        let mut mgr_ok = DriverManager::new(mock_ok);
        assert!(mgr_ok.connect());
        assert_eq!(mgr_ok.kind(), ActiveDriverKind::LampArray24Zone);
        assert_eq!(mgr_ok.transport().sent_reports, vec![vec![0x06, 0x00]]);
    }

    #[test]
    fn diagnose_report_marks_both_targets() {
        let report = build_diagnose_report(&[fake_4zone(), fake_24zone()], "Lenovo LOQ 15IRX9");
        assert!(report.contains("[MATCH 4-Zone]"));
        assert!(report.contains("[MATCH 24-Zone LampArray]"));
        assert!(report.contains("1 matching 24-Zone LampArray, 1 matching 4-Zone RGB target."));
    }

    #[test]
    fn driver_manager_send_and_turn_off_both_kinds() {
        let mut ite = DriverManager::new(MockTransport {
            devices: vec![fake_4zone()],
            ..Default::default()
        });
        assert!(ite.send_frame_4zone([(0, 200, 255); 4], 4, 4));
        assert_eq!(ite.kind(), ActiveDriverKind::Ite4Zone);
        assert!(ite.turn_off());
        assert_eq!(ite.transport().sent_reports.len(), 2);
        assert_eq!(ite.transport().sent_reports[1][2], 0x00);

        let mut lamp = DriverManager::new(MockTransport {
            devices: vec![fake_24zone()],
            ..Default::default()
        });
        assert!(lamp.send_frame_4zone(
            [(255, 0, 0), (0, 255, 0), (0, 0, 255), (255, 255, 0)],
            4,
            4
        ));
        assert!(lamp.turn_off());
        // 1 control (0x06) + 3 multi (0x04) + 1 range off (0x05)
        assert_eq!(lamp.transport().sent_reports.len(), 5);
        assert_eq!(lamp.transport().sent_reports[4][0], 0x05);

        let mut failing = DriverManager::new(MockTransport {
            devices: vec![fake_4zone()],
            fail_first_report: true,
            ..Default::default()
        });
        assert!(!failing.send_frame_4zone([(255, 0, 0); 4], 4, 4));
        assert!(!failing.is_connected());
    }
}
