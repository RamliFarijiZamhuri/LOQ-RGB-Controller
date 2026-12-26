mod drivers;
mod log;

fn main() -> anyhow::Result<()> {
    let _log_guard = log::init_logging();
    tracing::info!(
        "LOQ RGB Controller (Rust) v{} skeleton started",
        env!("CARGO_PKG_VERSION")
    );
    println!(
        "LOQ RGB Controller (Rust) v{} — Fase 0 skeleton ready.",
        env!("CARGO_PKG_VERSION")
    );
    Ok(())
}

#[cfg(test)]
mod tests {
    use crate::drivers::transport::{mock::MockTransport, HidTransport};

    #[test]
    fn mock_transport_records_feature_reports() {
        let mut t = MockTransport::default();
        t.open("mock://048d:c993").unwrap();
        t.send_feature_report(&[0xCC, 0x16, 0x01]).unwrap();
        assert_eq!(t.sent_reports, vec![vec![0xCC, 0x16, 0x01]]);
        t.close();
        assert!(t.opened_path.is_none());
    }
}
