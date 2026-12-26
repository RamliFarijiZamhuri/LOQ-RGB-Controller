mod ambilight;
mod audio;
mod diagnose;
mod drivers;
mod engine;
mod log;
mod modes;
mod palettes;
mod sysmon;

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

    if args.iter().any(|a| a == "--demo") {
        let mut manager = DriverManager::new(HidApiTransport::new());
        if !manager.connect() {
            anyhow::bail!(
                "Demo failed: {}",
                manager.last_error().unwrap_or("unknown error")
            );
        }
        let mut engine = engine::RgbEngine::default();
        let mut mode_list = modes::all_modes();
        let total = mode_list.len();
        let wave = mode_list
            .iter_mut()
            .find(|m| m.id() == "smooth_wave")
            .expect("smooth_wave mode exists");
        wave.on_activate();
        println!(
            "Running '{}' on {} for 3s ({total} modes loaded)...",
            wave.name(),
            manager.kind().label(),
        );
        let start = std::time::Instant::now();
        while start.elapsed() < std::time::Duration::from_secs(3) {
            let (frame_24, should_send) = engine.step(wave.as_mut(), 0.016);
            if should_send {
                let _ = manager.send_frame_24(&frame_24, engine.brightness_level);
            }
            std::thread::sleep(std::time::Duration::from_millis(16));
        }
        wave.on_deactivate();
        engine.reset_cache();
        return Ok(());
    }

    if args.iter().any(|a| a == "--probe-sensors") {
        let mut meter = audio::AudioPeakMeter::new();
        let peak = meter.read();
        meter.close();
        let mut sys = sysmon::SysMonitor::default();
        let _ = sys.sample();
        std::thread::sleep(std::time::Duration::from_millis(180));
        let m = sys.sample();
        let amb = ambilight::capture_4_slices(1.35);
        println!(
            "Audio    : avail={} master={:.2} L={:.2} R={:.2}",
            peak.available, peak.master, peak.left, peak.right
        );
        println!(
            "SysMon   : CPU={:.1}% RAM={:.1}%",
            m.cpu_percent, m.ram_percent
        );
        println!("Ambilight: {amb:?}");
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

    #[test]
    fn all_19_core_modes_render_cleanly_across_palettes_and_speeds() {
        use crate::modes::RgbMode;
        let mut list = crate::modes::core_modes();
        assert_eq!(list.len(), 19);
        for mode in &mut list {
            assert!(!mode.id().is_empty() && !mode.name().is_empty());
            mode.on_activate();
            for &palette in crate::palettes::PALETTE_NAMES {
                for &speed in &[0.45, 0.90, 1.40, 2.00] {
                    for &dt in &[0.0, 0.016, 0.05, 0.25] {
                        let ctx = crate::modes::RenderContext::new(dt, speed, palette);
                        let _ = mode.render(&ctx);
                    }
                }
            }
        }
        // Exercise alternate sub-modes (raindrop & cylon scanner) + custom accent paths
        let ctx = crate::modes::RenderContext::new(0.05, 1.4, "Cyberpunk");
        let mut aurora = crate::modes::effects::AuroraRainMode::default();
        aurora.raindrop = true;
        aurora.on_activate();
        for _ in 0..20 {
            let _ = aurora.render(&ctx);
        }
        let mut cylon = crate::modes::effects::PulseScannerMode::default();
        cylon.cylon = true;
        cylon.use_palette = false;
        cylon.accent_color = (0, 200, 255);
        cylon.on_activate();
        for _ in 0..20 {
            let _ = cylon.render(&ctx);
        }
    }

    #[test]
    fn engine_sampling_diffing_and_smoothing_behave_correctly() {
        let z4 = [(255, 0, 0), (0, 255, 0), (0, 0, 255), (100, 100, 100)];
        let z24 = crate::engine::upsample_4_to_24(&z4);
        assert_eq!(crate::engine::downsample_24_to_4(&z24), z4);

        let a = [(10, 20, 30)];
        assert!(crate::engine::frames_exceed_threshold(&a, None, 2));
        assert!(!crate::engine::frames_exceed_threshold(
            &[(11, 20, 30)],
            Some(&a),
            2
        ));
        assert!(crate::engine::frames_exceed_threshold(
            &[(0, 20, 30)],
            Some(&[(1, 20, 30)]),
            2
        ));

        let mut eng = crate::engine::RgbEngine::default();
        let mut st = crate::modes::wave::StaticMode::default();
        let (f1, send1) = eng.step(&mut st, 0.016);
        assert!(send1);
        assert_eq!(f1[0], (0, 240, 255));
        let (_f2, send2) = eng.step(&mut st, 0.016);
        assert!(!send2);
        eng.reset_cache();
        let (_f3, send3) = eng.step(&mut st, 0.016);
        assert!(send3);
    }

    #[test]
    fn all_24_modes_and_reactive_inputs_work() {
        use crate::audio::AudioPeak;
        use crate::modes::reactive::{
            map_raw_key_to_loq_zone, AudioVisualizerMode, RippleTypeMode, ScreenAmbilightMode,
            SystemMonitorMode, WpmHeatmapMode,
        };
        use crate::modes::{ModeOutput, RenderContext, RgbMode};
        use crate::sysmon::SysMetrics;

        assert_eq!(crate::modes::all_modes().len(), 24);
        assert_eq!(map_raw_key_to_loq_zone(0x10, 0x2A, false), 0); // LShift
        assert_eq!(map_raw_key_to_loq_zone(0x10, 0x36, false), 2); // RShift
        assert_eq!(map_raw_key_to_loq_zone(0x0D, 0x1C, false), 2); // Main Enter
        assert_eq!(map_raw_key_to_loq_zone(0x0D, 0x1C, true), 3); // Numpad Enter

        let ctx = RenderContext::new(0.05, 1.4, "Cyberpunk");

        let mut vis = AudioVisualizerMode::default();
        vis.set_test_peak(AudioPeak {
            master: 0.7,
            left: 0.8,
            right: 0.4,
            available: true,
        });
        assert!(matches!(vis.render(&ctx), ModeOutput::Zones24(_)));

        let mut sys = SystemMonitorMode::default();
        sys.set_test_metrics(SysMetrics {
            cpu_percent: 90.0,
            ram_percent: 92.0,
        });
        assert!(matches!(sys.render(&ctx), ModeOutput::Zones4(_)));

        let mut amb = ScreenAmbilightMode::default();
        amb.set_test_slices([(10, 20, 30), (40, 50, 60), (70, 80, 90), (100, 110, 120)]);
        assert_eq!(
            amb.render(&ctx),
            ModeOutput::Zones4([(10, 20, 30), (40, 50, 60), (70, 80, 90), (100, 110, 120)])
        );

        let mut rip = RippleTypeMode::default();
        assert_eq!(rip.render(&ctx), ModeOutput::Zones24([(0, 0, 0); 24]));
        rip.on_key_event(0x41, 0x1E, false, crate::palettes::CYBERPUNK);
        assert_ne!(rip.render(&ctx), ModeOutput::Zones24([(0, 0, 0); 24]));

        let mut wpm = WpmHeatmapMode::default();
        for _ in 0..10 {
            wpm.on_key_down(0x41);
        }
        wpm.on_key_down(0x10); // Shift ignored
        assert!(matches!(wpm.render(&ctx), ModeOutput::Zones24(_)));
    }
}
