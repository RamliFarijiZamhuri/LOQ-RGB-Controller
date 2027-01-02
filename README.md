<p align="center">
  <img src="assets/app_icon.png" alt="LOQ RGB Controller Logo" width="88" height="88" />
</p>

<h1 align="center">Lenovo LOQ RGB Controller</h1>

<p align="center">
  Control <b>4-Zone RGB</b> &amp; <b>24-Zone LampArray (Beta)</b> keyboards on Lenovo LOQ laptops for Windows.<br />
  <sub>Native Rust + Slint UI, no Administrator rights required, zero firmware modifications.</sub>
</p>

<p align="center">
  <a href="https://github.com/RamliFarijiZamhuri/LOQ-RGB-Controller/releases/latest"><img src="https://img.shields.io/github/v/release/RamliFarijiZamhuri/LOQ-RGB-Controller?style=flat&logo=github&label=version&labelColor=2B2F36" alt="Version" /></a>
  <a href="https://github.com/RamliFarijiZamhuri/LOQ-RGB-Controller/releases/latest"><img src="https://img.shields.io/github/release-date/RamliFarijiZamhuri/LOQ-RGB-Controller?style=flat&logo=github&label=updated&labelColor=2B2F36" alt="Updated" /></a>
  <a href="https://github.com/RamliFarijiZamhuri/LOQ-RGB-Controller/releases"><img src="https://img.shields.io/github/downloads/RamliFarijiZamhuri/LOQ-RGB-Controller/total?style=flat&label=downloads&labelColor=2B2F36" alt="Downloads" /></a>
  <a href="https://github.com/RamliFarijiZamhuri/LOQ-RGB-Controller/actions/workflows/ci.yml"><img src="https://img.shields.io/github/actions/workflow/status/RamliFarijiZamhuri/LOQ-RGB-Controller/ci.yml?branch=main&style=flat&logo=github&label=ci&labelColor=2B2F36" alt="CI Status" /></a>
  <br />
  <img src="https://img.shields.io/badge/platform-Windows%2010%20%7C%2011-0078D6?style=flat&logo=windows11&logoColor=white&labelColor=2B2F36" alt="Platform" />
  <img src="https://img.shields.io/badge/rust-stable-DEA584?style=flat&logo=rust&logoColor=white&labelColor=2B2F36" alt="Rust" />
  <img src="https://img.shields.io/badge/gui-Slint%201.19-2379F4?style=flat&labelColor=2B2F36" alt="GUI" />
  <img src="https://img.shields.io/badge/arch-x64-64748B?style=flat&labelColor=2B2F36" alt="Architecture" />
  <br />
  <a href="https://github.com/RamliFarijiZamhuri/LOQ-RGB-Controller/stargazers"><img src="https://img.shields.io/github/stars/RamliFarijiZamhuri/LOQ-RGB-Controller?style=flat&logo=github&label=stars&labelColor=2B2F36" alt="Stars" /></a>
  <a href="https://github.com/RamliFarijiZamhuri/LOQ-RGB-Controller/issues"><img src="https://img.shields.io/github/issues/RamliFarijiZamhuri/LOQ-RGB-Controller?style=flat&logo=github&label=issues&labelColor=2B2F36" alt="Issues" /></a>
  <img src="https://img.shields.io/badge/modes-24%20built--in-8B5CF6?style=flat&labelColor=2B2F36" alt="Modes" />
  <a href="LICENSE"><img src="https://img.shields.io/github/license/RamliFarijiZamhuri/LOQ-RGB-Controller?style=flat&label=license&labelColor=2B2F36" alt="License" /></a>
</p>

<p align="center">
  <b>English</b> · <a href="README.id.md">Bahasa Indonesia</a> &nbsp;|&nbsp;
  <a href="https://loq-rgb-controller.vercel.app/">Website</a> ·
  <a href="#hardware-compatibility">Compatibility</a> ·
  <a href="https://github.com/RamliFarijiZamhuri/LOQ-RGB-Controller/issues/new?template=3_compatibility_request.yml">Report Hardware</a> ·
  <a href="#troubleshooting">Troubleshooting</a> ·
  <a href="#support">Support</a>
</p>

---

