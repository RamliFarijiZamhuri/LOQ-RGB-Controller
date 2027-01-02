# Security Policy

## Supported Versions

| Version | Supported |
| :--- | :---: |
| `v2.2.x` (Rust) | :white_check_mark: |
| `v2.0.x` / `v2.1.x` (legacy Python) | :x: |
| `< v2.0.0` | :x: |

## Reporting a Vulnerability

Please **do not** open a public GitHub issue for security vulnerabilities (such as auto-updater bypasses, Named Pipe IPC abuse, or privilege/autostart issues).

Instead, use **[GitHub Private Vulnerability Reporting](https://github.com/RamliFarijiZamhuri/LOQ-RGB-Controller/security/advisories/new)** on this repository. Include:
- Affected version (`v2.2.x`) and Windows build
- Clear steps to reproduce or proof of concept
- Potential impact

You can expect an initial response within a few days. Once fixed, a patched release will be published with updated `SHA256SUMS.txt`.

## Verifying Official Downloads

Official installers are published only on [GitHub Releases](https://github.com/RamliFarijiZamhuri/LOQ-RGB-Controller/releases) alongside `SHA256SUMS.txt`. Because builds are currently unsigned open-source binaries, Windows SmartScreen may show a warning on first launch — verify the installer's SHA-256 hash against `SHA256SUMS.txt` or build from source.
