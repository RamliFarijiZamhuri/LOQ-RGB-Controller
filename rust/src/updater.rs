//! Secure GitHub Releases auto-updater:
//! - Strict HTTPS URL whitelist + manual per-hop redirect guard (Windows SChannel TLS)
//! - Size caps (`64 KB` checksums/metadata, `150 MB` installer)
//! - Exact Python-compatible `SHA256SUMS.txt` parser & constant-time SHA-256 verification
//! - Two embedded public key slots + soft-fail signature hook (populated at Fase 6 release).

use std::io::Read;
use std::os::windows::process::CommandExt;
use std::path::{Path, PathBuf};
use std::process::Command;
use std::time::Duration;

use sha2::{Digest, Sha256};

const CREATE_NEW_PROCESS_GROUP: u32 = 0x0000_0200;
const DETACHED_PROCESS: u32 = 0x0000_0008;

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
    #[allow(dead_code)]
    Valid,
    InvalidSoftFail(String),
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct UpdateInfo {
    pub tag: String,
    pub installer_name: String,
    pub installer_url: String,
    pub checksums_url: String,
    pub sig_url: Option<String>,
    pub release_url: String,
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

/// Extract validated release assets matching Python `v2.1.0` contract (`*-Setup.exe` + `SHA256SUMS.txt`).
pub fn parse_release_update_info(json: &serde_json::Value) -> Option<UpdateInfo> {
    let tag = json.get("tag_name")?.as_str()?.trim().to_string();
    let assets = json.get("assets")?.as_array()?;
    let mut installer: Option<(String, String)> = None;
    let mut checksums_url: Option<String> = None;
    let mut sig_url: Option<String> = None;

    for asset in assets {
        let Some(raw_name) = asset.get("name").and_then(serde_json::Value::as_str) else {
            continue;
        };
        let Some(url) = asset
            .get("browser_download_url")
            .and_then(serde_json::Value::as_str)
        else {
            continue;
        };
        if !is_trusted_download_url(url) {
            continue;
        }
        let Some(safe_name) = Path::new(raw_name)
            .file_name()
            .map(|n| n.to_string_lossy().into_owned())
        else {
            continue;
        };
        if safe_name != raw_name {
            continue;
        }
        let lower = safe_name.to_ascii_lowercase();
        if lower.ends_with("-setup.exe") {
            installer = Some((safe_name, url.to_string()));
        } else if lower == "sha256sums.txt" {
            checksums_url = Some(url.to_string());
        } else if lower == "sha256sums.txt.minisig" {
            sig_url = Some(url.to_string());
        }
    }

    let (installer_name, installer_url) = installer?;
    let release_url = json
        .get("html_url")
        .and_then(serde_json::Value::as_str)
        .filter(|u| u.starts_with("https://github.com/"))
        .map(str::to_string)
        .unwrap_or_else(|| format!("https://github.com/{DEFAULT_REPO}/releases/latest"));
    Some(UpdateInfo {
        tag,
        installer_name,
        installer_url,
        checksums_url: checksums_url?,
        sig_url,
        release_url,
    })
}

/// Check the latest GitHub Release with strict size cap (`64 KB`) and zero redirects.
pub fn check_latest_github_release(
    current_version: &str,
) -> Result<(String, Option<UpdateInfo>), String> {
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
    if !is_newer_version(current_version, tag) {
        return Ok((tag.to_string(), None));
    }
    let info = parse_release_update_info(&json)
        .ok_or_else(|| "Release missing trusted Setup.exe or SHA256SUMS.txt".to_string())?;
    Ok((tag.to_string(), Some(info)))
}

pub fn updates_dir() -> PathBuf {
    let base = std::env::var_os("LOCALAPPDATA")
        .map(PathBuf::from)
        .unwrap_or_else(std::env::temp_dir);
    base.join("LOQ-RGB-Controller").join("Updates")
}

/// Download `SHA256SUMS.txt` and installer with percentage progress callbacks, verify SHA-256
/// (constant-time) & optional soft-fail signature, and write to `%LOCALAPPDATA%\LOQ-RGB-Controller\Updates`.
pub fn download_and_verify_installer(
    info: &UpdateInfo,
    on_progress: impl Fn(u8),
) -> anyhow::Result<PathBuf> {
    if !is_trusted_download_url(&info.installer_url)
        || !is_trusted_download_url(&info.checksums_url)
    {
        anyhow::bail!("Release contains untrusted update URL");
    }
    let safe_name = Path::new(&info.installer_name)
        .file_name()
        .ok_or_else(|| anyhow::anyhow!("Invalid installer filename"))?;
    let sums_bytes = fetch_trusted_bytes(
        &info.checksums_url,
        MAX_CHECKSUMS_BYTES,
        Duration::from_secs(15),
    )?;
    let sums_text = String::from_utf8(sums_bytes)?;
    let expected = parse_sha256sums(&sums_text, &safe_name.to_string_lossy())
        .ok_or_else(|| anyhow::anyhow!("Installer hash missing from SHA256SUMS.txt"))?;

    let sig_text = match &info.sig_url {
        Some(url) if is_trusted_download_url(url) => {
            fetch_trusted_bytes(url, MAX_CHECKSUMS_BYTES, Duration::from_secs(10))
                .ok()
                .and_then(|b| String::from_utf8(b).ok())
        }
        _ => None,
    };
    match verify_signature_soft_fail(sums_text.as_bytes(), sig_text.as_deref()) {
        SignatureStatus::Valid | SignatureStatus::NotConfigured => {}
        SignatureStatus::MissingSignature => {
            tracing::warn!("SHA256SUMS.txt signature missing (soft-fail in v2.3.0)");
        }
        SignatureStatus::InvalidSoftFail(reason) => {
            tracing::warn!("SHA256SUMS.txt signature invalid (soft-fail in v2.3.0): {reason}");
        }
    }

    let installer_bytes = fetch_trusted_bytes_with_progress(
        &info.installer_url,
        MAX_INSTALLER_BYTES,
        Duration::from_secs(60),
        on_progress,
    )?;
    let actual = sha256_hex(&installer_bytes);
    if !constant_time_eq(&actual, &expected) {
        anyhow::bail!("SHA-256 mismatch for downloaded installer");
    }

    let dir = updates_dir();
    std::fs::create_dir_all(&dir)?;
    let dest = dir.join(safe_name);
    std::fs::write(&dest, &installer_bytes)?;
    Ok(dest)
}

/// Open a trusted GitHub release URL in the default browser as a fallback when auto-update fails.
pub fn open_release_url(url: &str) {
    if !url.starts_with("https://github.com/") {
        return;
    }
    let _ = Command::new("rundll32")
        .args(["url.dll,FileProtocolHandler", url])
        .spawn();
}

/// Launch the verified Inno Setup installer detached with Python-compatible silent upgrade flags.
pub fn launch_installer_silent(installer_path: &Path) -> anyhow::Result<()> {
    Command::new(installer_path)
        .args(["/SILENT", "/CLOSEAPPLICATIONS", "/RELAUNCH=1"])
        .creation_flags(DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP)
        .spawn()?;
    Ok(())
}

/// Fetch bytes from a trusted GitHub HTTPS URL, checking every redirect hop & enforcing `max_bytes`.
pub fn fetch_trusted_bytes(
    url: &str,
    max_bytes: usize,
    timeout: Duration,
) -> anyhow::Result<Vec<u8>> {
    fetch_trusted_bytes_with_progress(url, max_bytes, timeout, |_| {})
}

fn fetch_trusted_bytes_with_progress(
    url: &str,
    max_bytes: usize,
    timeout: Duration,
    on_progress: impl Fn(u8),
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
        let total = resp
            .headers()
            .get("content-length")
            .and_then(|v| v.to_str().ok())
            .and_then(|s| s.parse::<u64>().ok())
            .unwrap_or(0);
        let mut reader = resp.into_body().into_reader().take((max_bytes + 1) as u64);
        let mut buf = Vec::new();
        let mut chunk = [0u8; 64 * 1024];
        let mut last_pct: u8 = 255;
        loop {
            let n = reader.read(&mut chunk)?;
            if n == 0 {
                break;
            }
            buf.extend_from_slice(&chunk[..n]);
            if buf.len() > max_bytes {
                anyhow::bail!("Download exceeded maximum allowed size ({max_bytes} bytes)");
            }
            if let Some(pct) = (buf.len() as u64 * 100)
                .checked_div(total)
                .map(|p| p.min(100) as u8)
            {
                if pct != last_pct {
                    last_pct = pct;
                    on_progress(pct);
                }
            }
        }
        return Ok(buf);
    }
    anyhow::bail!("Too many redirects while fetching update")
}
