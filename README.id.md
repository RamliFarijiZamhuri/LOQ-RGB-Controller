<p align="center">
  <img src="assets/app_icon.png" alt="Logo LOQ RGB Controller" width="88" height="88" />
</p>

<h1 align="center">Lenovo LOQ RGB Controller</h1>

<p align="center">
  Kontrol keyboard <b>4-Zone RGB</b> &amp; <b>24-Zone LampArray (Beta)</b> untuk laptop Lenovo LOQ di Windows.<br />
  <sub>Native Rust + Slint UI, tanpa hak Administrator, tanpa memodifikasi firmware.</sub>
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
  <a href="README.md">English</a> · <b>Bahasa Indonesia</b> &nbsp;|&nbsp;
  <a href="https://loq-rgb-controller.vercel.app/">Website</a> ·
  <a href="#kompatibilitas-perangkat">Kompatibilitas</a> ·
  <a href="https://github.com/RamliFarijiZamhuri/LOQ-RGB-Controller/issues/new?template=3_compatibility_request.yml">Laporkan Hardware</a> ·
  <a href="#troubleshooting">Troubleshooting</a> ·
  <a href="#dukung-proyek">Dukung</a>
</p>

---

Teruji langsung di **Lenovo LOQ 15IRX9 (`83DV00A8ID`)** dengan `ITE Device(8295)` (`VID 0x048D / PID 0xC993`, keyboard internal `PID 0xC996`). Dukungan **24-Zone LampArray *(Beta)*** untuk **Lenovo LOQ Gen 10/11 & Legion 24-Zone** terdeteksi otomatis oleh `DriverManager` melalui USB HID Feature Report.

