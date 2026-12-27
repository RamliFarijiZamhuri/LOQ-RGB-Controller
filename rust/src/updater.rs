#![allow(dead_code)]
//! Secure GitHub Releases auto-updater:
//! - Strict HTTPS URL whitelist + manual per-hop redirect guard
//! - Size caps (`64 KB` checksums, `150 MB` installer)
//! - Exact Python-compatible `SHA256SUMS.txt` parser & constant-time SHA-256 verification
//! - Two embedded public key slots + soft-fail signature hook (to be populated at Fase 6 release).

use std::io::Read;
use std::path::Path;
use std::time::Duration;

use sha2::{Digest, Sha256};

pub const DEFAULT_REPO: &str = "RamliFarijiZamhuri/LOQ-RGB-Controller";
pub const ALLOWED_PREFIXES: &[&str] = &[
    "https://github.com/",
    "https://objects.githubusercontent.com/",
    "https://release-assets.githubusercontent.com/",
];
pub const MAX_CHECKSUMS_BYTES: usize = 64 * 1024;
pub const MAX_INSTALLER_BYTES: usize = 150 * 1024 * 1024;
const MAX_REDIRECTS: usize = 5;

/// Embedded minisign/ed25519 public keys (primary + offline backup). Populated at Fase 6.
pub const PRIMARY_PUBKEY: &str = "";
pub const BACKUP_PUBKEY: &str = "";

#[derive(Debug, Clone, PartialEq, Eq)]
pub enum SignatureStatus {
    NotConfigured,
    MissingSignature,
    Valid,
    InvalidSoftFail(String),
}

pub fn is_trusted_download_url(url: &str) -> bool {
    ALLOWED_PREFIXES.iter().any(|p| url.starts_with(p))
}

pub fn parse_semver(tag: &str) -> Option<(u64, u64, u64)> {
    let trimmed = tag.trim().strip_prefix('v').unwrap_or(tag.trim());
    let base = trimmed.split(['-', '+']).next()?;
    let mut parts = base.split('.');
    let major = parts.next()?.parse().ok()?;
    let minor = parts.next()?.parse().ok()?;
    let patch = parts.next()?.parse().ok()?;
    if parts.next().is_some() {
        return None;
    }
    Some((major, minor, patch))
}

pub fn is_newer_version(current: &str, latest: &str) -> bool {
    let (Some(cur), Some(lat)) = (parse_semver(current), parse_semver(latest)) else {
        return false;
    };
    if lat != cur {
        return lat > cur;
    }
    current.trim().contains('-') && !latest.trim().contains('-')
}

/// Extract expected 64-hex SHA-256 digest matching Python `parse_sha256sums` verbatim.
pub fn parse_sha256sums(text: &str, filename: &str) -> Option<String> {
    let target = Path::new(filename)
        .file_name()?
        .to_string_lossy()
        .to_ascii_lowercase();
    for line in text.lines() {
        let mut parts = line.trim().splitn(2, |c: char| c.is_ascii_whitespace());
        let hash = parts.next()?.trim();
        let name_part = parts.next()?.trim().trim_start_matches('*').trim();
        if hash.len() != 64 || !hash.bytes().all(|b| b.is_ascii_hexdigit()) {
            continue;
        }
        let entry_name = Path::new(name_part)
            .file_name()
            .map(|n| n.to_string_lossy().to_ascii_lowercase())
            .unwrap_or_default();
        if entry_name == target {
            return Some(hash.to_ascii_lowercase());
        }
    }
    None
}

pub fn sha256_hex(bytes: &[u8]) -> String {
    let digest = Sha256::digest(bytes);
    let mut out = String::with_capacity(64);
    for b in digest {
        use std::fmt::Write;
        let _ = write!(out, "{b:02x}");
    }
    out
}

/// Constant-time hex digest comparison (prevents timing leaks).
pub fn constant_time_eq(a: &str, b: &str) -> bool {
    let (ab, bb) = (a.as_bytes(), b.as_bytes());
    if ab.len() != bb.len() {
        return false;
    }
    let mut diff = 0u8;
    for (&x, &y) in ab.iter().zip(bb.iter()) {
        diff |= x ^ y;
    }
    diff == 0
}

