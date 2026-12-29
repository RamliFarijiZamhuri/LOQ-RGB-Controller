<p align="center">
  <img src="assets/app_icon.png" alt="LOQ RGB Controller Logo" width="88" height="88" />
</p>

<h1 align="center">Lenovo LOQ RGB Controller</h1>

<p align="center">
  Control <b>4-Zone RGB</b> &amp; <b>24-Zone LampArray (Beta)</b> keyboards on Lenovo LOQ laptops for Windows.<br />
  <sub>Lightweight, no Administrator rights required, zero firmware modifications.</sub>
</p>

<p align="center">
  <a href="https://github.com/RamliFarijiZamhuri/LOQ-RGB-Controller/releases/latest"><img src="https://img.shields.io/github/v/release/RamliFarijiZamhuri/LOQ-RGB-Controller?style=flat&logo=github&label=version&labelColor=2B2F36" alt="Version" /></a>
  <a href="https://github.com/RamliFarijiZamhuri/LOQ-RGB-Controller/releases/latest"><img src="https://img.shields.io/github/release-date/RamliFarijiZamhuri/LOQ-RGB-Controller?style=flat&logo=github&label=updated&labelColor=2B2F36" alt="Updated" /></a>
  <a href="https://github.com/RamliFarijiZamhuri/LOQ-RGB-Controller/releases"><img src="https://img.shields.io/github/downloads/RamliFarijiZamhuri/LOQ-RGB-Controller/total?style=flat&label=downloads&labelColor=2B2F36" alt="Downloads" /></a>
  <a href="https://github.com/RamliFarijiZamhuri/LOQ-RGB-Controller/actions/workflows/ci.yml"><img src="https://img.shields.io/github/actions/workflow/status/RamliFarijiZamhuri/LOQ-RGB-Controller/ci.yml?branch=main&style=flat&logo=github&label=ci&labelColor=2B2F36" alt="CI Status" /></a>
  <br />
  <img src="https://img.shields.io/badge/platform-Windows%2010%20%7C%2011-0078D6?style=flat&logo=windows11&logoColor=white&labelColor=2B2F36" alt="Platform" />
  <img src="https://img.shields.io/badge/python-3.10%2B-3776AB?style=flat&logo=python&logoColor=white&labelColor=2B2F36" alt="Python" />
  <img src="https://img.shields.io/badge/gui-PySide6-41CD52?style=flat&logo=qt&logoColor=white&labelColor=2B2F36" alt="GUI" />
  <img src="https://img.shields.io/badge/arch-x64-64748B?style=flat&labelColor=2B2F36" alt="Architecture" />
  <br />
  <a href="https://github.com/RamliFarijiZamhuri/LOQ-RGB-Controller/stargazers"><img src="https://img.shields.io/github/stars/RamliFarijiZamhuri/LOQ-RGB-Controller?style=flat&logo=github&label=stars&labelColor=2B2F36" alt="Stars" /></a>
  <a href="https://github.com/RamliFarijiZamhuri/LOQ-RGB-Controller/issues"><img src="https://img.shields.io/github/issues/RamliFarijiZamhuri/LOQ-RGB-Controller?style=flat&logo=github&label=issues&labelColor=2B2F36" alt="Issues" /></a>
  <img src="https://img.shields.io/badge/modes-24%20built--in-8B5CF6?style=flat&labelColor=2B2F36" alt="Modes" />
  <a href="LICENSE"><img src="https://img.shields.io/github/license/RamliFarijiZamhuri/LOQ-RGB-Controller?style=flat&label=license&labelColor=2B2F36" alt="License" /></a>
</p>

<p align="center">
  <b>English</b> · <a href="README.id.md">Bahasa Indonesia</a> &nbsp;|&nbsp;
  <a href="#hardware-compatibility">Compatibility</a> ·
  <a href="https://github.com/RamliFarijiZamhuri/LOQ-RGB-Controller/issues/new?template=3_compatibility_request.yml">Report Hardware</a> ·
  <a href="#troubleshooting">Troubleshooting</a> ·
  <a href="#support">Support</a>
</p>

---

Directly tested on **Lenovo LOQ 15IRX9 (`83DV00A8ID`)** with `ITE Device(8295)` (`VID 0x048D / PID 0xC993`, internal keyboard `PID 0xC996`). **24-Zone LampArray *(Beta)*** support for **Lenovo LOQ Gen 10/11** is auto-detected via `DriverManager` over USB HID Feature Reports.