> [!NOTE]
> **Unduh (`v2.2.1`):** Dapatkan **[LOQ-RGB-Controller-v2.2.1-Setup.exe](https://github.com/RamliFarijiZamhuri/LOQ-RGB-Controller/releases/latest)** (installer per-user `6.00 MB`, tanpa Admin) beserta `SHA256SUMS.txt` dari [GitHub Releases](https://github.com/RamliFarijiZamhuri/LOQ-RGB-Controller/releases) atau [website resmi](https://loq-rgb-controller.vercel.app/). Upgrade dari `v2.0.0` / `v2.1.0` / `v2.2.0` otomatis menjaga `%APPDATA%\LOQ-RGB-Controller\config.json` serta membersihkan folder `_internal` Python dan shortcut `4-Zone` lama.

> [!WARNING]
> **Hindari konflik dengan software RGB lain.**
> Aplikasi ini berbicara langsung ke controller USB HID Lenovo ITE (`0x048D`). Menjalankan dua pengendali RGB bersamaan akan membuat lampu berkedip karena sama-sama menulis ke interface HID yang sama.
> - **Lenovo Vantage / Legion Space:** Matikan profil RGB bawaan atau izin background-nya — di **24-Zone (LOQ Gen 10/11 & Legion)**, **tutup penuh Legion Space** dari system tray / Task Manager (menutup jendelanya saja sering masih mengunci handle keyboard). Alternatif: gunakan **Lenovo Legion Toolkit** dengan *Disable Lenovo Vantage*. Jika perlu membuka Vantage/Legion Space, alihkan aplikasi ini ke **Off** terlebih dahulu dengan `Ctrl + Alt + Space`.
> - **Software RGB pihak ketiga:** Jangan jalankan bersamaan dengan modul RGB **Lenovo Legion Toolkit**, **L5P-Keyboard-RGB**, **OpenRGB**, atau utilitas HID ITE lainnya.
> - **Windows Dynamic Lighting:** Pada model 24-Zone (`0x0059`), **Legion Space** dapat menempatkan `Legion Lighting Controller` di atas `Dynamic Lighting Background Controller` pada `Settings → Personalization → Dynamic Lighting → Background light control`. Menaruh `Dynamic Lighting Background Controller` di urutan **#1** tetap berjalan walau Dynamic Lighting **On** (aplikasi juga otomatis menaikkannya saat startup / **Reconnect**). Mematikan Dynamic Lighting ke **Off** tetap jadi opsi paling aman jika warna masih berkedip atau kembali ke efek Windows saat idle.
> - **Shortcut `Fn + Space`:** Hindari menekan `Fn + Space` (shortcut EC Lenovo) saat aplikasi berjalan; gunakan `Ctrl + Alt + Space` sebagai gantinya.

---

## Pratinjau Antarmuka

<p align="center">
  <img src="docs/screenshots/dashboard-full.jpg" alt="Tampilan Utama LOQ RGB Controller" width="760" />
  <br />
  <sub><b>Dashboard utama (Storm Grey Matte).</b> Grid 24 mode, profil, preset zona statis, dan shortcut keycaps di kiri; live preview keyboard LOQ, kontrol, dan utilitas background di kanan; status controller serta tombol update di kanan atas.</sub>
</p>

| Grid 24 Mode, Profiles `1–4`, & Shortcut Keycaps | Live Preview `24→4` Zona, Kontrol, & Utilitas |
| :---: | :---: |
| <img src="docs/screenshots/modes-and-profiles.jpg" alt="Grid 24 Mode, Profile Tabs, dan Preset Zona Statis" width="460" /> | <img src="docs/screenshots/live-preview-controls.jpg" alt="Live Preview, Kontrol, dan Utilitas Background" width="230" /> |
| Simpan 4 profil + `Off`, animasi & glow bertema saat kartu diklik, bintang `★`, opsi per mode (`Static zones`, `Sync all`, preset), dan shortcut keycaps. | Live preview keyboard LOQ 60 FPS (`Z1–Z4`), `Brightness`/`Speed` `1–4` per mode, `Smoothness`, `Refresh rate`, 4 palet, `Auto-start` / `Tray icon`, dan `Hide` / `Quit`. |

> *Screenshot menampilkan layout Storm Grey Matte yang sama antara `v2.1.0` dan Rust native `v2.2.0`.*

---

## Kompatibilitas Perangkat

Aplikasi ini tidak mengunci satu Product ID tertentu. `DriverManager` memindai dua interface HID Lenovo ITE (`VID 0x048D`) saat startup:

1. **24-Zone LampArray (prioritas 1):** `Usage Page 0x0059`, `Usage 0x0001` (protokol standar USB-IF HID LampArray 65-byte untuk LOQ Gen 10/11 dan Legion 24-Zone).
2. **4-Zone ITE (prioritas 2):** `PID 0xC9xx`, `Usage Page 0xFF89`, `Usage 0x00CC` (protokol 33-byte `0xCC 0x16` untuk LOQ Gen 8/9, Legion 4-Zone, dan IdeaPad Gaming 3).

### Matriks dukungan

| Seri Laptop | Generasi | Status | Keterangan |
| :--- | :---: | :---: | :--- |
| **Lenovo LOQ 15IRX9** (`83DV00A8ID`) | Gen 9 (2024) | **Teruji Langsung** | **Unit referensi utama** (Windows 11 Home Build `26300`, `ITE Device(8295)` `VID 0x048D / PID 0xC993`, keyboard internal `PID 0xC996`). Baik Python `v2.0.0` maupun Rust `v2.2.0` terverifikasi di hardware (seluruh 24 mode, isolasi Raw Input, hotkey global, dan skala brightness). |
| **Lenovo LOQ Gen 8** (`15IRH8`, `15APH8`, `16IRH8`, `16APH8`) | Gen 8 (2023) | Diperkirakan Kompatibel *(Belum Diuji)* | Khusus varian **4-Zone RGB** (bukan *White Backlight*) dengan controller ITE (`VID 0x048D`, `PID 0xC9xx`, `0xFF89/0x00CC`, protokol `0xCC 0x16`). PID terdeteksi otomatis. |
| **Lenovo LOQ Gen 9 Lainnya** (`15AHP9`, `15ARP9`, `15IAX9` 4-Zone) | Gen 9 (2024) | Diperkirakan Kompatibel *(Belum Diuji)* | Khusus SKU **4-Zone RGB** (sebagian SKU `15IAX9` memakai *White Backlight*; cek SKU/PSREF unit Anda). |
| **Lenovo LOQ Gen 10 & Gen 11 (24-Zone RGB)** (`15IRX10`, `17IRX10`, `15AHP10`, `15AHP11` 24-Zone) | Gen 10–11 (2025–2026) | **Beta *(15IRX10 Terkonfirmasi)*** | Memakai `LampArray` (`VID 0x048D`, `Usage Page 0x0059 / Usage 0x0001`). **Terkonfirmasi berjalan oleh pengguna (`15IRX10`).** Sudah mencakup pacing MCU `28/14 ms`, retry D3-wake, dan auto-promotion `WindowsLighting`. Tutup penuh **Legion Space** dan taruh `Dynamic Lighting Background Controller` di atas `Legion Lighting Controller` (atau matikan *Windows Dynamic Lighting* ke **Off** jika masih bentrok). |
| **Lenovo Legion 24-Zone RGB** (SKU LampArray `0x0059/0x0001`) | Gen 10+ (2025–2026) | **Beta *(Dilaporkan Pengguna)*** | Memakai protokol `LampArray` (`VID 0x048D`, `Usage Page 0x0059 / Usage 0x0001`) yang sama dengan LOQ 24-Zone. **Terkonfirmasi berjalan saat `Dynamic Lighting Background Controller` di urutan #1; menaikkan `WindowsLighting` otomatis saat startup / Reconnect.** Tutup penuh **Legion Space**. *(SKU Per-Key Spectrum terpisah — lihat di bawah.)* |
| **Lenovo Legion 4-Zone RGB** (`Legion 5`, `Legion 5 Pro`, `Legion Slim 5` 4-Zone) | Gen 6–9 | Diperkirakan Kompatibel *(Belum Diuji)* | SKU 4-Zone dengan controller ITE standar Lenovo (`VID 0x048D`, `PID 0xC9xx`, `0xFF89/0x00CC`). |
| **Lenovo IdeaPad Gaming 3 4-Zone RGB** | Gen 6–7 | Diperkirakan Kompatibel *(Belum Diuji)* | SKU 4-Zone RGB dengan controller ITE (`VID 0x048D`, `PID 0xC9xx`, `0xFF89/0x00CC`). |

### Belum didukung saat ini

- **1-Zone RGB, White Backlight, dan LOQ Essential.** Termasuk SKU **1-Zone RGB** (`LOQ 15AHP11` varian 1-Zone), **`LOQ Essential 15IAX9E`**, **`LOQ Essential 15IRX11`**, dan semua keyboard putih tunggal atau tanpa backlight.
- **Lenovo Legion Per-Key RGB (Spectrum 960-byte).** Memakai protokol Spectrum 960-byte (`0x03C0`) yang berbeda; ditunda sebagai opsi pasca-`v2.2.0` menunggu laporan `--diagnose` dan perangkat uji fisik.
- **Laptop RGB merek non-Lenovo** (**ASUS TUF / ROG**, **Acer Nitro / Predator**, **MSI**, **HP Victus / Omen**, **Gigabyte**, dll.). Filter ketat `VID 0x048D` mencegah pengiriman paket ke hardware vendor lain.

> [!TIP]
> Untuk cek apakah laptop kamu didukung, jalankan `--diagnose`:
> - **CMD:** `"%LOCALAPPDATA%\Programs\LOQ-RGB-Controller\LOQ-RGB-Controller.exe" --diagnose`
> - **PowerShell:** `& "$env:LOCALAPPDATA\Programs\LOQ-RGB-Controller\LOQ-RGB-Controller.exe" --diagnose`
>
> Lalu buka `%APPDATA%\LOQ-RGB-Controller\loq-rgb-diagnose.txt` (`C:\Users\<Username>\AppData\Roaming\LOQ-RGB-Controller\loq-rgb-diagnose.txt`) di File Explorer dan tempel isinya ke [Hardware Compatibility Report](https://github.com/RamliFarijiZamhuri/LOQ-RGB-Controller/issues/new?template=3_compatibility_request.yml).

---

## Apa yang Baru di v2.2.0 / v2.2.1 (Migrasi Native Rust)

- **Perbaikan output CLI `v2.2.1`:** Menempel otomatis ke console induk Windows (`AttachConsole`) saat menjalankan `--diagnose`, `--smoke-test`, `--demo`, atau `--probe-sensors`, sehingga output diagnostik tampil langsung di CMD/PowerShell sementara buka GUI biasa tetap tanpa jendela terminal.

- **Native Rust + Slint UI:** Slint 1.19 dengan software rendering (`renderer-software`, tidak membangunkan dGPU), alokasi GUI lazy saat `--minimized`, pause timer preview saat tersembunyi, dan TLS Windows SChannel (`ureq` tanpa `aws-lc-rs`/`ring`/`rustls`).
- **Ukuran biner jauh lebih kecil:** Installer Inno Setup LZMA2 hanya **`6.00 MB`** (~`14.7 MB` terpasang di disk termasuk uninstaller, dibanding `~100+ MB` pada build Python lama).
- **Pengaturan terpisah per mode:** `Brightness`, `Speed`, `Smoothness`, `Refresh rate`, dan `Palette` kini disimpan per mode di `config.json["mode_settings"]` (bar default penuh saat pertama dibuka; key top-level tetap sinkron untuk rollback aman ke Python `v2.0.0`/`v2.1.0`).
- **Animasi lebih halus & polesan UI:** `Quantum Ripple` lebih terang untuk 4-Zone maupun 24-Zone, transisi warna loop-wrap kontinu di `Dual Clash`/`Heartbeat`/`Step Ladder`, glow khusus saat klik di `ModeCard` (0% CPU saat diam), ikon **Reconnect** berputar, preset 1 baris fleksibel, Per-Monitor V2 DPI + guard drag mixed-DPI (`winit#4041`), live preview/layout saat resize, pemilih warna asinkron (`ChooseColorW`), teks status live (`CPU/RAM`, `WPM`, `Keys`), preview & pill sinkron brightness, serta tooltip hover `DYNAMIC_LIGHTING_HINT` di header.
- **Hardening IPC, Raw Input, & auto-updater:** Mengganti TCP `127.0.0.1:49152` dengan Windows **Named Pipe** (`\\.\pipe\LOQ-RGB-Controller-IPC-v1`, `PIPE_REJECT_REMOTE_CLIENTS` + timeout baca `500 ms`) yang mendukung `--cmd on|off|toggle|show`, `--mode`, dan `--profile`. Auto-update 1-klik terkunci ke repo resmi terverifikasi SHA-256 dengan progres `%`, penulisan atomik + hapus installer lama, cooldown cek latar belakang 2 jam, label retry, fallback browser GitHub, serta pembersihan otomatis cache `hDevice` Raw Input saat USB dicabut/wake.
- **Auto-promotion `WindowsLighting` 24-Zone & pesan `--diagnose`:** Di-port dari `dev` (`153da89`, `242328d`) — otomatis menaikkan `WindowsLighting` ke urutan #1 di HKCU (tanpa Admin) dan mencoba ulang sekali saat startup / **Reconnect** / sleep-wake jika 24-Zone LampArray terblokir, serta mengarahkan pengguna menyalin `%APPDATA%\LOQ-RGB-Controller\loq-rgb-diagnose.txt` setelah `--diagnose`.
- **Plugin eksternal `.py` dihentikan:** Dihapus di `v2.2.0` untuk menghindari beban interpreter Python tertanam dan risiko eksekusi kode arbitrer. Gunakan 24 mode bawaan, profil, serta warna/preset kustom.

---

## Fitur Utama

- **Deteksi otomatis hardware ITE (`VID 0x048D`).** `DriverManager` memindai **24-Zone LampArray** (`0x0059/0x0001`) terlebih dahulu, lalu **4-Zone ITE** (`PID 0xC9xx`, `0xFF89/0x00CC`), lengkap dengan pacing MCU `28 ms` (Multi) / `14 ms` (Range) dan retry USB D3-wake `25 ms` setelah idle `≥ 2 dtk`.
- **Native 24-Zone & downsampling `24 → 4`.** Semua 24 mode dirender di kanvas virtual 24 zona: dikirim 1:1 ke hardware 24-Zone atau dirata-rata per 6 zona ke hardware 4-Zone. Refresh rate live (`15 / 30 / 45 / 60 FPS`), *exponential smoothing*, dan *frame-diffing*.
- **Khusus keyboard internal (`Win32 Raw Input`).** **Ripple Type** dan **WPM Heatmap** memfilter `hDevice` (`\ACPI#` / `VID_048D`) sehingga keyboard eksternal USB/Bluetooth diabaikan, menahan pemicuan saat shortcut `Ctrl+Alt`, dan otomatis mendaftarkan ulang Raw Input setelah inisialisasi `winit`.
- **Shortcut global native (`RegisterHotKey`).** Berjalan di thread `GetMessageW` khusus dengan `MOD_NOREPEAT`, tetap responsif saat disembunyikan di background.
- **Background senyap, tray opsional, & Named Pipe IPC.** Default tersembunyi tanpa taskbar maupun ikon tray (`--minimized`, `X`, atau `Hide`), dengan toggle `Tray icon` opsional (klik kiri hide/show, klik kanan menu cepat). Membuka instance kedua meneruskan perintah lewat `\\.\pipe\LOQ-RGB-Controller-IPC-v1`.
- **Auto-updater 1-klik (SHA-256).** Cek latar belakang cooldown 2 jam saat buka/restore plus tombol manual **`Check Update`**. Mengunduh `Setup.exe` + `SHA256SUMS.txt` lewat TLS Windows SChannel dengan whitelist URL GitHub ketat, guard redirect per-hop, batas ukuran (`64 KB` / `150 MB`), dan verifikasi SHA-256 constant-time.
- **True Hardware Off & brightness aman (`1–4`).** Level `1–4` (`25% / 50% / 75% / 100%`) memakai software RGB scaling (`round_ties_even`). Saat **Off** atau **Ripple Type** diam, driver mengirim report Hardware Off asli.
- **Auto-reconnect Sleep/Wake & config persisten.** Mendeteksi resume lewat `WM_POWERBROADCAST` atau jeda frame `> 1 dtk`. Disimpan atomik ke `%APPDATA%\LOQ-RGB-Controller\config.json` (mempertahankan field Python/tidak dikenal dan membuat `.bak` saat migrasi). `Start with Windows` memakai Task Scheduler `ONLOGON` (`LOQ-RGB-Controller-AutoStart`) dengan fallback `HKCU\...\Run` (`LOQ-RGB-Controller`).

---

## Mode Pencahayaan Bawaan (24 Mode)

| # | Mode | Kanvas | Deskripsi |
| :-: | :--- | :---: | :--- |
| 1 | **Static** | 4-Zone | Warna solid kustom per zona (swatch `Z1–Z4`), *Sync all*, dan 6 preset cepat. |
| 2 | **Smooth Wave** | 24-Zone | Gelombang warna (`Left → Right` / `Right → Left`) mengikuti palet aktif. |
| 3 | **Cyberpunk Wave** | 24-Zone | Gelombang neon Cyan → Electric Blue → Ultraviolet → Hot Magenta. |
| 4 | **Ripple Type** | 24-Zone | Riak reaktif ketikan keyboard internal dengan opsi *Idle glow*, toggle palet/aksen, dan penghitung tombol live. |
| 5 | **Pulse & Scanner** | 24-Zone | Sub-mode **Pulse Center** dan **Cylon Scanner** dengan toggle palet/aksen. |
| 6 | **Aurora & Rain** | 24-Zone | Sub-mode **Aurora Borealis** dan **Raindrop Shimmer**. |
| 7 | **Screen Ambilight** | 4-Zone | Menyampel 4 strip vertikal layar lewat Windows GDI (`StretchBlt`, tanpa membangunkan dGPU di mode Hybrid) + slider *Vibrance*. |
| 8 | **System Monitor** | 4-Zone | Beban **CPU** di Zona 1–2 dan **RAM** di Zona 3–4 lewat Win32 (`GetSystemTimes` / `GlobalMemoryStatusEx`) + readout status live. |
| 9 | **Breathing Glow** | 24-Zone | Fade palet/aksen ber-kurva gamma yang berganti warna mulus di titik paling redup. |
| 10 | **WPM Heatmap** | 24-Zone | Kecepatan ketik live keyboard internal dari Biru Dingin → Hijau → Oranye → Merah + readout WPM live. |
| 11 | **Campfire** | 24-Zone | Bara api hangat merah, oranye, dan kuning berkedip lembut. |
| 12 | **Lightning Storm** | 24-Zone | Latar badai gelap dengan kilatan petir putih-cyan tajam. |
| 13 | **Heartbeat** | 24-Zone | Ritme denyut ganda dari tengah dengan pergeseran palet kontinu. |
| 14 | **Matrix Pulse** | 24-Zone | Aliran pulse digital melintasi seluruh 24 zona (palet atau aksen kustom). |
| 15 | **Starlight** | 24-Zone | Langit gelap dengan kerlip bintang acak lembut. |
| 16 | **Police Strobe** | 24-Zone | Strobo darurat bergantian Zona 1–2 (merah) dan Zona 3–4 (biru). |
| 17 | **Glitch Cyber** | 24-Zone | Warna dasar tenang yang sesekali diselingi kilatan glitch neon cepat. |
| 18 | **Party Burst** | 24-Zone | Letupan warna zona acak energik mengikuti pengaturan Speed. |
| 19 | **Meteor Shower** | 24-Zone | Meteor terang meluncur melintasi 24 zona dengan ekor memudar. |
| 20 | **Dual Clash** | 24-Zone | Dua bola warna berlawanan bertabrakan di tengah dan memantul (2 warna kustom + *Sync both*, atau pergeseran palet kontinu). |
| 21 | **Music Visualizer** | 24-Zone | Peak meter audio sistem WASAPI *read-only* (`Center Out` / `Left → Right`, 4 warna zona kustom + *Sync all* + preset, tanpa akses mikrofon). |
| 22 | **Color Cycle** | 24-Zone | Siklus warna halus seluruh keyboard mengikuti palet aktif. |
| 23 | **Quantum Ripple** | 24-Zone | Riak interferensi harmonik lebih terang yang disetel untuk keyboard 4-Zone dan 24-Zone. |
| 24 | **Step Ladder** | 24-Zone | Gelombang tangga *smoothstep* (4 warna zona kustom + *Sync all* + preset, atau pergeseran palet kontinu). |

> **Catatan Screen Ambilight:** Memakai capture Windows GDI tanpa context GPU, sehingga tidak membangunkan dGPU pada mode Hybrid/Optimus (di mode dGPU-only/MUX atau layar eksternal yang terhubung ke dGPU, capture membaca framebuffer dGPU aktif). Keterbatasan GDI: hanya monitor utama, konten ber-DRM atau sebagian game *exclusive fullscreen* dapat tampil hitam, dan HDR Windows belum di-*tone-map*.

---

## Shortcut Keyboard Global (Win32 `RegisterHotKey`)

Shortcut tetap aktif saat GUI tersembunyi (`X` / `Hide` / `--minimized`) dan mendukung ketukan beruntun sambil menahan `Ctrl + Alt`:

| Shortcut | Aksi |
| :--- | :--- |
| `Ctrl + Alt + Space` | Dengan `>= 2` favorit (★): siklus **Favorit → Off → Favorit pertama**. Dengan `< 2` favorit: siklus **semua 24 mode → Off → Static**. |
| `Ctrl + Alt + ↑` | Naikkan **Brightness** (+1, level `1–4`) untuk mode aktif. |
| `Ctrl + Alt + ↓` | Turunkan **Brightness** (-1, level `1–4`) untuk mode aktif. |

Untuk menutup proses latar belakang sepenuhnya, klik **`Quit`** di kanan bawah (atau klik kanan ikon tray → **Quit**).

---

## Struktur Proyek

```text
loq-rgb-controller/
├── Cargo.toml                  # Profil release: opt-level="z", lto, codegen-units=1, strip, panic="abort"
├── build.rs                    # Mengompilasi UI Slint dari ui/main.slint
├── ui/
│   ├── controls.slint          # Keycap, SlidingSegBar, PillBtn, PaletteBtn, ToggleSwitch, SwatchBtn, StormSlider
│   ├── mode_card.slint         # ModeCard dengan FX klik 24 mode & glow khusus klik
│   ├── deck_preview.slint      # Live preview miniatur keyboard LOQ 15IRX9 24->4 (read-only)
│   └── main.slint              # MainWindow (layout responsif Storm Grey Matte 2/3 kolom)
├── src/
│   ├── main.rs                 # CLI, Per-Monitor V2 DPI, guard single-instance, bootstrap GUI lazy, loop preview
│   ├── ui_wiring.rs            # Callback Slint, cek update latar belakang 2 jam & alur installer 1-klik
│   ├── app_state.rs            # SharedStatus, pengaturan per mode, preset, helper config kompatibel Python
│   ├── config.rs               # Persistensi config.json atomik + #[serde(flatten)] retensi field tak dikenal
│   ├── diagnose.rs             # Laporan HID --diagnose read-only
│   ├── log.rs                  # Log tracing harian di %APPDATA%\LOQ-RGB-Controller\logs
│   ├── updater.rs              # HTTPS SChannel, guard URL repo/redirect, installer SHA-256 atomik
│   ├── tests.rs                # Unit test (15 test: driver, mode, config, updater, IPC, autostart)
│   ├── drivers/                # Trait HidTransport + MockTransport, ite_4zone, lamparray_24zone, DriverManager
│   ├── engine/                 # RgbEngine (24->4, smoothing, diffing), thread runner, palet
│   ├── modes/                  # mod.rs, wave.rs, reactive.rs, effects/ (11 file mode terpisah)
│   └── platform/               # ambilight, audio, autostart, hotkeys, ipc, power, raw_input, sysmon, win_shell
├── installer/
│   └── LOQ-RGB-Setup.iss       # Installer Inno Setup 6 khusus Rust per-user (hapus _internal lama saat upgrade)
├── docs/
│   └── screenshots/            # Screenshot pratinjau dashboard
├── .github/workflows/
│   ├── ci.yml                  # fmt, clippy, check, test & artefak preview Inno Setup
│   └── release.yml             # Auto-release saat push tag v*.*.* & dispatch manual (Setup.exe + SHA256SUMS.txt)
└── assets/                     # Ikon aplikasi (.ico/.png) & font bundled Montserrat
```

---

## Protokol Hardware

### 4-Zone (USB HID 33-Byte Feature Report)

Target: `VID 0x048D`, `PID 0xC9xx`, `Usage Page 0xFF89`, `Usage 0x00CC` (`send_feature_report`).

| Indeks Byte | Aktif | Hardware Off | Keterangan |
| :---: | :---: | :---: | :--- |
| `0` | `0xCC` | `0xCC` | Report ID |
| `1` | `0x16` | `0x16` | Header kontrol RGB |
| `2` | `0x01` | `0x00` | Mode (`0x01` = Static software-driven, `0x00` = Off) |
| `3` | `0x01`–`0x04` | `0x01` | Level Speed (`1–4`, default `4`) |
| `4` | `0x02` | `0x00` | Hardware Brightness (dikunci ke `0x02` High; level 1–4 diskalakan di RGB `25/50/75/100%`) |
| `5..16` | `12 byte RGB` | `0x00` | `Z1_R, Z1_G, Z1_B, ..., Z4_R, Z4_G, Z4_B` (integer `0–255`) |
| `17..32` | `0x00` | `0x00` | Padding nol |

### 24-Zone (USB-IF HID LampArray 65-Byte Feature Report — Beta)

Target: `VID 0x048D`, `Usage Page 0x0059`, `Usage 0x0001`.

- **Control (`0x06`, 2 byte):** `[0x06, 0x00]` mengambil kendali host (mematikan mode otonom firmware).
- **Range Update (`0x05`, 65 byte):** Satu paket untuk warna solid atau *Turn Off* (`start=0`, `end=23`, `R, G, B, 0x01`).
- **Multi Update (`0x04`, 3 × 65 byte):** Tiga paket × 8 zona (`0..7`, `8..15`, `16..23`) dengan `commit_flag=0x01` pada paket ketiga untuk animasi 24-zona independen.

---

## Build & Menjalankan dari Source (Rust)

### Prasyarat
- **Windows 10 / 11 (64-bit)** dengan MSVC Build Tools (`link.exe` / workload C++ desktop).
- **Rust stable** (`rustup`).

### 1. Jalankan pemeriksaan & unit test
```powershell
cargo fmt --check
cargo clippy --all-targets -- -D warnings
cargo test
```

### 2. Build & jalankan
```powershell
# Build biner native teroptimasi
cargo build --release

# Tampilkan GUI (atau restore instance yang sedang berjalan)
.\target\release\loq-rgb-controller.exe

# Mulai diam-diam di background (alokasi GUI lazy)
.\target\release\loq-rgb-controller.exe --minimized

# Kontrol CLI (diteruskan lewat Named Pipe IPC)
.\target\release\loq-rgb-controller.exe --cmd on
.\target\release\loq-rgb-controller.exe --cmd off
.\target\release\loq-rgb-controller.exe --cmd toggle
.\target\release\loq-rgb-controller.exe --profile profile_2
.\target\release\loq-rgb-controller.exe --mode breathing_glow

# Diagnostik hardware & sensor (menyimpan laporan ke %APPDATA%\LOQ-RGB-Controller\loq-rgb-diagnose.txt)
.\target\release\loq-rgb-controller.exe --diagnose
.\target\release\loq-rgb-controller.exe --smoke-test
.\target\release\loq-rgb-controller.exe --probe-sensors
```

### 3. Build Windows Installer (`Setup.exe`, per-user tanpa Admin)
Membutuhkan [Inno Setup 6](https://jrsoftware.org/isinfo.php):
```powershell
& "C:\Program Files (x86)\Inno Setup 6\ISCC.exe" `
  /DMyAppVersion=2.2.1 `
  "/DSourceExe=$(Resolve-Path target\release\loq-rgb-controller.exe)" `
  installer\LOQ-RGB-Setup.iss
```
Output: `dist\LOQ-RGB-Controller-v2.2.1-Setup.exe`. Upgrade di atas Python `v2.0.0`/`v2.1.0` otomatis membersihkan file lama `{app}\_internal\` sambil menjaga `%APPDATA%\LOQ-RGB-Controller\config.json`.

> Karena biner belum ditandatangani dengan sertifikat Authenticode berbayar, Windows SmartScreen dapat menampilkan peringatan saat pertama kali dijalankan. Verifikasi integritas file dengan `SHA256SUMS.txt` atau build langsung dari source.

---

## Troubleshooting

- **Windows SmartScreen ("Windows protected your PC"):** Klik **More info → Run anyway** (build open-source tanpa tanda tangan), atau verifikasi unduhan dengan `SHA256SUMS.txt`.
- **Berkedip atau warna saling berebut:** Nonaktifkan efek RGB di **Lenovo Vantage** / **Legion Space**, taruh **Dynamic Lighting Background Controller** di urutan **#1** pada `Settings → Personalization → Dynamic Lighting → Background light control`, atau matikan **Windows Dynamic Lighting** ke **Off**.
- **Perangkat HID tidak terdeteksi / 24-Zone gagal terhubung:** Arahkan kursor ke badge status di kanan atas header untuk melihat tooltip error, atau jalankan `--diagnose`, lalu buka `%APPDATA%\LOQ-RGB-Controller\loq-rgb-diagnose.txt` dan salin isinya ke GitHub Issue. Pada model **24-Zone (LOQ Gen 10/11 & Legion)**, **tutup penuh Legion Space** (system tray / Task Manager) lalu klik tombol refresh di header (otomatis menaikkan **Dynamic Lighting Background Controller** kembali ke urutan **#1**); jika masih gagal, geser manual **Dynamic Lighting Background Controller** di atas **Legion Lighting Controller** atau matikan **Windows Dynamic Lighting** ke **Off**.
- **Debugging mode reaktif / Raw Input:** Cek log harian di `%APPDATA%\LOQ-RGB-Controller\logs\loq-rgb.log.*` — aplikasi mencatat jalur keyboard yang terdeteksi (`INTERNAL` vs `EXTERNAL`) serta status updater/HID.
- **Jendela tidak terbuka kembali:** Menjalankan `.exe` sekali lagi mengirim perintah `SHOW` lewat Named Pipe (`\\.\pipe\LOQ-RGB-Controller-IPC-v1`) untuk memunculkan jendela yang sudah aktif.

---

## Dukung Proyek

Proyek ini gratis dan open-source. Jika bermanfaat di laptop Anda, Anda dapat memberi tip atau mendukung pembaruan berikutnya:

- **SociaBuzz:** [sociabuzz.com/farraway/tribe](https://sociabuzz.com/farraway/tribe) *(internasional & Indonesia — kartu, Apple/Google Pay, PayPal, QRIS, e-wallet)*
- **Saweria:** [saweria.co/FarrAway](https://saweria.co/FarrAway) *(Indonesia — QRIS, e-wallet, transfer bank lokal)*
- **Non-finansial:** Beri bintang pada repo, laporkan bug, atau kirim hasil `--diagnose` dari model lain

Anda juga dapat menggunakan tombol **Sponsor** di bagian atas halaman repositori.

---

## Disclaimer & Lisensi

- Aplikasi ini mengontrol lampu keyboard melalui USB HID software report standar dan tidak memodifikasi firmware EC/keyboard. Gunakan dengan risiko Anda sendiri.
- Berlisensi **[GNU GPLv3](LICENSE)** — bebas digunakan, dimodifikasi, dan dibagikan selama turunan tetap open-source dengan lisensi yang sama. *(Rilis sebelumnya `v1.0.0 – v2.0.0-beta.1` dirilis di bawah lisensi MIT.)*