/// Soft-fail signature check hook for v2.3.0 (upgraded to hard-fail after key rollout stabilizes).
pub fn verify_signature_soft_fail(_payload: &[u8], signature: Option<&str>) -> SignatureStatus {
    if PRIMARY_PUBKEY.is_empty() && BACKUP_PUBKEY.is_empty() {
        return SignatureStatus::NotConfigured;
    }
    match signature {
        None | Some("") => SignatureStatus::MissingSignature,
        Some(_) => {
            SignatureStatus::InvalidSoftFail("signature verifier wired in Fase 6".to_string())
        }
    }
}

fn build_secure_agent(timeout: Duration) -> ureq::Agent {
    let tls = ureq::tls::TlsConfig::builder()
        .provider(ureq::tls::TlsProvider::NativeTls)
        .root_certs(ureq::tls::RootCerts::PlatformVerifier)
        .build();
    ureq::Agent::config_builder()
        .tls_config(tls)
        .max_redirects(0)
        .timeout_global(Some(timeout))
        .build()
        .into()
}

/// Check the latest GitHub Release tag with strict size cap (`64 KB`) and zero redirects.
pub fn check_latest_github_release(current_version: &str) -> Result<(String, bool), String> {
    let api_url = format!("https://api.github.com/repos/{DEFAULT_REPO}/releases/latest");
    let agent = build_secure_agent(Duration::from_secs(6));
    let resp = agent
        .get(&api_url)
        .header(
            "User-Agent",
            concat!("LOQ-RGB-Controller/", env!("CARGO_PKG_VERSION")),
        )
        .header("Accept", "application/vnd.github+json")
        .call()
        .map_err(|e| format!("Offline: {e}"))?;
    let mut buf = Vec::new();
    resp.into_body()
        .into_reader()
        .take((MAX_CHECKSUMS_BYTES + 1) as u64)
        .read_to_end(&mut buf)
        .map_err(|e| format!("Read error: {e}"))?;
    if buf.len() > MAX_CHECKSUMS_BYTES {
        return Err("Response too large".to_string());
    }
    let json: serde_json::Value =
        serde_json::from_slice(&buf).map_err(|e| format!("Bad response: {e}"))?;
    let tag = json
        .get("tag_name")
        .and_then(serde_json::Value::as_str)
        .ok_or_else(|| "Missing tag_name".to_string())?;
    let newer = is_newer_version(current_version, tag);
    Ok((tag.to_string(), newer))
}

/// Fetch bytes from a trusted GitHub HTTPS URL, checking every redirect hop & enforcing `max_bytes`.
pub fn fetch_trusted_bytes(
    url: &str,
    max_bytes: usize,
    timeout: Duration,
) -> anyhow::Result<Vec<u8>> {
    let agent = build_secure_agent(timeout);
    let mut current = url.to_string();

    for _ in 0..=MAX_REDIRECTS {
        if !is_trusted_download_url(&current) {
            anyhow::bail!("Blocked untrusted update URL/redirect: {current}");
        }
        let resp = agent
            .get(&current)
            .header(
                "User-Agent",
                concat!("LOQ-RGB-Controller/", env!("CARGO_PKG_VERSION")),
            )
            .call()?;
        let status = resp.status().as_u16();
        if (300..400).contains(&status) {
            let loc = resp
                .headers()
                .get("location")
                .and_then(|v| v.to_str().ok())
                .ok_or_else(|| anyhow::anyhow!("Redirect missing Location header"))?;
            current = loc.to_string();
            continue;
        }
        let mut buf = Vec::new();
        resp.into_body()
            .into_reader()
            .take((max_bytes + 1) as u64)
            .read_to_end(&mut buf)?;
        if buf.len() > max_bytes {
            anyhow::bail!("Download exceeded maximum allowed size ({max_bytes} bytes)");
        }
        return Ok(buf);
    }
    anyhow::bail!("Too many redirects while fetching update")
}