Directly tested on **Lenovo LOQ 15IRX9 (`83DV00A8ID`)** with `ITE Device(8295)` (`VID 0x048D / PID 0xC993`, internal keyboard `PID 0xC996`). **24-Zone LampArray *(Beta)*** support for **Lenovo LOQ Gen 10/11 & Legion 24-Zone** is auto-detected via `DriverManager` over USB HID Feature Reports.

> [!NOTE]
> **Download (`v2.2.1`):** Get **[LOQ-RGB-Controller-v2.2.1-Setup.exe](https://github.com/RamliFarijiZamhuri/LOQ-RGB-Controller/releases/latest)** (`6.00 MB` per-user installer, no Admin required) and `SHA256SUMS.txt` from [GitHub Releases](https://github.com/RamliFarijiZamhuri/LOQ-RGB-Controller/releases) or the [official website](https://loq-rgb-controller.vercel.app/). Upgrading over `v2.0.0` / `v2.1.0` / `v2.2.0` automatically preserves `%APPDATA%\LOQ-RGB-Controller\config.json` and removes legacy Python `_internal` files and old `4-Zone` shortcuts.

> [!WARNING]
> **Avoid conflicts with other RGB software.**
> This app talks directly to the Lenovo ITE USB HID controller (`0x048D`). Running two RGB controllers at the same time causes flickering because both write to the same HID interface.
> - **Lenovo Vantage / Legion Space:** Turn off the built-in RGB profile or background permissions — on **24-Zone (LOQ Gen 10/11 & Legion)**, **completely quit Legion Space** from the system tray / Task Manager (closing its window alone can still hold the keyboard handle). Alternatively, switch to **Lenovo Legion Toolkit** with *Disable Lenovo Vantage*. If you open Vantage/Legion Space, toggle this app to **Off** first with `Ctrl + Alt + Space`.
> - **Third-party RGB tools:** Do not run simultaneously with the RGB module of **Lenovo Legion Toolkit**, **L5P-Keyboard-RGB**, **OpenRGB**, or other ITE HID utilities.
> - **Windows Dynamic Lighting:** On 24-Zone (`0x0059`) models, **Legion Space** can place `Legion Lighting Controller` above `Dynamic Lighting Background Controller` under `Settings → Personalization → Dynamic Lighting → Background light control`. Keeping `Dynamic Lighting Background Controller` at **#1** still works even with Dynamic Lighting **On** (the app also auto-promotes it on startup / **Reconnect**). Turning Dynamic Lighting **Off** remains the safest fallback if colors flicker or revert to Windows effects while idle.
> - **`Fn + Space` shortcut:** Avoid pressing `Fn + Space` (Lenovo EC shortcut) while this app is running; use `Ctrl + Alt + Space` instead.

---

## Screenshots

<p align="center">
  <img src="docs/screenshots/dashboard-full.jpg" alt="LOQ RGB Controller Main Dashboard" width="760" />
  <br />
  <sub><b>Main dashboard (Storm Grey Matte).</b> 24-mode grid, profiles, static zone presets, and shortcut keycaps on the left; live LOQ keyboard preview, controls, and background utilities on the right; controller status and update button at top right.</sub>
</p>

| 24 Modes, Profiles `1–4`, & Shortcut Keycaps | Live Preview `24→4` Zones, Controls, & Utilities |
| :---: | :---: |
| <img src="docs/screenshots/modes-and-profiles.jpg" alt="24-Mode Grid, Profile Tabs, and Static Zone Presets" width="460" /> | <img src="docs/screenshots/live-preview-controls.jpg" alt="Live Preview, Controls, and Background Utilities" width="230" /> |
| Save 4 profiles + `Off`, themed click animations & glow on each card, `★` favorites, per-mode options (`Static zones`, `Sync all`, presets), and shortcut keycaps. | Live 60 FPS LOQ keyboard preview (`Z1–Z4`), per-mode `Brightness`/`Speed` `1–4`, `Smoothness`, `Refresh rate`, 4 palettes, `Auto-start` / `Tray icon`, and `Hide` / `Quit`. |

> *Screenshots show the Storm Grey Matte layout shared across `v2.1.0` and native Rust `v2.2.0`.*

---

## Hardware Compatibility

This app does not hardcode a single Product ID. `DriverManager` scans two Lenovo ITE HID interfaces (`VID 0x048D`) on startup:

1. **24-Zone LampArray (priority 1):** `Usage Page 0x0059`, `Usage 0x0001` (standard 65-byte USB-IF HID LampArray protocol for LOQ Gen 10/11 and Legion 24-Zone).
2. **4-Zone ITE (priority 2):** `PID 0xC9xx`, `Usage Page 0xFF89`, `Usage 0x00CC` (33-byte `0xCC 0x16` protocol for LOQ Gen 8/9, Legion 4-Zone, and IdeaPad Gaming 3).

### Support matrix

| Laptop Series | Generation | Status | Notes |
| :--- | :---: | :---: | :--- |
| **Lenovo LOQ 15IRX9** (`83DV00A8ID`) | Gen 9 (2024) | **Directly Tested** | **Primary reference unit** (Windows 11 Home Build `26300`, `ITE Device(8295)` `VID 0x048D / PID 0xC993`, internal keyboard `PID 0xC996`). Both Python `v2.0.0` and Rust `v2.2.0` verified on hardware (all 24 modes, Raw Input isolation, global hotkeys, and brightness scaling). |
| **Lenovo LOQ Gen 8** (`15IRH8`, `15APH8`, `16IRH8`, `16APH8`) | Gen 8 (2023) | Expected Compatible *(Untested)* | **4-Zone RGB** SKUs only (not *White Backlight*) with ITE controller (`VID 0x048D`, `PID 0xC9xx`, `0xFF89/0x00CC`, `0xCC 0x16` protocol). PID is detected automatically. |
| **Other Lenovo LOQ Gen 9** (`15AHP9`, `15ARP9`, `15IAX9` 4-Zone) | Gen 9 (2024) | Expected Compatible *(Untested)* | **4-Zone RGB** SKUs only (some `15IAX9` SKUs ship with *White Backlight*; check your SKU/PSREF). |
| **Lenovo LOQ Gen 10 & Gen 11 (24-Zone RGB)** (`15IRX10`, `17IRX10`, `15AHP10`, `15AHP11` 24-Zone) | Gen 10–11 (2025–2026) | **Beta *(15IRX10 Confirmed)*** | Uses `LampArray` (`VID 0x048D`, `Usage Page 0x0059 / Usage 0x0001`). **User-confirmed working (`15IRX10`).** Includes `28/14 ms` MCU pacing, D3-wake retry, and `WindowsLighting` auto-promotion. Completely quit **Legion Space** and place `Dynamic Lighting Background Controller` above `Legion Lighting Controller` (or turn *Windows Dynamic Lighting* **Off** if it still conflicts). |
| **Lenovo Legion 24-Zone RGB** (LampArray `0x0059/0x0001` SKUs) | Gen 10+ (2025–2026) | **Beta *(User-Reported)*** | Uses the same `LampArray` (`VID 0x048D`, `Usage Page 0x0059 / Usage 0x0001`) protocol as LOQ 24-Zone. **User-confirmed working when `Dynamic Lighting Background Controller` is set to #1; auto-promotes `WindowsLighting` on startup / Reconnect.** Completely quit **Legion Space**. *(Per-Key Spectrum SKUs are separate — see below.)* |
| **Lenovo Legion 4-Zone RGB** (`Legion 5`, `Legion 5 Pro`, `Legion Slim 5` 4-Zone) | Gen 6–9 | Expected Compatible *(Untested)* | 4-Zone SKUs using the standard Lenovo ITE controller (`VID 0x048D`, `PID 0xC9xx`, `0xFF89/0x00CC`). |
| **Lenovo IdeaPad Gaming 3 4-Zone RGB** | Gen 6–7 | Expected Compatible *(Untested)* | 4-Zone RGB SKUs using the ITE controller (`VID 0x048D`, `PID 0xC9xx`, `0xFF89/0x00CC`). |

### Not currently supported

- **1-Zone RGB, White Backlight, and LOQ Essential.** Includes **1-Zone RGB** SKUs (`LOQ 15AHP11` 1-Zone variant), **`LOQ Essential 15IAX9E`**, **`LOQ Essential 15IRX11`**, and all white-only or non-backlit keyboards.
- **Lenovo Legion Per-Key RGB (Spectrum 960-byte).** Uses a different 960-byte Spectrum protocol (`0x03C0`); deferred as optional post-`v2.2.0` work pending `--diagnose` reports and physical test hardware.
- **Non-Lenovo RGB laptops** (**ASUS TUF / ROG**, **Acer Nitro / Predator**, **MSI**, **HP Victus / Omen**, **Gigabyte**, etc.). The strict `VID 0x048D` filter prevents sending packets to other vendors' hardware.

> [!TIP]
> To check if your laptop is supported, run `--diagnose`:
> - **CMD:** `"%LOCALAPPDATA%\Programs\LOQ-RGB-Controller\LOQ-RGB-Controller.exe" --diagnose`
> - **PowerShell:** `& "$env:LOCALAPPDATA\Programs\LOQ-RGB-Controller\LOQ-RGB-Controller.exe" --diagnose`
>
> Then open `%APPDATA%\LOQ-RGB-Controller\loq-rgb-diagnose.txt` (`C:\Users\<Username>\AppData\Roaming\LOQ-RGB-Controller\loq-rgb-diagnose.txt`) in File Explorer and paste its contents into a [Hardware Compatibility Report](https://github.com/RamliFarijiZamhuri/LOQ-RGB-Controller/issues/new?template=3_compatibility_request.yml).

---

## What's New in v2.2.0 / v2.2.1 (Native Rust Rewrite)

- **`v2.2.1` CLI output fix:** Attaches to the parent Windows console (`AttachConsole`) when running `--diagnose`, `--smoke-test`, `--demo`, or `--probe-sensors`, so diagnostic output prints directly in CMD/PowerShell while normal GUI launch stays windowless.

- **Native Rust + Slint UI:** Software-rendered Slint 1.19 (`renderer-software`, no dGPU wake-up), lazy GUI allocation on `--minimized`, paused preview timer when hidden, and Windows SChannel TLS (`ureq` without `aws-lc-rs`/`ring`/`rustls`).
- **Smaller binary:** **`6.00 MB`** Inno Setup LZMA2 installer (~`14.7 MB` installed on disk including uninstaller, vs `~100+ MB` for the legacy Python build).
- **Independent per-mode settings:** `Brightness`, `Speed`, `Smoothness`, `Refresh rate`, and `Palette` are now saved per mode under `config.json["mode_settings"]` (bars default to full on first open; top-level keys stay synced for clean rollback to Python `v2.0.0`/`v2.1.0`).
- **Smoother animations & UI polish:** Brightened `Quantum Ripple` for both 4-Zone & 24-Zone, continuous loop-wrap color transitions in `Dual Clash`/`Heartbeat`/`Step Ladder`, click-only glow on `ModeCard` (0% idle CPU), rotating **Reconnect** icon, single-row flexible presets, Per-Monitor V2 DPI + mixed-DPI drag guard (`winit#4041`), live preview/layout during resize, non-blocking async color picker (`ChooseColorW`), live telemetry status text (`CPU/RAM`, `WPM`, `Keys`), brightness-synced preview/pill, and header hover tooltip for `DYNAMIC_LIGHTING_HINT`.
- **Hardened IPC, Raw Input, & auto-updater:** Replaced TCP `127.0.0.1:49152` with a Windows **Named Pipe** (`\\.\pipe\LOQ-RGB-Controller-IPC-v1`, `PIPE_REJECT_REMOTE_CLIENTS` + `500 ms` read timeout) supporting `--cmd on|off|toggle|show`, `--mode`, and `--profile`. Added 1-click repo-locked SHA-256 auto-update with `%` progress, atomic write + old-installer cleanup, 2-hour background re-check cooldown, retryable label, GitHub browser fallback, and automatic Raw Input `hDevice` cache eviction on USB unplug/wake.
- **24-Zone `WindowsLighting` auto-promotion & clearer `--diagnose`:** Ported from `dev` (`153da89`, `242328d`) — automatically promotes `WindowsLighting` to slot #1 in HKCU (no Admin) and retries once on startup / **Reconnect** / sleep-wake if 24-Zone LampArray is blocked, and instructs users to copy `%APPDATA%\LOQ-RGB-Controller\loq-rgb-diagnose.txt` after `--diagnose`.
- **External `.py` plugins discontinued:** Removed in `v2.2.0` to eliminate embedded interpreter bloat and arbitrary Python code execution. Use built-in modes, profiles, and custom colors/presets instead.

---

## Key Features

- **ITE hardware auto-detection (`VID 0x048D`).** `DriverManager` probes **24-Zone LampArray** (`0x0059/0x0001`) first, then **4-Zone ITE** (`PID 0xC9xx`, `0xFF89/0x00CC`), with `28 ms` (Multi) / `14 ms` (Range) MCU pacing and `25 ms` USB D3-wake retry after `≥ 2 s` idle.
- **Native 24-Zone & `24 → 4` downsampling.** All 24 modes render on a 24-zone virtual canvas: sent 1:1 on 24-Zone hardware or averaged in groups of 6 on 4-Zone hardware. Adjustable live refresh rate (`15 / 30 / 45 / 60 FPS`), exponential smoothing, and frame-diffing.
- **Internal keyboard only (`Win32 Raw Input`).** **Ripple Type** and **WPM Heatmap** filter `hDevice` (`\ACPI#` / `VID_048D`) so external USB/Bluetooth keyboards are ignored, suppress `Ctrl+Alt` global shortcuts, and automatically re-claim Raw Input after `winit` initializes.
- **Native global shortcuts (`RegisterHotKey`).** Runs on a dedicated `GetMessageW` thread with `MOD_NOREPEAT`, staying responsive while hidden in the background.
- **Silent background, toggleable tray, & Named Pipe IPC.** Hidden with no taskbar or tray icon by default (`--minimized`, `X`, or `Hide`), with an optional `Tray icon` toggle (left-click toggles hide/show, right-click opens quick menu). Launching a second instance forwards commands over `\\.\pipe\LOQ-RGB-Controller-IPC-v1`.
- **1-click auto-updater (SHA-256).** Silent 2-hour cooldown check on open/restore plus manual **`Check Update`** button. Downloads `Setup.exe` + `SHA256SUMS.txt` over Windows SChannel TLS with strict GitHub URL whitelist, per-hop redirect guard, size caps (`64 KB` / `150 MB`), and constant-time SHA-256 verification.
- **True Hardware Off & safe brightness (`1–4`).** Levels `1–4` (`25% / 50% / 75% / 100%`) use software RGB scaling (`round_ties_even`). When **Off** or **Ripple Type** is idle, the driver sends a true Hardware Off report.
- **Sleep/Wake auto-reconnect & persistent config.** Detects resume via `WM_POWERBROADCAST` or frame gap `> 1 s`. Saves atomically to `%APPDATA%\LOQ-RGB-Controller\config.json` (preserving unknown/Python fields and keeping a `.bak` on migration). `Start with Windows` uses Task Scheduler `ONLOGON` (`LOQ-RGB-Controller-AutoStart`) with `HKCU\...\Run` (`LOQ-RGB-Controller`) fallback.

---

## Built-in Lighting Modes (24 Modes)

| # | Mode | Canvas | Description |
| :-: | :--- | :---: | :--- |
| 1 | **Static** | 4-Zone | Custom solid color per zone (`Z1–Z4` swatches), *Sync all*, and 6 quick presets. |
| 2 | **Smooth Wave** | 24-Zone | Color wave (`Left → Right` / `Right → Left`) following the active palette. |
| 3 | **Cyberpunk Wave** | 24-Zone | Neon wave sweeping Cyan → Electric Blue → Ultraviolet → Hot Magenta. |
| 4 | **Ripple Type** | 24-Zone | Internal keyboard reactive ripples with optional *Idle glow*, palette/accent toggle, and live key counter. |
| 5 | **Pulse & Scanner** | 24-Zone | **Pulse Center** and **Cylon Scanner** sub-modes with palette/accent toggle. |
| 6 | **Aurora & Rain** | 24-Zone | **Aurora Borealis** and **Raindrop Shimmer** sub-modes. |
| 7 | **Screen Ambilight** | 4-Zone | Samples 4 vertical screen strips via Windows GDI (`StretchBlt`, zero dGPU wake-up in Hybrid mode) + *Vibrance* slider. |
| 8 | **System Monitor** | 4-Zone | **CPU** load on Zones 1–2 and **RAM** load on Zones 3–4 via Win32 (`GetSystemTimes` / `GlobalMemoryStatusEx`) + live status readout. |
| 9 | **Breathing Glow** | 24-Zone | Gamma-curved palette/accent fade cycling cleanly at the dimmest point. |
| 10 | **WPM Heatmap** | 24-Zone | Live internal keyboard typing speed shifting Cool Blue → Green → Orange → Red + live WPM readout. |
| 11 | **Campfire** | 24-Zone | Warm red, orange, and yellow ember flicker. |
| 12 | **Lightning Storm** | 24-Zone | Dark storm base with sharp white-cyan lightning strikes. |
| 13 | **Heartbeat** | 24-Zone | Double-pulse rhythm radiating from the center with continuous palette drift. |
| 14 | **Matrix Pulse** | 24-Zone | Digital pulse streams across all 24 zones (palette or custom accent). |
| 15 | **Starlight** | 24-Zone | Dark sky base with soft random star twinkles. |
| 16 | **Police Strobe** | 24-Zone | Alternating emergency strobe across Zones 1–2 (red) and Zones 3–4 (blue). |
| 17 | **Glitch Cyber** | 24-Zone | Calm base color punctuated by quick random neon glitch flashes. |
| 18 | **Party Burst** | 24-Zone | Energetic random zone color bursts scaled by Speed. |
| 19 | **Meteor Shower** | 24-Zone | Bright meteors streaking across 24 zones with fading trails. |
| 20 | **Dual Clash** | 24-Zone | Two opposing orbs collide at the center and rebound (2 custom colors + *Sync both*, or continuous palette drift). |
| 21 | **Music Visualizer** | 24-Zone | Read-only WASAPI system audio peak meter (`Center Out` / `Left → Right`, 4 custom zone colors + *Sync all* + presets, zero mic access). |
| 22 | **Color Cycle** | 24-Zone | Smooth whole-keyboard hue cycle through the active palette. |
| 23 | **Quantum Ripple** | 24-Zone | Brightened harmonic interference ripples tuned for both 4-Zone and 24-Zone keyboards. |
| 24 | **Step Ladder** | 24-Zone | Smoothstep climbing wave (4 custom zone colors + *Sync all* + presets, or continuous palette drift). |

> **Screen Ambilight notes:** Uses Windows GDI capture with no GPU context, so it does not wake the dGPU in Hybrid/Optimus mode (in dGPU-only/MUX mode or external displays wired to the dGPU, it reads the active dGPU framebuffer). Known GDI limits: primary monitor only, DRM-protected content or some exclusive-fullscreen games may appear black, and Windows HDR is not tone-mapped.

---

## Global Keyboard Shortcuts (Win32 `RegisterHotKey`)

Shortcuts stay active while the GUI is hidden (`X` / `Hide` / `--minimized`) and support rapid taps while holding `Ctrl + Alt`:

| Shortcut | Action |
| :--- | :--- |
| `Ctrl + Alt + Space` | With `>= 2` starred favorites (★): cycles **Favorites → Off → first Favorite**. With `< 2` favorites: cycles **all 24 modes → Off → Static**. |
| `Ctrl + Alt + ↑` | Increase **Brightness** (+1, levels `1–4`) for the active mode. |
| `Ctrl + Alt + ↓` | Decrease **Brightness** (-1, levels `1–4`) for the active mode. |

To exit the background process completely, click **`Quit`** at the bottom right (or right-click tray → **Quit**).

---

## Project Layout

```text
loq-rgb-controller/
├── Cargo.toml                  # Release profile: opt-level="z", lto, codegen-units=1, strip, panic="abort"
├── build.rs                    # Compiles Slint UI from ui/main.slint
├── ui/
│   ├── controls.slint          # Keycap, SlidingSegBar, PillBtn, PaletteBtn, ToggleSwitch, SwatchBtn, StormSlider
│   ├── mode_card.slint         # ModeCard with 24-mode click FX & click-only soft glow
│   ├── deck_preview.slint      # Miniature LOQ 15IRX9 24->4 keyboard preview (read-only)
│   └── main.slint              # MainWindow (Storm Grey Matte 2/3-col responsive layout)
├── src/
│   ├── main.rs                 # CLI, Per-Monitor V2 DPI, single-instance guard, lazy GUI bootstrap, preview loop
│   ├── ui_wiring.rs            # Slint callbacks, 2h background update check & 1-click installer flow
│   ├── app_state.rs            # SharedStatus, per-mode settings, presets, Python-compatible config helpers
│   ├── config.rs               # Atomic config.json persistence + #[serde(flatten)] unknown-field retention
│   ├── diagnose.rs             # Read-only --diagnose HID report
│   ├── log.rs                  # Daily rotating tracing logs under %APPDATA%\LOQ-RGB-Controller\logs
│   ├── updater.rs              # SChannel HTTPS, repo-locked URL/redirect guards, atomic SHA-256 installer
│   ├── tests.rs                # Unit tests (15 tests: drivers, modes, config, updater, IPC, autostart)
│   ├── drivers/                # HidTransport trait + MockTransport, ite_4zone, lamparray_24zone, DriverManager
│   ├── engine/                 # RgbEngine (24->4, smoothing, diffing), runner thread, palettes
│   ├── modes/                  # mod.rs, wave.rs, reactive.rs, effects/ (11 standalone mode files)
│   └── platform/               # ambilight, audio, autostart, hotkeys, ipc, power, raw_input, sysmon, win_shell
├── installer/
│   └── LOQ-RGB-Setup.iss       # Inno Setup 6 per-user Rust installer (cleans legacy _internal on upgrade)
├── docs/
│   └── screenshots/            # Dashboard preview screenshots
├── .github/workflows/
│   ├── ci.yml                  # fmt, clippy, check, test & Inno Setup preview artifact
│   └── release.yml             # Auto-release on v*.*.* tag push & manual dispatch (Setup.exe + SHA256SUMS.txt)
└── assets/                     # App icon (.ico/.png) & bundled Montserrat fonts
```

---

## Hardware Protocol

### 4-Zone (USB HID 33-Byte Feature Report)

Target: `VID 0x048D`, `PID 0xC9xx`, `Usage Page 0xFF89`, `Usage 0x00CC` (`send_feature_report`).

| Byte Index | Active | Hardware Off | Description |
| :---: | :---: | :---: | :--- |
| `0` | `0xCC` | `0xCC` | Report ID |
| `1` | `0x16` | `0x16` | RGB Control Header |
| `2` | `0x01` | `0x00` | Mode (`0x01` = software-driven Static, `0x00` = Off) |
| `3` | `0x01`–`0x04` | `0x01` | Speed level (`1–4`, default `4`) |
| `4` | `0x02` | `0x00` | Hardware Brightness (locked to `0x02` High; levels 1–4 scaled in RGB `25/50/75/100%`) |
| `5..16` | `12 RGB bytes` | `0x00` | `Z1_R, Z1_G, Z1_B, ..., Z4_R, Z4_G, Z4_B` (integer `0–255`) |
| `17..32` | `0x00` | `0x00` | Zero padding |

### 24-Zone (USB-IF HID LampArray 65-Byte Feature Report — Beta)

Target: `VID 0x048D`, `Usage Page 0x0059`, `Usage 0x0001`.

- **Control (`0x06`, 2 bytes):** `[0x06, 0x00]` acquires host control (disables firmware autonomous mode).
- **Range Update (`0x05`, 65 bytes):** Single packet for solid colors or *Turn Off* (`start=0`, `end=23`, `R, G, B, 0x01`).
- **Multi Update (`0x04`, 3 × 65 bytes):** Three packets × 8 zones (`0..7`, `8..15`, `16..23`) with `commit_flag=0x01` on the third packet for independent 24-zone animations.

---

## Building & Running from Source (Rust)

### Prerequisites
- **Windows 10 / 11 (64-bit)** with MSVC Build Tools (`link.exe` / C++ desktop workload).
- **Rust stable** (`rustup`).

### 1. Run checks & unit tests
```powershell
cargo fmt --check
cargo clippy --all-targets -- -D warnings
cargo test
```

### 2. Build & run
```powershell
# Build optimized native binary
cargo build --release

# Show GUI (or restore running instance)
.\target\release\loq-rgb-controller.exe

# Start silently in background (lazy GUI allocation)
.\target\release\loq-rgb-controller.exe --minimized

# CLI controls (forwarded via Named Pipe IPC)
.\target\release\loq-rgb-controller.exe --cmd on
.\target\release\loq-rgb-controller.exe --cmd off
.\target\release\loq-rgb-controller.exe --cmd toggle
.\target\release\loq-rgb-controller.exe --profile profile_2
.\target\release\loq-rgb-controller.exe --mode breathing_glow

# Hardware & sensor diagnostics (saves report to %APPDATA%\LOQ-RGB-Controller\loq-rgb-diagnose.txt)
.\target\release\loq-rgb-controller.exe --diagnose
.\target\release\loq-rgb-controller.exe --smoke-test
.\target\release\loq-rgb-controller.exe --probe-sensors
```

### 3. Build Windows Installer (`Setup.exe`, per-user without Admin)
Requires [Inno Setup 6](https://jrsoftware.org/isinfo.php):
```powershell
& "C:\Program Files (x86)\Inno Setup 6\ISCC.exe" `
  /DMyAppVersion=2.2.1 `
  "/DSourceExe=$(Resolve-Path target\release\loq-rgb-controller.exe)" `
  installer\LOQ-RGB-Setup.iss
```
Output: `dist\LOQ-RGB-Controller-v2.2.1-Setup.exe`. Upgrading over Python `v2.0.0`/`v2.1.0` automatically removes stale `{app}\_internal\` files while preserving `%APPDATA%\LOQ-RGB-Controller\config.json`.

> Because binaries are not signed with a paid Authenticode certificate, Windows SmartScreen may show a warning on first launch. Verify file integrity with `SHA256SUMS.txt` or build from source.

---

## Troubleshooting

- **Windows SmartScreen ("Windows protected your PC"):** Click **More info → Run anyway** (unsigned open-source build), or verify the download against `SHA256SUMS.txt`.
- **Flickering or fighting colors:** Disable RGB effects in **Lenovo Vantage** / **Legion Space**, keep **Dynamic Lighting Background Controller** at **#1** under `Settings → Personalization → Dynamic Lighting → Background light control`, or turn **Windows Dynamic Lighting** **Off**.
- **HID device not detected / 24-Zone fails to connect:** Hover the status badge in the top-right header to see the error tooltip, or run `--diagnose`, then open `%APPDATA%\LOQ-RGB-Controller\loq-rgb-diagnose.txt` and copy its contents into a GitHub Issue. On **24-Zone (LOQ Gen 10/11 & Legion)** models, **completely quit Legion Space** (system tray / Task Manager) and click the refresh button in the header (it automatically promotes **Dynamic Lighting Background Controller** back to **#1**); if it still fails, manually drag **Dynamic Lighting Background Controller** above **Legion Lighting Controller** or turn **Windows Dynamic Lighting** **Off**.
- **Debugging reactive modes / Raw Input:** Check daily rotating logs in `%APPDATA%\LOQ-RGB-Controller\logs\loq-rgb.log.*` — the app logs detected keyboard paths (`INTERNAL` vs `EXTERNAL`) and updater/HID status.
- **Window does not reopen:** Launching the executable again sends `SHOW` over the Named Pipe (`\\.\pipe\LOQ-RGB-Controller-IPC-v1`) to restore the existing window.

---

## Support

This project is free and open-source. If it's been useful on your laptop, you're welcome to leave a tip or support future updates:

- **SociaBuzz:** [sociabuzz.com/farraway/tribe](https://sociabuzz.com/farraway/tribe) *(international & Indonesia — cards, Apple/Google Pay, PayPal, QRIS, e-wallets)*
- **Saweria:** [saweria.co/FarrAway](https://saweria.co/FarrAway) *(Indonesia — QRIS, e-wallets, local bank transfer)*
- **Non-monetary:** Star the repo, report bugs, or share a `--diagnose` report from another model

You can also use the **Sponsor** button at the top of the repository page.

---

## Disclaimer & License

- This app controls keyboard backlighting using standard USB HID software reports and does not modify EC/keyboard firmware. Use at your own risk.
- Licensed under the **[GNU GPLv3](LICENSE)** — free to use, modify, and share as long as derivatives remain open-source under the same license. *(Prior releases `v1.0.0 – v2.0.0-beta.1` were released under MIT.)*