> [!NOTE]
> **Latest release (`v2.0.0`):** Download **[LOQ-RGB-Controller-v2.0.0-Setup.exe](https://github.com/RamliFarijiZamhuri/LOQ-RGB-Controller/releases/latest)** and `SHA256SUMS.txt` from [GitHub Releases](https://github.com/RamliFarijiZamhuri/LOQ-RGB-Controller/releases/tag/v2.0.0). The installer is per-user (no Admin rights needed), preserves `config.json` on upgrades, and supports 1-click in-app updates.

> [!WARNING]
> **Avoid conflicts with other RGB software.**
> This app talks directly to the Lenovo ITE USB HID controller (`0x048D`). Running two RGB controllers at the same time causes flickering because both write to the same HID interface.
> - **Lenovo Vantage / Legion Space:** Turn off the built-in RGB profile or background permissions — on **LOQ Gen 10/11**, **completely quit Legion Space** from the system tray / Task Manager (closing its window alone can still hold the keyboard handle). Alternatively, switch to **Lenovo Legion Toolkit** with *Disable Lenovo Vantage*. If you open Vantage/Legion Space, toggle this app to **Off** first with `Ctrl + Alt + Space`.
> - **Third-party RGB tools:** Do not run simultaneously with the RGB module of **Lenovo Legion Toolkit**, **L5P-Keyboard-RGB**, **OpenRGB**, or other ITE HID utilities.
> - **Windows Dynamic Lighting:** On 24-Zone models (`0x0059`), **Legion Space** can place `Legion Lighting Controller` above `Dynamic Lighting Background Controller` under `Settings → Personalization → Dynamic Lighting → Background light control`. Keeping `Dynamic Lighting Background Controller` at **#1** works even with Dynamic Lighting **On** (this app auto-promotes it on startup / **Reconnect**). Turning Dynamic Lighting **Off** is the safest fallback if colors still flicker or revert during idle.
> - **`Fn + Space` shortcut:** Avoid pressing `Fn + Space` (Lenovo EC shortcut) while this app is running; use `Ctrl + Alt + Space` instead.

---

## Screenshots

<p align="center">
  <img src="docs/screenshots/dashboard-full.jpg" alt="LOQ RGB Controller Main Dashboard" width="760" />
  <br />
  <sub><b>Main dashboard (Storm Grey Matte).</b> 20-mode grid and profiles on the left, live LOQ keyboard preview and controls on the right, controller status and update button at top right.</sub>
</p>

| 20 Modes, Profiles `1–4`, & `Favorites (★)` | Live Preview `24→4` Zones & Controls | Mode Options, Keycaps, & Utilities |
| :---: | :---: | :---: |
| <img src="docs/screenshots/modes-and-profiles.jpg" alt="20 Modes Grid and Profile Tabs" width="320" /> | <img src="docs/screenshots/live-preview-controls.jpg" alt="Live Preview and Controls" width="210" /> | <img src="docs/screenshots/shortcuts-and-actions.jpg" alt="Shortcuts and Background Utilities" width="320" /> |
| Save 4 profiles + `Off`, hover previews on each card, and `★` favorites for filtering and `Ctrl+Alt+Space` cycling. | Live 60 FPS LOQ keyboard preview (`Z1–Z4`), `Brightness`/`Speed` `1–4`, `Smoothness` (`0–100%`), `Refresh rate`, and 4 palettes. | Per-mode controls, interactive shortcut keycaps, `Auto-start` and `Tray icon` toggles, and `Hide` / `Quit`. |

> *Click any screenshot to view it full size.*

---

## Hardware Compatibility

This app does not hardcode a single Product ID. [`DriverManager`](core/drivers/manager.py) scans two Lenovo ITE HID interfaces (`VID 0x048D`) on startup:

1. **24-Zone LampArray (priority 1):** `Usage Page 0x0059`, `Usage 0x0001` (standard 65-byte USB-IF HID LampArray protocol for LOQ Gen 10/11).
2. **4-Zone ITE (priority 2):** `PID 0xC9xx`, `Usage Page 0xFF89`, `Usage 0x00CC` (33-byte `0xCC 0x16` protocol for LOQ Gen 8/9, Legion 4-Zone, and IdeaPad Gaming 3).

### Support matrix

| Laptop Series | Generation | Status | Notes |
| :--- | :---: | :---: | :--- |
| **Lenovo LOQ 15IRX9** (`83DV00A8ID`) | Gen 9 (2024) | **Directly Tested** | **Primary reference unit** (Windows 11 Home Build `26300`, `ITE Device(8295)` `VID 0x048D / PID 0xC993`, internal keyboard `PID 0xC996`). `benchmark_hardware.py` results: 60 FPS `120/120` packets (`avg 1.02 ms`, `p95 1.22 ms`, `max 1.62 ms`, `0 errors`), idle keep-alive (`1` engine packet) + wake (`12.32 ms`), reconnect (`110.02 ms`), clean Sleep/Wake & `powercfg /requests`, stable soak test, external keyboard isolation in `Ripple Type`/`WPM Heatmap`, and clean `Setup.exe` install/upgrade/uninstall. |
| **Lenovo LOQ Gen 8** (`15IRH8`, `15APH8`, `16IRH8`, `16APH8`) | Gen 8 (2023) | Expected Compatible *(Untested)* | **4-Zone RGB** SKUs only (not *White Backlight*) with ITE controller (`VID 0x048D`, `PID 0xC9xx`, `0xFF89/0x00CC`, `0xCC 0x16` protocol). PID is detected automatically. |
| **Other Lenovo LOQ Gen 9** (`15AHP9`, `15ARP9`, `15IAX9` 4-Zone) | Gen 9 (2024) | Expected Compatible *(Untested)* | **4-Zone RGB** SKUs only (some `15IAX9` SKUs ship with *White Backlight*; check your SKU/PSREF). |
| **Lenovo LOQ Gen 10 & Gen 11 (24-Zone RGB)** (`15IRX10`, `17IRX10`, `15AHP10`, `15AHP11` 24-Zone) | Gen 10–11 (2025–2026) | **Beta *(15IRX10 Confirmed)*** | Uses [`LampArray24ZoneDriver`](core/drivers/lamparray_24zone.py) (`VID 0x048D`, `Usage Page 0x0059 / Usage 0x0001`). **User-confirmed working (`15IRX10`).** Includes `28/14 ms` MCU pacing, D3-wake retry, and `WindowsLighting` auto-promotion. Completely quit **Legion Space** and place `Dynamic Lighting Background Controller` above `Legion Lighting Controller` (or turn *Windows Dynamic Lighting* **Off** if it still conflicts). |
| **Lenovo Legion 24-Zone RGB** (LampArray `0x0059/0x0001` SKUs) | Gen 10+ (2025–2026) | **Beta *(User-Reported)*** | Uses the same [`LampArray24ZoneDriver`](core/drivers/lamparray_24zone.py) (`VID 0x048D`, `Usage Page 0x0059 / Usage 0x0001`) protocol as LOQ 24-Zone. **User-confirmed working when `Dynamic Lighting Background Controller` is set to #1; auto-promotes `WindowsLighting` on startup / Reconnect.** Completely quit **Legion Space**. *(Per-Key Spectrum SKUs are separate — see below.)* |
| **Lenovo Legion 4-Zone RGB** (`Legion 5`, `Legion 5 Pro`, `Legion Slim 5` 4-Zone) | Gen 6–9 | Expected Compatible *(Untested)* | 4-Zone SKUs using the standard Lenovo ITE controller (`VID 0x048D`, `PID 0xC9xx`, `0xFF89/0x00CC`). |
| **Lenovo IdeaPad Gaming 3 4-Zone RGB** | Gen 6–7 | Expected Compatible *(Untested)* | 4-Zone RGB SKUs using the ITE controller (`VID 0x048D`, `PID 0xC9xx`, `0xFF89/0x00CC`). |

### Not currently supported

- **1-Zone RGB, White Backlight, and LOQ Essential.** Includes **1-Zone RGB** SKUs (`LOQ 15AHP11` 1-Zone variant), **`LOQ Essential 15IAX9E`**, **`LOQ Essential 15IRX11`**, and all white-only or non-backlit keyboards.
- **Lenovo Legion Per-Key RGB (Spectrum 960-byte).** Uses a different 960-byte Spectrum protocol (`0x03C0`).
- **Non-Lenovo RGB laptops** (**ASUS TUF / ROG**, **Acer Nitro / Predator**, **MSI**, **HP Victus / Omen**, **Gigabyte**, etc.). The strict `VID 0x048D` filter prevents sending packets to other vendors' hardware.

> [!TIP]
> Run `LOQ-RGB-Controller.exe --diagnose` (or `.\.venv\Scripts\python.exe main.py --diagnose` from source) to list matching `VID 0x048D` interfaces (`[MATCH 24-Zone LampArray]` or `[MATCH 4-Zone]`). Afterward, open `%APPDATA%\LOQ-RGB-Controller\loq-rgb-diagnose.txt`, copy its contents, and paste it into a [Hardware Compatibility Report](https://github.com/RamliFarijiZamhuri/LOQ-RGB-Controller/issues/new?template=3_compatibility_request.yml).

---

## What's New in v2.0.0

- **Multi-Device & 24-Zone LampArray *(Beta)* (`core/drivers/`, `core/engine.py`).** `DriverManager` auto-scans **24-Zone USB-IF HID LampArray (`0x0059/0x0001`, 65-byte)** first for LOQ Gen 10/11, then **4-Zone ITE (`PID 0xC9xx`, `0xFF89/0x00CC`, 33-byte)** for LOQ Gen 8/9 and Legion 4-Zone. Includes Report `0x06` active probing, native 24-Zone output in `RGBEngine`, dynamic header subtitle (`4-Zone` / `24-Zone Controller`), and multi-target `--diagnose`.
- **Auto-Updater Hardening & Manual Check (`core/updater.py`, `ui/widgets.py`, `main.py`, `installer/LOQ-RGB-Setup.iss`).** Downloaded `Setup.exe` installers are now stored in the per-user folder `%LOCALAPPDATA%\LOQ-RGB-Controller\Updates\` (old installers are pruned automatically and the folder is removed on uninstall). A **`Check Update`** button is now always visible in the top-right header (`Checking…` / `Up to date` / `Offline`) and switches to **`Update vX.Y.Z`** when a newer release is found. SemVer comparison was also fixed so pre-release testers (`v2.0.0-beta.1`) automatically get notified for stable `v2.0.0`.
- **`Space` Key Focus Fix (`main.py`).** Disabled keyboard focus (`NoFocus`) on UI buttons so pressing **Space** inside the window (for example while testing `Ripple Type`) no longer clicks `Favorites` or `Quit`.
- **Code Cleanup & Streamlined Releases.** Shared HID lifecycle and USB D3-wake retry logic were unified into `PersistentHidDriver`. Removed 2 unused `Rajdhani-*.ttf` fonts (`-791 KB`), dead code/imports, and legacy `test_hardware.py`. GitHub Releases now ship **1 installer (`Setup.exe`) + `SHA256SUMS.txt`** (`67` automated unit tests passing).

<details>
<summary><b>Previous release history (v1.1.0 – v1.5.0)</b></summary>

### v1.5.0
- **Automatic update re-check without quitting (`core/updater.py`, `main.py`):** Re-checks when the window is restored from background with a **2-hour cooldown** after a successful check, and retries immediately if the initial boot check failed offline.
- **`Ripple Type` adaptive sleep (`core/engine.py`, `modes/ripple_type.py`):** Drops polling to ~5 Hz while completely idle and wakes in `<1 ms` on the first keypress.
- **Plugin safety (`modes/loader.py`, `core/engine.py`):** Lightweight `ast.parse()` guard blocking high-risk imports/calls (`os`, `subprocess`, `socket`, `shutil`, `ctypes`, `sys`, `eval`, `exec`) as defense-in-depth, plus a **5× consecutive render error** fallback to `static`.

### v1.4.1
- **CLI `--diagnose` in `.exe` (`main.py`):** Exports laptop model, Windows version, and `VID 0x048D` HID interfaces to `%APPDATA%\LOQ-RGB-Controller\loq-rgb-diagnose.txt` (read-only).
- **Windows Defender quarantine message (`main.py`):** Explains `WinError 225` / `FileNotFoundError` when Defender blocks `Setup.exe`, with manual download guidance.
- **Issue template ([3_compatibility_request.yml](.github/ISSUE_TEMPLATE/3_compatibility_request.yml)):** Added `--diagnose` instructions (`52` automated unit tests).

### v1.4.0
- **1-Click In-App Auto-Updater (`core/updater.py`, `main.py`, `installer/LOQ-RGB-Setup.iss`):** The **`Update vX.Y.Z`** pill downloads `Setup.exe` + `SHA256SUMS.txt` from official GitHub domains with `%` progress, verifies SHA-256 (`hmac.compare_digest`, deletes temp file on mismatch), and runs a silent upgrade (`/SILENT /CLOSEAPPLICATIONS /RELAUNCH=1`) preserving `config.json`.
- **Portable fallback & unit tests (`tests/test_updater.py`):** Automatically detects Inno Setup installs (`unins000.exe`) vs portable/dev runs (`50` unit tests on Python `3.10`, `3.12`, `3.13`).

### v1.3.0
- **In-App Update Checker (`core/updater.py`):** Non-blocking stdlib-only GitHub Releases API check (offline-safe).
- **Optional System Tray toggle (`Show tray icon`):** Off by default (full silent background); adds a quick right-click menu (*Open*, *Profile 1–4*, *Toggle LEDs On/Off*, *Quit*) when enabled.
- **Audit fixes:** Native Win32 `HWND` on `--minimized` (for `WM_POWERBROADCAST` & `WM_ENDSESSION`), paused UI timers while hidden, `AnimatedFadeStack` animation leak fix, XML Task Scheduler autostart & uninstaller cleanup, `Screen Ambilight` & `InternalKeyboardMonitor` hardening, `SO_EXCLUSIVEADDRUSE` IPC, thread-safe `ConfigManager.save()`, flicker-free cold-start `Off`, `--cmd on`/`toggle` restoring `last_active_mode`, debounced slider saves, and real `RGBEngine` keep-alive benchmarking (`45` unit tests).

### v1.2.2
- **Per-mode click & ambient FX (`ui/fx.py`):** Click-through overlay (0% CPU idle, respects `prefers-reduced-motion`), cursor sheen, neighbor micro-nudge, `#F59E0B` star bounce, and solo **`Ctrl` & `Alt`** support in `Ripple Type`.
- **Faster startup (`main.py`, `core/autostart.py`):** Starts HID engine before building Qt widgets, with `ONLOGON` Task Scheduler support and `HKCU\...\Run` fallback.
- **Benchmark & CI:** Added `benchmark_hardware.py`, CI `.exe` smoke test (`--minimized` + IPC `--cmd off/show`), Python `3.10 / 3.12 / 3.13` matrix, and automatic release notes with `SHA256SUMS.txt`.

### v1.2.1
- Added Inno Setup 6 per-user Windows Installer (`installer/LOQ-RGB-Setup.iss`), Python `3.10` & `3.12` CI matrix, LOQ 15IRX9 hardware test results, external plugin security warning, and clarification of target FPS vs effective HID write rate.

### v1.2.0
- Added local IPC CLI controls (`--cmd on/off/toggle`, `--profile`, `--mode`), HID/engine/config/plugin hardening (`config.json.corrupt.bak`), 20 unit tests, GitHub Actions CI/Release workflows, and dynamic controller badge.

### v1.1.0
- Added 12 new modes (20 total), Storm Grey Matte design with miniature LOQ 15IRX9 preview, responsive 2/3-column layout, Win32 `RegisterHotKey` (`MOD_NOREPEAT`), Profiles `1–4` & Favorites (`★`), and bundled local `Montserrat` fonts.

</details>

---

## Key Features

- **ITE hardware auto-detection (`VID 0x048D`).** `DriverManager` probes **24-Zone LampArray** (`0x0059/0x0001`) first, then **4-Zone ITE** (`PID 0xC9xx`, `0xFF89/0x00CC`), avoiding hardcoded PIDs and preventing misconnection to other ITE devices.
- **Native 24-Zone & `24 → 4` downsampling.** Effects render on a 24-zone virtual canvas: sent 1:1 on 24-Zone hardware *(Beta)* or averaged in groups of 6 on 4-Zone hardware. Adjustable live refresh rate (`15 / 30 / 45 / 60 FPS`), exponential smoothing (lerp), and frame-diffing to skip unchanged frames.
- **24 modular plugin modes.** Loaded from `modes/` or external `plugins/` placed next to the executable.
- **Internal keyboard only (`Win32 Raw Input`).** **Ripple Type** and **WPM Heatmap** filter `hDevice` (`ACPI#` / `VID_048D`) so external USB/Bluetooth keyboards are ignored.
- **Native global shortcuts (`RegisterHotKey`).** Runs on a dedicated `GetMessageW` thread with `MOD_NOREPEAT`, staying responsive during rapid repeated taps while hidden in the background.
- **Silent background, optional tray, & single-instance IPC.** Hidden with no taskbar or tray icon by default (`--minimized`, `X`, or `Hide`), with an optional `Tray icon` toggle. Launching a second instance detects the Windows Mutex (`ERROR_ALREADY_EXISTS`), sends `"SHOW"` over `127.0.0.1:49152`, and restores the running window.
- **1-click auto-updater (SHA-256).** Checks GitHub Releases in the background (non-blocking, 2-hour cooldown) plus manual **`Check Update`** button, verifying `SHA256SUMS.txt` before running `Setup.exe` from `%LOCALAPPDATA%\LOQ-RGB-Controller\Updates\`.
- **True Hardware Off & safe brightness (`1–4`).** Levels `1–4` (`25% / 50% / 75% / 100%`) use software RGB scaling with `byte[4]` locked to `2` (High). When **Off** or **Ripple Type** is idle, the driver sends a Hardware Off report (`byte[2]=0x00, byte[4]=0x00`) for complete blackout.
- **Sleep/Wake auto-reconnect.** Detects resume via `WM_POWERBROADCAST` (`0.4s`) or loop gap `> 1s`, closes stale handles, re-enumerates with `0.5s` backoff, and re-applies the active lighting state.
- **Persistent config & auto-start.** Saves atomically to `%APPDATA%\LOQ-RGB-Controller\config.json`. `Start with Windows` uses a Task Scheduler XML `ONLOGON` task (with `HKCU\Software\Microsoft\Windows\CurrentVersion\Run` fallback) to launch silently with `--minimized`.

---

## Built-in Lighting Modes (24 Plugins)

| # | Mode | Plugin File | Canvas | Description |
| :-: | :--- | :--- | :---: | :--- |
| 1 | **Static** | `modes/static.py` | 4-Zone | Custom solid color per zone (click preview or swatches), *Sync all*, quick presets, and Color Palette. |
| 2 | **Smooth Wave** | `modes/smooth_wave.py` | 24-Zone | Color wave (`Left → Right` / `Right → Left`) following the active palette (`Rainbow`, `Cyberpunk`, `Vaporwave`, `Pastel`). |
| 3 | **Cyberpunk Wave** | `modes/cyberpunk_wave.py` | 24-Zone | Neon wave sweeping Cyan → Electric Blue → Ultraviolet → Hot Magenta. |
| 4 | **Ripple Type** | `modes/ripple_type.py` | 24-Zone | Reactive typing for the internal keyboard (Zone 1 left, Zone 2 mid-left, Zone 3 mid-right, Zone 4 numpad & arrows). Dark when idle, radiates on keypress. |
| 5 | **Pulse & Scanner** | `modes/pulse_scanner.py` | 24-Zone | **Pulse Center** (outward from center) and **Cylon Scanner** (back-and-forth beam) sub-modes. |
| 6 | **Aurora & Rain** | `modes/aurora_rain.py` | 24-Zone | **Aurora Borealis** (slow organic gradient) and **Raindrop Shimmer** (random soft-decay drops) sub-modes. |
| 7 | **Screen Ambilight** | `modes/screen_ambilight.py` | 4-Zone | Samples dominant colors from 4 vertical screen strips via Windows GDI (`48×24` downscale, no GPU context) + *Vibrance* slider. |
| 8 | **System Monitor** | `modes/system_monitor.py` | 4-Zone | Displays **CPU** load on Zones 1–2 (Green → Yellow → Red) and **RAM** load on Zones 3–4 (Cyan → Purple → Magenta) via `psutil`. |
| 9 | **Breathing Glow** | `modes/breathing_glow.py` | 24-Zone | Sine-curve fade with gamma correction (`pow(v, 2.2)`), cycling palette colors at the dimmest point. |
| 10 | **WPM Heatmap** | `modes/wpm_heatmap.py` | 24-Zone | Measures internal keyboard typing speed (WPM) and shifts color from cool blue → green → orange → red. |
| 11 | **Campfire** | `modes/campfire.py` | 24-Zone | Warm red, orange, and yellow ember flicker. |
| 12 | **Lightning Storm** | `modes/lightning_storm.py` | 24-Zone | Dark blue/purple storm base with fast-decaying white-cyan lightning flashes. |
| 13 | **Heartbeat** | `modes/heartbeat.py` | 24-Zone | Double-pulse rhythm radiating from the center using the active palette. |
| 14 | **Matrix Pulse** | `modes/matrix_pulse.py` | 24-Zone | Matrix-style green pulse stream across all 24 zones. |
| 15 | **Starlight** | `modes/starlight.py` | 24-Zone | Dark sky base with random soft-decay star twinkles from the active palette. |
| 16 | **Police Strobe** | `modes/police_strobe.py` | 24-Zone | Alternating emergency strobe across Zones 1–2 (red) and Zones 3–4 (blue). |
| 17 | **Glitch Cyber** | `modes/glitch_cyber.py` | 24-Zone | Calm base color punctuated by quick random neon glitch flashes. |
| 18 | **Party Burst** | `modes/party_burst.py` | 24-Zone | Rapid random color changes across zones scaled by Speed. |
| 19 | **Meteor Shower** | `modes/meteor_shower.py` | 24-Zone | Bright meteors streaking across 24 zones with exponentially fading trails. |
| 20 | **Dual Clash** | `modes/dual_clash.py` | 24-Zone | Two contrasting orbs launch from left and right, clash at the center (Zones 2–3), and bounce back. |
| 21 | **Music Visualizer** | `modes/audio_visualizer.py` | 24-Zone | Reacts live to Windows system audio output with auto-gain (`Center Out` / `Left → Right` styles, no microphone access). |
| 22 | **Color Cycle** | `modes/color_cycle.py` | 24-Zone | Smooth classic whole-keyboard fade cycling in unison through the active palette. |
| 23 | **Quantum Ripple** | `modes/quantum_ripple.py` | 24-Zone | Harmonic interference ripples with smooth energy bounce across all 24 zones. |
| 24 | **Step Ladder** | `modes/step_ladder.py` | 24-Zone | Smoothstep light rungs rising and descending across all 24 zones. |

> **Screen Ambilight notes:** Uses Windows GDI capture with no GPU context, so it does not wake the dGPU in Hybrid/Optimus mode (in dGPU-only/MUX mode or on external displays wired to the dGPU, it reads the active dGPU framebuffer). Known GDI limits: captures the primary monitor only, DRM-protected content or some exclusive-fullscreen games may appear black, and Windows HDR is not tone-mapped.

---

## Global Keyboard Shortcuts (Win32 `RegisterHotKey`)

Shortcuts stay active while the GUI is hidden (`X` / `Hide` / `--minimized`) and support rapid taps while holding `Ctrl + Alt`:

| Shortcut | Action |
| :--- | :--- |
| `Ctrl + Alt + Space` | With `>= 2` starred favorites (★): cycles **Favorites → Off → first Favorite**. With `< 2` favorites: cycles **all 24 modes → Off → Static**. |
| `Ctrl + Alt + ↑` | Increase **Brightness** (+1, levels `1–4`). |
| `Ctrl + Alt + ↓` | Decrease **Brightness** (-1, levels `1–4`). |

**Profiles 1–4**, **Favorites (★)**, **Speed (1–4)**, **Smoothness**, **Refresh rate (`15/30/45/60 FPS`)**, and **Palette** are configured in the GUI. To exit the background process completely, click **`Quit`** at the bottom right.

---

## Architecture & Project Layout

```text
loq-rgb-controller/
├── main.py                     # Entry point, PySide6 GUI, silent background & power events
├── build.spec                  # PyInstaller --onedir config (fast-startup)
├── build_exe.spec              # PyInstaller --onefile config (optional local build)
├── installer/
│   └── LOQ-RGB-Setup.iss       # Inno Setup 6 per-user Windows Installer (Setup.exe)
├── requirements.txt            # Python dependencies (hidapi, PySide6, psutil, mss)
├── benchmark_hardware.py       # Hardware benchmark tool (throughput, latency, keepalive, reconnect)
├── assets/
│   ├── app_icon.ico            # Multi-resolution app icon (Windows .exe & GUI)
│   ├── app_icon.png            # PNG logo (256x256)
│   └── fonts/                  # Bundled local fonts (Montserrat)
├── ui/
│   ├── __init__.py
│   ├── fx.py                   # Click-through ambient FX overlay & 20 unique mode effects
│   ├── theme.py                # Storm Grey Matte theme, local font loader & 4px grid styles
│   └── widgets.py              # LOQ Deck Visualizer, ModeTile, Glowing Wave Slider & Keycaps
├── core/
│   ├── paths.py                # PyInstaller-safe resource path helper (sys._MEIPASS)
│   ├── config.py               # Thread-safe atomic config persistence in %APPDATA%
│   ├── autostart.py            # Task Scheduler XML ONLOGON + HKCU\...\Run fallback
│   ├── updater.py              # 1-Click GitHub Releases auto-updater + SHA-256 verification
│   ├── single_instance.py      # Windows Kernel Mutex + Socket IPC 127.0.0.1:49152
│   ├── internal_keyboard.py    # Win32 Raw Input (RIDEV_INPUTSINK) internal-only filter
│   ├── hotkeys.py              # Win32 RegisterHotKey (MOD_NOREPEAT) dedicated thread
│   ├── palettes.py             # Rainbow, Cyberpunk, Vaporwave, Pastel palettes
│   ├── hid_driver.py           # Backward-compatible re-export for 4-Zone ITE driver
│   ├── drivers/
│   │   ├── base.py             # BaseRGBDriver & PersistentHidDriver (lock, backoff, D3 retry)
│   │   ├── ite_4zone.py        # 4-Zone ITE 8295 driver (PID 0xC9xx, 33-byte 0xCC 0x16)
│   │   ├── lamparray_24zone.py # 24-Zone USB-IF HID LampArray driver (0x0059/0x0001, 65-byte)
│   │   └── manager.py          # DriverManager auto-detect (24-Zone first, then 4-Zone)
│   └── engine.py               # Background worker (native 24-Zone / 24->4, lerp, frame-diff)
└── modes/
    ├── __init__.py             # Explicit export of 20 built-in modes for PyInstaller
    ├── base.py                 # BaseMode & RenderContext contract
    ├── loader.py               # Hybrid plugin discovery (built-in + external plugins/)
    ├── static.py
    ├── smooth_wave.py
    ├── cyberpunk_wave.py
    ├── ripple_type.py
    ├── pulse_scanner.py
    ├── aurora_rain.py
    ├── screen_ambilight.py
    ├── system_monitor.py
    ├── breathing_glow.py
    ├── wpm_heatmap.py
    ├── campfire.py
    ├── lightning_storm.py
    ├── heartbeat.py
    ├── matrix_pulse.py
    ├── starlight.py
    ├── police_strobe.py
    ├── glitch_cyber.py
    ├── party_burst.py
    ├── meteor_shower.py
    └── dual_clash.py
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

## Running from Source

### Prerequisites
- **Windows 11** (64-bit, tested) or **Windows 10** (64-bit 1809+, expected compatible, untested) on a Lenovo LOQ / Legion 4-Zone or 24-Zone RGB laptop (`VID 0x048D`).
- **Python 3.10+** (tested on Python 3.14).

### 1. Clone & set up virtual environment
```powershell
git clone https://github.com/RamliFarijiZamhuri/LOQ-RGB-Controller.git
cd LOQ-RGB-Controller

python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

### 2. Diagnostics & benchmark (optional)
Read-only check to list detected ITE interfaces (4-Zone or 24-Zone LampArray) and save the report to `%APPDATA%\LOQ-RGB-Controller\loq-rgb-diagnose.txt`:
```powershell
.\.venv\Scripts\python.exe main.py --diagnose
```
After running it, open `%APPDATA%\LOQ-RGB-Controller\loq-rgb-diagnose.txt` and copy its contents when reporting hardware compatibility.
Benchmark 60 FPS throughput, `avg/p95/max` latency, idle keep-alive/wake, and `force_reconnect`:
```powershell
.\.venv\Scripts\python.exe benchmark_hardware.py --frames 120 --fps 60 --idle-sec 4.0
```

### 3. Launch GUI & CLI commands (IPC)
```powershell
# Show GUI (or bring the running instance to front)
.\.venv\Scripts\python.exe main.py

# Start silently in background (no taskbar / tray)
.\.venv\Scripts\python.exe main.py --minimized

# CLI controls (forwarded to running instance over local IPC)
.\.venv\Scripts\python.exe main.py --cmd on
.\.venv\Scripts\python.exe main.py --cmd off
.\.venv\Scripts\python.exe main.py --cmd toggle
.\.venv\Scripts\python.exe main.py --profile profile_2
.\.venv\Scripts\python.exe main.py --mode breathing_glow
```
The same CLI flags work directly with `LOQ-RGB-Controller.exe` (e.g. `LOQ-RGB-Controller.exe --cmd toggle`).

---

## Building Windows Binaries (PyInstaller)

Both PyInstaller specs bundle `assets/` (icons and local `Montserrat` fonts) and all 20 built-in modes (`collect_submodules("modes")`), while excluding unused Qt modules (`QtWebEngine`, `QtPdf`, `QtQuick`, `Qt3D`, etc.).

1. **`--onedir` bundle (fast startup)** via [`build.spec`](build.spec):
```powershell
.\.venv\Scripts\python.exe -m pip install pyinstaller
.\.venv\Scripts\python.exe -m PyInstaller --clean --noconfirm build.spec
```
Output: `dist\LOQ-RGB-Controller\` (`LOQ-RGB-Controller.exe` + `_internal\`).

2. **Portable `--onefile` (optional local build)** via [`build_exe.spec`](build_exe.spec):
```powershell
.\.venv\Scripts\python.exe -m PyInstaller --clean --noconfirm build_exe.spec
```
Output: `dist\LOQ-RGB-Controller.exe`.

3. **Windows Installer (`Setup.exe`, per-user without Admin)** via [`installer/LOQ-RGB-Setup.iss`](installer/LOQ-RGB-Setup.iss) (requires [Inno Setup 6](https://jrsoftware.org/isinfo.php) after running `build.spec`):
```powershell
& "C:\Program Files (x86)\Inno Setup 6\ISCC.exe" /DMyAppVersion=2.0.0 installer\LOQ-RGB-Setup.iss
```
Output: `dist\LOQ-RGB-Controller-v2.0.0-Setup.exe`.

> Because the installer and executable are not signed with a paid code-signing certificate, Windows SmartScreen may show a warning on first launch. Verify file integrity with `SHA256SUMS.txt` or build from source.

---

## Automated Tests & CI

Run all unit tests (HID is mocked, no physical keyboard required):
```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

- **[ci.yml](.github/workflows/ci.yml):** Runs `compileall` and unit tests on Python `3.10`, `3.12`, and `3.13`, verifies the `build.spec` bundle (assets, fonts, 20 modes), runs an `.exe` smoke test (`--minimized` + IPC `--cmd off/show`), and verifies `LOQ-RGB-Setup.iss` compilation on `windows-latest`.
- **[release.yml](.github/workflows/release.yml):** Triggered by pushing a `v*.*.*` tag to test Python `3.10`/`3.12`/`3.13`, smoke-test the `.exe`, build **`Setup.exe`**, and publish `Setup.exe` + `SHA256SUMS.txt` to GitHub Releases.

---

## Writing Custom Mode Plugins

> [!CAUTION]
> `.py` files inside `plugins/` execute as full Python code under your Windows user account (no sandbox). Only install plugins from sources you trust and review the code first.

Add custom lighting modes without touching the core engine or rebuilding the `.exe`:
1. Create a `plugins\` folder next to `LOQ-RGB-Controller.exe` (or place a `.py` file in `modes/` during development).
2. Subclass `BaseMode` and return **24 RGB tuples** (24-Zone canvas) or **4 RGB tuples** (4 physical zones):

```python
from modes.base import BaseMode, RenderContext, VIRTUAL_ZONE_COUNT

class CustomPulseMode(BaseMode):
    mode_id = "custom_pulse"
    name = "Custom Pulse"
    description = "Soft cyan glow pulsing across all zones."
    sort_order = 110
    supports_speed = True
    supports_palette = False

    def render(self, ctx: RenderContext):
        import math
        glow = pow(0.5 - 0.5 * math.cos(ctx.elapsed * 2.0 * ctx.speed), 2.2)
        col = (0, int(220 * glow), int(255 * glow))
        return [col] * VIRTUAL_ZONE_COUNT
```

Restart the app and the new mode appears automatically in the grid.

---

## Troubleshooting

- **Windows SmartScreen ("Windows protected your PC"):** Click **More info → Run anyway** (unsigned open-source build), or verify the download against `SHA256SUMS.txt`.
- **Flickering or fighting colors:** Disable RGB effects in **Lenovo Vantage** / **Legion Space**, keep **Dynamic Lighting Background Controller** at **#1** under `Settings → Personalization → Dynamic Lighting → Background light control`, or turn **Windows Dynamic Lighting** **Off**.
- **HID device not detected / 24-Zone fails to connect:** Run `LOQ-RGB-Controller.exe --diagnose` (or `.\.venv\Scripts\python.exe main.py --diagnose`), then open `%APPDATA%\LOQ-RGB-Controller\loq-rgb-diagnose.txt` and copy its contents to inspect `VID 0x048D` interfaces (or paste it into a GitHub Issue). On **24-Zone (LOQ Gen 10/11 & Legion)** models, **completely quit Legion Space** (system tray / Task Manager), drag **Dynamic Lighting Background Controller** above **Legion Lighting Controller** (or turn **Windows Dynamic Lighting** **Off**), and click **Reconnect** in the top-right header.
- **Window does not reopen:** While running silently in the background, launching the `.exe` again restores the GUI via `127.0.0.1:49152`. Make sure local firewall software does not block `127.0.0.1` loopback connections.

---

## Support

This project is free and open-source. If it's been useful on your laptop, you're welcome to leave a tip or support future updates:

- **Saweria:** [saweria.co/FarrAway](https://saweria.co/FarrAway) *(QRIS, e-wallets, local bank transfer)*
- **Non-monetary:** Star the repo, report bugs, or share a `--diagnose` report from another model

You can also use the **Sponsor** button at the top of the repository page.

---

## Disclaimer & License

- This app controls keyboard backlighting using standard USB HID software reports and does not modify EC/keyboard firmware. Use at your own risk.
- Licensed under the **[GNU GPLv3](LICENSE)** — free to use, modify, and share as long as derivatives remain open-source under the same license. *(Prior releases `v1.0.0 – v2.0.0-beta.1` were released under MIT.)*
