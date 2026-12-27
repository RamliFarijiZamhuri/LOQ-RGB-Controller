# Auto-Updater Key Management & Rotation

This guide covers offline signing keys for `SHA256SUMS.txt` in the Rust release (`v2.3.0+`).
**Never commit private keys to Git or upload them to CI secrets.**

## 1. Generate Primary & Backup Keys (Offline)

Using [minisign](https://jedisct1.github.io/minisign/) on an offline machine:

```powershell
minisign -G -p primary.pub -s primary.key
minisign -G -p backup.pub -s backup.key
```

Store `primary.key` and `backup.key` on **at least 2 separate encrypted offline drives** in different physical locations. Keep `backup.key` unused unless `primary.key` is lost or compromised.

## 2. Embed Both Public Keys in the Binary

Copy the public key strings from `primary.pub` and `backup.pub` into `rust/src/updater.rs`:

```rust
pub const PRIMARY_PUBKEY: &str = "RW...";
pub const BACKUP_PUBKEY: &str = "RW...";
```

In `v2.3.0`, signature checks run in **soft-fail** mode (SHA-256 remains mandatory; missing/invalid signatures only log a warning). Hard-fail can be enabled in a follow-up minor release once signing runs smoothly.

## 3. Sign a Release Locally

After downloading `SHA256SUMS.txt` from the draft release:

```powershell
minisign -Sm SHA256SUMS.txt -s primary.key
```

Upload `SHA256SUMS.txt.minisig` as an **extra** asset on the GitHub Release (Python `v2.1.0` ignores extra assets and only reads `*-Setup.exe` + `SHA256SUMS.txt`).

## 4. Rotating When Primary Key Is Lost or Compromised

1. Generate a new replacement keypair offline (`new.pub`, `new.key`).
2. Update `rust/src/updater.rs`: replace the compromised/lost slot while keeping the valid `BACKUP_PUBKEY`.
3. Sign the transition release's `SHA256SUMS.txt` using `backup.key` so existing users verify seamlessly.
4. Once users have upgraded, promote the new key to `PRIMARY_PUBKEY` and store a fresh offline `backup.key`.

## 5. Emergency Fallback

If auto-update is ever disrupted, users can download `LOQ-RGB-Controller-vX.Y.Z-Setup.exe` manually from GitHub Releases and verify its hash:

```powershell
Get-FileHash .\LOQ-RGB-Controller-vX.Y.Z-Setup.exe -Algorithm SHA256
```
