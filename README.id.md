<p align="center">
  <img src="assets/app_icon.png" alt="Logo LOQ RGB Controller" width="88" height="88" />
</p>

<h1 align="center">Lenovo LOQ RGB Controller</h1>

<p align="center">
  Kontrol keyboard <b>4-Zone RGB</b> &amp; <b>24-Zone LampArray (Beta)</b> untuk laptop Lenovo LOQ di Windows.<br />
  <sub>Ringan, tanpa hak Administrator, tanpa memodifikasi firmware.</sub>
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
  <a href="README.md">English</a> · <b>Bahasa Indonesia</b> &nbsp;|&nbsp;
  <a href="#kompatibilitas-perangkat">Kompatibilitas</a> ·
  <a href="https://github.com/RamliFarijiZamhuri/LOQ-RGB-Controller/issues/new?template=3_compatibility_request.yml">Laporkan Hardware</a> ·
  <a href="#troubleshooting">Troubleshooting</a> ·
  <a href="#dukung-proyek">Dukung</a>
</p>

---

Teruji penuh di **Lenovo LOQ 15IRX9 (`83DV00A8ID`)** dengan `ITE Device(8295)` (`VID 0x048D / PID 0xC993`, keyboard internal `PID 0xC996`). Dukungan **24-Zone LampArray *(Beta)*** untuk **Lenovo LOQ Gen 10/11** aktif otomatis lewat `DriverManager` melalui USB HID Feature Report.

> [!NOTE]
> **Download rilis terbaru (`v2.0.0`):** Unduh **[LOQ-RGB-Controller-v2.0.0-Setup.exe](https://github.com/RamliFarijiZamhuri/LOQ-RGB-Controller/releases/latest)** beserta `SHA256SUMS.txt` di halaman [GitHub Releases](https://github.com/RamliFarijiZamhuri/LOQ-RGB-Controller/releases/tag/v2.0.0). Installer ini per-user (tanpa hak Admin), menjaga `config.json` saat upgrade, dan mendukung pembaruan 1-klik langsung dari dalam aplikasi.

> [!WARNING]
> **Hindari konflik dengan software RGB lain.**
> Aplikasi ini mengirim paket langsung ke controller USB HID Lenovo ITE (`0x048D`). Menjalankan dua pengendali RGB bersamaan akan membuat lampu keyboard berkedip karena berebut jalur HID yang sama.
> - **Lenovo Vantage / Legion Space:** Matikan profil RGB bawaan atau izin background-nya — di **LOQ Gen 10/11**, **tutup penuh Legion Space** dari system tray / Task Manager (menutup jendelanya saja sering masih mengunci akses keyboard). Alternatif: pakai **Lenovo Legion Toolkit** dengan *Disable Lenovo Vantage*. Jika perlu membuka Vantage/Legion Space, matikan sementara aplikasi ini dengan `Ctrl + Alt + Space` sampai **Off**.
> - **Software RGB pihak ketiga:** Jangan jalankan bersamaan dengan modul RGB **Lenovo Legion Toolkit**, **L5P-Keyboard-RGB**, **OpenRGB**, atau utilitas HID ITE lain.
> - **Windows Dynamic Lighting:** Pada model 24-Zone (`0x0059`), **Legion Space** bisa menempatkan `Legion Lighting Controller` di atas `Dynamic Lighting Background Controller` pada `Settings → Personalization → Dynamic Lighting → Background light control`. Menaruh `Dynamic Lighting Background Controller` di urutan **#1** tetap jalan walau Dynamic Lighting **On** (aplikasi juga otomatis menaikkannya saat startup / **Reconnect**). Mematikan Dynamic Lighting ke **Off** tetap jadi opsi paling aman kalau warna masih berkedip atau kembali ke efek Windows saat idle.
> - **Shortcut `Fn + Space`:** Hindari menekan `Fn + Space` (bawaan EC Lenovo) saat aplikasi aktif; pakai `Ctrl + Alt + Space` milik aplikasi ini.

---

## Pratinjau Antarmuka

<p align="center">
  <img src="docs/screenshots/dashboard-full.jpg" alt="Tampilan Utama LOQ RGB Controller" width="760" />
  <br />
  <sub><b>Dashboard utama (Storm Grey Matte).</b> Grid 20 mode dan profil di kiri, Live Preview miniatur keyboard LOQ dan kontrol di kanan, indikator controller serta tombol auto-update di kanan atas.</sub>
</p>

| Grid 20 Mode, Profiles `1–4`, & `Favorites (★)` | Live Preview `24→4` Zona & Kontrol | Opsi Mode, Shortcut Keycaps, & Utilitas |
| :---: | :---: | :---: |
| <img src="docs/screenshots/modes-and-profiles.jpg" alt="Grid 20 Mode dan Profile Tabs" width="320" /> | <img src="docs/screenshots/live-preview-controls.jpg" alt="Live Preview dan Kontrol" width="210" /> | <img src="docs/screenshots/shortcuts-and-actions.jpg" alt="Shortcut dan Utilitas Background" width="320" /> |
| Simpan 4 profil + `Off`, pratinjau hover di tiap kartu, dan bintang `★` untuk filter serta siklus `Ctrl+Alt+Space`. | Miniatur keyboard LOQ (`Z1–Z4`) live 60 FPS, `Brightness`/`Speed` `1–4`, `Smoothness` (`0–100%`), `Refresh rate`, dan 4 palet. | Kontrol kontekstual per mode, keycap shortcut, toggle `Auto-start` dan `Tray icon`, serta tombol `Hide` / `Quit`. |

> *Klik gambar mana saja untuk melihat ukuran penuh.*

---

## Kompatibilitas Perangkat

Aplikasi ini tidak mengunci satu PID (*Product ID*) tertentu. [`DriverManager`](core/drivers/manager.py) memindai dua jalur hardware Lenovo ITE (`VID 0x048D`) saat startup:

1. **24-Zone LampArray (prioritas 1):** `Usage Page 0x0059`, `Usage 0x0001` (protokol USB-IF HID LampArray 65-byte untuk LOQ Gen 10/11).
2. **4-Zone ITE (prioritas 2):** `PID 0xC9xx`, `Usage Page 0xFF89`, `Usage 0x00CC` (protokol 33-byte `0xCC 0x16` untuk LOQ Gen 8/9, Legion 4-Zone, dan IdeaPad Gaming 3).

### Status dukungan

| Seri Laptop | Generasi | Status | Keterangan |
| :--- | :---: | :---: | :--- |
| **Lenovo LOQ 15IRX9** (`83DV00A8ID`) | Gen 9 (2024) | **Teruji Langsung** | **Unit referensi utama** (Windows 11 Home Build `26300`, `ITE Device(8295)` `VID 0x048D / PID 0xC993`, keyboard internal `PID 0xC996`). Hasil `benchmark_hardware.py`: 60 FPS `120/120` paket (`avg 1.02 ms`, `p95 1.22 ms`, `max 1.62 ms`, `0 error`), idle keep-alive (`1` engine packet) + wake (`12.32 ms`), reconnect (`110.02 ms`), Sleep/Wake dan `powercfg /requests` bersih, soak test stabil, isolasi keyboard eksternal di `Ripple Type`/`WPM Heatmap`, serta installer `Setup.exe` (install, upgrade, uninstall) bersih. |
| **Lenovo LOQ Gen 8** (`15IRH8`, `15APH8`, `16IRH8`, `16APH8`) | Gen 8 (2023) | Diperkirakan Kompatibel *(Belum Diuji Fisik)* | Khusus varian **4-Zone RGB** (bukan *White Backlight*) dengan chip ITE (`VID 0x048D`, `PID 0xC9xx`, `0xFF89/0x00CC`, protokol `0xCC 0x16`). PID dideteksi otomatis. |
| **Lenovo LOQ Gen 9 Lainnya** (`15AHP9`, `15ARP9`, `15IAX9` varian 4-Zone) | Gen 9 (2024) | Diperkirakan Kompatibel *(Belum Diuji Fisik)* | Khusus SKU **4-Zone RGB** (sebagian SKU `15IAX9` hanya *White Backlight*, cek spesifikasi SKU/PSREF unit Anda). |
| **Lenovo LOQ Gen 10 & Gen 11 (24-Zone RGB)** (`15IRX10`, `17IRX10`, `15AHP10`, `15AHP11` varian 24-Zone) | Gen 10–11 (2025–2026) | **Beta *(15IRX10 Terkonfirmasi)*** | Memakai [`LampArray24ZoneDriver`](core/drivers/lamparray_24zone.py) (`VID 0x048D`, `Usage Page 0x0059 / Usage 0x0001`). **Terkonfirmasi berjalan oleh pengguna (`15IRX10`).** Sudah mencakup pacing MCU `28/14 ms`, retry D3-wake, dan auto-promotion `WindowsLighting`. Tutup penuh **Legion Space** dan taruh `Dynamic Lighting Background Controller` di atas `Legion Lighting Controller` (atau matikan *Windows Dynamic Lighting* ke **Off** jika masih bentrok). |
| **Lenovo Legion 24-Zone RGB** (SKU LampArray `0x0059/0x0001`) | Gen 10+ (2025–2026) | **Beta *(Dilaporkan Pengguna)*** | Memakai protokol [`LampArray24ZoneDriver`](core/drivers/lamparray_24zone.py) (`VID 0x048D`, `Usage Page 0x0059 / Usage 0x0001`) yang sama dengan LOQ 24-Zone. **Terkonfirmasi berjalan saat `Dynamic Lighting Background Controller` di urutan #1; menaikkan `WindowsLighting` otomatis saat startup / Reconnect.** Tutup penuh **Legion Space**. *(SKU Per-Key Spectrum terpisah — lihat di bawah.)* |
| **Lenovo Legion 4-Zone RGB** (`Legion 5`, `Legion 5 Pro`, `Legion Slim 5` varian 4-Zone) | Gen 6–9 | Diperkirakan Kompatibel *(Belum Diuji Fisik)* | Khusus varian 4-Zone dengan controller ITE standar Lenovo (`VID 0x048D`, `PID 0xC9xx`, `0xFF89/0x00CC`). |
| **Lenovo IdeaPad Gaming 3 4-Zone RGB** | Gen 6–7 | Diperkirakan Kompatibel *(Belum Diuji Fisik)* | Khusus varian 4-Zone RGB dengan chip ITE (`VID 0x048D`, `PID 0xC9xx`, `0xFF89/0x00CC`). |

### Belum / tidak didukung

- **1-Zone RGB, White Backlight, dan LOQ Essential.** Mencakup SKU **1-Zone RGB** (`LOQ 15AHP11` varian 1-Zone), **`LOQ Essential 15IAX9E`**, **`LOQ Essential 15IRX11`**, dan semua SKU berlampu putih tunggal atau tanpa backlight.
- **Lenovo Legion Per-Key RGB (Spectrum 960-byte).** Memakai protokol Spectrum 960-byte (`0x03C0`) yang berbeda.
- **Laptop RGB merek non-Lenovo** (**ASUS TUF / ROG**, **Acer Nitro / Predator**, **MSI**, **HP Victus / Omen**, **Gigabyte**, dll.). Filter ketat `VID 0x048D` menjaga paket tidak salah kirim ke hardware merek lain.

> [!TIP]
> Jalankan `LOQ-RGB-Controller.exe --diagnose` (atau `.\.venv\Scripts\python.exe main.py --diagnose` dari source) untuk melihat interface `VID 0x048D` yang cocok (`[MATCH 24-Zone LampArray]` atau `[MATCH 4-Zone]`). Setelah selesai, buka `%APPDATA%\LOQ-RGB-Controller\loq-rgb-diagnose.txt`, salin isinya, lalu tempel di [Hardware Compatibility Report](https://github.com/RamliFarijiZamhuri/LOQ-RGB-Controller/issues/new?template=3_compatibility_request.yml).

---

## Apa yang Baru di v2.0.0

- **Multi-Device & 24-Zone LampArray *(Beta)* (`core/drivers/`, `core/engine.py`).** `DriverManager` otomatis memindai **24-Zone USB-IF HID LampArray (`0x0059/0x0001`, 65-byte)** terlebih dahulu untuk LOQ Gen 10/11, lalu **4-Zone ITE (`PID 0xC9xx`, `0xFF89/0x00CC`, 33-byte)** untuk LOQ Gen 8/9 dan Legion 4-Zone. Termasuk active probe Report `0x06`, output 24-Zone native di `RGBEngine`, subjudul header dinamis (`4-Zone` / `24-Zone Controller`), dan `--diagnose` multi-target.
- **Hardening Auto-Updater & Cek Manual (`core/updater.py`, `ui/widgets.py`, `main.py`, `installer/LOQ-RGB-Setup.iss`).** Unduhan `Setup.exe` disimpan di folder privat per-user `%LOCALAPPDATA%\LOQ-RGB-Controller\Updates\` (installer lama otomatis dihapus dan folder ikut dibersihkan saat uninstall). Tombol `Check Update` kini selalu tampil di header untuk cek rilis manual kapan saja (`Checking…` / `Up to date` / `Offline`) dan otomatis berubah menjadi `Update vX.Y.Z` saat versi baru tersedia. Perbandingan SemVer juga diperbaiki agar pre-release (`v2.0.0-beta.1`) otomatis menerima update ke `v2.0.0` stabil.
- **Perbaikan Fokus Tombol `Space` (`main.py`).** Fokus keyboard pada tombol UI dinonaktifkan (`NoFocus`) agar menekan **Spasi** di dalam aplikasi (misalnya saat mengetes `Ripple Type`) tidak lagi memicu tombol `Favorites` atau `Quit`.
- **Pembersihan Kode & Rilis Ringkas.** Lifecycle HID dan retry USB D3 disatukan ke `PersistentHidDriver`. Dua font mati `Rajdhani-*.ttf` (`-791 KB`), dead code/import, dan `test_hardware.py` lama dihapus. Rilis GitHub disederhanakan menjadi **1 file `Setup.exe` + `SHA256SUMS.txt`** (`67` unit test otomatis lulus).

<details>
<summary><b>Riwayat perubahan sebelumnya (v1.1.0 – v1.5.0)</b></summary>

### v1.5.0
- **Re-check update otomatis tanpa Quit (`core/updater.py`, `main.py`):** Cek ulang rilis baru saat jendela dibuka dari background dengan cooldown **2 jam** setelah cek berhasil (aman dari batas rate-limit GitHub), dan langsung mengulang jika cek awal saat boot gagal karena offline.
- **Adaptive sleep `Ripple Type` (`core/engine.py`, `modes/ripple_type.py`):** Polling diturunkan ke ~5 Hz saat diam total dan bangun dalam `<1 ms` pada ketukan tombol pertama.
- **Keamanan plugin (`modes/loader.py`, `core/engine.py`):** Guard `ast.parse()` ringan memblokir import/call berisiko (`os`, `subprocess`, `socket`, `shutil`, `ctypes`, `sys`, `eval`, `exec`) sebagai *defense-in-depth*, ditambah batas **5× error render beruntun** yang otomatis mengalihkan mode bermasalah ke `static`.

### v1.4.1
- **CLI `--diagnose` di `.exe` (`main.py`):** Mengekspor model laptop, versi Windows, dan daftar interface HID `VID 0x048D` ke `%APPDATA%\LOQ-RGB-Controller\loq-rgb-diagnose.txt` secara *read-only*.
- **Pesan karantina Windows Defender (`main.py`):** Menjelaskan `WinError 225` / `FileNotFoundError` saat `Setup.exe` diblokir Defender beserta langkah unduh manual.
- **Issue template ([3_compatibility_request.yml](.github/ISSUE_TEMPLATE/3_compatibility_request.yml)):** Menambahkan instruksi `--diagnose`. (`52` unit test otomatis.)

### v1.4.0
- **1-Click In-App Auto-Updater (`core/updater.py`, `main.py`, `installer/LOQ-RGB-Setup.iss`):** Pill **`Update vX.Y.Z`** mengunduh `Setup.exe` + `SHA256SUMS.txt` dari domain resmi GitHub dengan progres `%`, memverifikasi SHA-256 (`hmac.compare_digest`, file temp dihapus jika tidak cocok), lalu menjalankan upgrade senyap (`/SILENT /CLOSEAPPLICATIONS /RELAUNCH=1`) tanpa menghapus `config.json`.
- **Fallback mode portable & unit tests (`tests/test_updater.py`):** Otomatis membedakan instalasi Inno Setup (`unins000.exe`) dari mode portable/dev. (`50` unit test otomatis di Python `3.10`, `3.12`, `3.13`.)

### v1.3.0
- **In-App Update Checker (`core/updater.py`):** Cek rilis terbaru via GitHub Releases API secara non-blocking dengan stdlib murni (aman saat offline).
- **Toggle System Tray opsional (`Show tray icon`):** Default tetap **OFF** (*full silent background*); saat aktif, menyediakan menu klik-kanan cepat (*Open*, *Profile 1–4*, *Toggle LEDs On/Off*, *Quit*).
- **Perbaikan audit:** Native Win32 `HWND` saat `--minimized` (menerima `WM_POWERBROADCAST` & `WM_ENDSESSION`), pause timer UI saat tersembunyi, perbaikan leak `QPropertyAnimation` di `AnimatedFadeStack`, autostart Task Scheduler XML & cleanup uninstaller, hardening `Screen Ambilight` & `InternalKeyboardMonitor`, `SO_EXCLUSIVEADDRUSE` IPC, `ConfigManager.save()` thread-safe, cold-start `Off` tanpa kedipan, `--cmd on`/`toggle` memulihkan `last_active_mode`, debounce slider, serta benchmark `RGBEngine` keep-alive aktual (`45` unit test).

### v1.2.2
- **Animasi klik & ambient 20 mode (`ui/fx.py`):** Overlay *click-through* (0% CPU saat diam, menghormati `prefers-reduced-motion`), *cursor sheen*, *neighbor micro-nudge*, pantulan bintang `#F59E0B`, dan dukungan tombol **`Ctrl` & `Alt` tunggal** di `Ripple Type`.
- **Startup lebih cepat (`main.py`, `core/autostart.py`):** Engine HID berjalan lebih dulu sebelum widget Qt dibangun, ditambah dukungan Task Scheduler `ONLOGON` dengan fallback `HKCU\...\Run`.
- **Benchmark & CI:** Menambahkan `benchmark_hardware.py`, smoke test `.exe` di CI (`--minimized` + IPC `--cmd off/show`), matriks Python `3.10 / 3.12 / 3.13`, dan auto release notes beserta `SHA256SUMS.txt`.

### v1.2.1
- Menambahkan Windows Installer Inno Setup 6 (`installer/LOQ-RGB-Setup.iss`, per-user tanpa Admin), matriks CI Python `3.10` & `3.12`, hasil uji fisik LOQ 15IRX9, peringatan keamanan plugin eksternal, dan pemisahan target FPS vs laju HID efektif.

### v1.2.0
- Menambahkan kontrol CLI via IPC (`--cmd on/off/toggle`, `--profile`, `--mode`), hardening error HID/engine/config/plugin (`config.json.corrupt.bak`), 20 unit test otomatis, workflow CI/Release GitHub Actions, dan badge controller dinamis.

### v1.1.0
- Menambah 12 mode baru (total 20 mode), desain Storm Grey Matte dengan miniatur keyboard LOQ 15IRX9, layout responsif 2/3 kolom, Win32 `RegisterHotKey` (`MOD_NOREPEAT`), Profiles `1–4` & Favorites (`★`), dan font lokal bundled `Montserrat`.

</details>

---

## Fitur Utama

- **Auto-detect hardware ITE (`VID 0x048D`).** `DriverManager` memindai **24-Zone LampArray** (`0x0059/0x0001`) lebih dulu, lalu **4-Zone ITE** (`PID 0xC9xx`, `0xFF89/0x00CC`), sehingga tidak mengunci satu PID dan tidak salah menyambung ke perangkat ITE lain.
- **Native 24-Zone dan downsampling `24 → 4`.** Animasi dirender pada kanvas virtual 24 zona: dikirim 1:1 ke hardware 24-Zone *(Beta)* atau dirata-rata per 6 zona ke 4 zona fisik. Target refresh rate bisa diatur live (`15 / 30 / 45 / 60 FPS`) dengan *exponential smoothing* (lerp) dan *frame-diffing* untuk melewati paket yang perubahannya kecil/identik agar MCU tidak terbebani.
- **24 mode plugin modular.** Dimuat otomatis dari `modes/` atau folder eksternal `plugins/` di sebelah `.exe`.
- **Khusus keyboard internal (`Win32 Raw Input`).** Mode **Ripple Type** dan **WPM Heatmap** memfilter `hDevice` (`ACPI#` / `VID_048D`), sehingga ketikan dari keyboard eksternal (USB / Bluetooth) diabaikan.
- **Shortcut global native (`RegisterHotKey`).** Berjalan di thread message-loop `GetMessageW` khusus dengan `MOD_NOREPEAT`, tetap aktif di background dan tahan ketukan cepat beruntun.
- **Background senyap, tray opsional, dan single-instance IPC.** Default tanpa ikon tray maupun taskbar saat disembunyikan (`--minimized`, `X`, atau `Hide`), dengan opsi toggle `Tray icon`. Membuka `.exe` kedua kalinya mendeteksi Windows Mutex (`ERROR_ALREADY_EXISTS`), mengirim `"SHOW"` lewat `127.0.0.1:49152`, lalu menampilkan jendela yang sudah aktif.
- **Auto-updater 1-klik (SHA-256).** Mengecek rilis GitHub di background (non-blocking, cooldown 2 jam) dan memverifikasi `SHA256SUMS.txt` sebelum menjalankan `Setup.exe` dari `%LOCALAPPDATA%\LOQ-RGB-Controller\Updates\`.
- **True Hardware Off & brightness aman (`1–4`).** Level `1–4` (`25% / 50% / 75% / 100%`) diatur lewat software RGB scaling dengan `byte[4]` dikunci ke `2` (High). Saat **Off** atau **Ripple Type** diam, driver mengirim paket Hardware Off (`byte[2]=0x00, byte[4]=0x00`) agar LED padam total.
- **Auto-reconnect setelah Sleep/Wake.** Mendeteksi wake lewat `WM_POWERBROADCAST` (`0.4 detik`) maupun lompatan waktu loop `> 1 detik`, menutup handle basi, re-enumerate dengan backoff `0.5 detik`, dan mengirim ulang profil terakhir.
- **Config persisten & auto-start.** Semua pengaturan tersimpan secara atomic di `%APPDATA%\LOQ-RGB-Controller\config.json`. Toggle `Start with Windows` memakai Task Scheduler XML `ONLOGON` (dengan fallback `HKCU\Software\Microsoft\Windows\CurrentVersion\Run`) untuk jalan senyap dengan flag `--minimized`.

---

## Mode Pencahayaan Bawaan (24 Plugin)

| # | Mode | File Plugin | Kanvas | Deskripsi |
| :-: | :--- | :--- | :---: | :--- |
| 1 | **Static** | `modes/static.py` | 4-Zone | Warna solid kustom per zona (klik preview atau swatch), *Sync all*, preset cepat, dan Color Palette. |
| 2 | **Smooth Wave** | `modes/smooth_wave.py` | 24-Zone | Gelombang warna (`Left → Right` / `Right → Left`) mengikuti Color Palette aktif (`Rainbow`, `Cyberpunk`, `Vaporwave`, `Pastel`). |
| 3 | **Cyberpunk Wave** | `modes/cyberpunk_wave.py` | 24-Zone | Gelombang neon Cyan → Electric Blue → Ultraviolet → Hot Magenta. |
| 4 | **Ripple Type** | `modes/ripple_type.py` | 24-Zone | Reaktif ketikan khusus keyboard internal (Zona 1 kiri, Zona 2 tengah-kiri, Zona 3 tengah-kanan, Zona 4 Numpad & Panah). Gelap saat diam, menyala dan merambat saat tombol ditekan. |
| 5 | **Pulse & Scanner** | `modes/pulse_scanner.py` | 24-Zone | Sub-mode **Pulse Center** (dari tengah ke pinggir) dan **Cylon Scanner** (sorotan bolak-balik). |
| 6 | **Aurora & Rain** | `modes/aurora_rain.py` | 24-Zone | Sub-mode **Aurora Borealis** (gradasi organik pelan) dan **Raindrop Shimmer** (tetesan cahaya acak dengan decay lembut). |
| 7 | **Screen Ambilight** | `modes/screen_ambilight.py` | 4-Zone | Mengambil warna dominan dari 4 potongan vertikal layar via Windows GDI (`48×24` sampel, tanpa context GPU) + slider *Vibrance*. |
| 8 | **System Monitor** | `modes/system_monitor.py` | 4-Zone | Menampilkan beban **CPU** di Zona 1–2 (Hijau → Kuning → Merah) dan **RAM** di Zona 3–4 (Cyan → Ungu → Magenta) via `psutil`. |
| 9 | **Breathing Glow** | `modes/breathing_glow.py` | 24-Zone | Efek redup-terang dengan kurva sinus + *gamma correction* (`pow(v, 2.2)`), berganti warna palet di titik paling redup. |
| 10 | **WPM Heatmap** | `modes/wpm_heatmap.py` | 24-Zone | Menghitung kecepatan ketikan (WPM) dari keyboard internal dan menggeser warna dari biru dingin → hijau → oranye → merah. |
| 11 | **Campfire** | `modes/campfire.py` | 24-Zone | Bara api dengan flicker merah, oranye, dan percikan kuning. |
| 12 | **Lightning Storm** | `modes/lightning_storm.py` | 24-Zone | Latar badai biru tua/ungu dengan kilatan putih-cyan acak yang meredup cepat. |
| 13 | **Heartbeat** | `modes/heartbeat.py` | 24-Zone | Pola denyut ganda (*double-pulse*) memancar dari tengah mengikuti Color Palette aktif. |
| 14 | **Matrix Pulse** | `modes/matrix_pulse.py` | 24-Zone | Aliran pulse hijau gaya Matrix melintasi kanvas 24 zona. |
| 15 | **Starlight** | `modes/starlight.py` | 24-Zone | Latar gelap dengan kerlip bintang acak ber-decay lembut mengikuti Color Palette aktif. |
| 16 | **Police Strobe** | `modes/police_strobe.py` | 24-Zone | Strobo bergantian Zona 1–2 (merah) dan Zona 3–4 (biru). |
| 17 | **Glitch Cyber** | `modes/glitch_cyber.py` | 24-Zone | Warna dasar tenang yang sesekali memicu kilatan *glitch* neon cepat di salah satu zona. |
| 18 | **Party Burst** | `modes/party_burst.py` | 24-Zone | Perubahan warna acak cepat di seluruh zona mengikuti kontrol Speed. |
| 19 | **Meteor Shower** | `modes/meteor_shower.py` | 24-Zone | Kilatan meteor meluncur melintasi 24 zona dengan ekor yang meredup eksponensial. |
| 20 | **Dual Clash** | `modes/dual_clash.py` | 24-Zone | Dua bola warna kontras meluncur dari kiri dan kanan, bertabrakan di tengah (Zona 2–3), lalu memantul balik. |
| 21 | **Music Visualizer** | `modes/audio_visualizer.py` | 24-Zone | Reaktif live ke output audio sistem Windows dengan auto-gain (style `Center Out` / `Left → Right`, tanpa akses mikrofon). |
| 22 | **Color Cycle** | `modes/color_cycle.py` | 24-Zone | Transisi warna klasik seluruh keyboard serentak & super halus mengikuti Color Palette aktif. |
| 23 | **Quantum Ripple** | `modes/quantum_ripple.py` | 24-Zone | Gelombang interferensi harmonik dengan pantulan energi halus di seluruh 24 zona. |
| 24 | **Step Ladder** | `modes/step_ladder.py` | 24-Zone | Anak tangga cahaya *smoothstep* naik-turun halus melintasi seluruh 24 zona. |

> **Catatan Screen Ambilight:** Memakai capture Windows GDI tanpa context GPU, jadi tidak membangunkan dGPU di mode Hybrid/Optimus (di mode dGPU-only/MUX atau monitor eksternal yang terhubung ke dGPU, capture membaca framebuffer dGPU yang aktif). Batas GDI: hanya monitor utama, konten DRM atau sebagian game exclusive-fullscreen bisa tampil hitam, dan Windows HDR belum di-tone-map.

---

## Global Keyboard Shortcuts (Win32 `RegisterHotKey`)

Shortcut tetap aktif saat jendela disembunyikan (`X` / `Hide` / `--minimized`) dan mendukung ketukan beruntun sambil menahan `Ctrl + Alt`:

| Shortcut | Fungsi |
| :--- | :--- |
| `Ctrl + Alt + Space` | Jika `>= 2` mode difavoritkan (★): cycle **Favorites → Off → Favorite pertama**. Jika `< 2` favorit: cycle **24 mode → Off → Static**. |
| `Ctrl + Alt + ↑` | Naikkan **Brightness** (+1, skala `1–4`). |
| `Ctrl + Alt + ↓` | Turunkan **Brightness** (-1, skala `1–4`). |

Pengaturan **Profiles 1–4**, **Favorites (★)**, **Speed (1–4)**, **Smoothness**, **Refresh rate (`15/30/45/60 FPS`)**, dan **Palette** dilakukan lewat GUI. Untuk menutup proses background sepenuhnya, klik **`Quit`** di kanan bawah.

---

## Arsitektur & Struktur Proyek

```text
loq-rgb-controller/
├── main.py                     # Entry point, PySide6 GUI, silent background & power events
├── build.spec                  # Konfigurasi PyInstaller --onedir (fast-startup)
├── build_exe.spec              # Konfigurasi PyInstaller --onefile (opsional build lokal)
├── installer/
│   └── LOQ-RGB-Setup.iss       # Script Inno Setup 6 untuk Windows Installer per-user (Setup.exe)
├── requirements.txt            # Dependensi Python (hidapi, PySide6, psutil, mss)
├── benchmark_hardware.py       # Skrip benchmark hardware (throughput, latency, keepalive, reconnect)
├── assets/
│   ├── app_icon.ico            # Ikon aplikasi multi-resolusi (Windows .exe & GUI)
│   ├── app_icon.png            # Logo PNG (256x256)
│   └── fonts/                  # Font lokal bundled (Montserrat)
├── ui/
│   ├── __init__.py
│   ├── fx.py                   # Overlay ambient click-through & animasi unik 20 mode
│   ├── theme.py                # Tema Storm Grey Matte, loader font lokal & stylesheet 4px grid
│   └── widgets.py              # LOQ Deck Visualizer, ModeTile, Glowing Wave Slider & Keycaps
├── core/
│   ├── paths.py                # Helper path PyInstaller-safe (sys._MEIPASS)
│   ├── config.py               # Persistensi atomic thread-safe ke %APPDATA%
│   ├── autostart.py            # Task Scheduler XML ONLOGON + fallback HKCU\...\Run
│   ├── updater.py              # 1-Click GitHub Releases auto-updater + verifikasi SHA-256
│   ├── single_instance.py      # Windows Kernel Mutex + Socket IPC 127.0.0.1:49152
│   ├── internal_keyboard.py    # Win32 Raw Input (RIDEV_INPUTSINK) internal-only
│   ├── hotkeys.py              # Win32 RegisterHotKey (MOD_NOREPEAT) thread terpisah
│   ├── palettes.py             # Palet Rainbow, Cyberpunk, Vaporwave, Pastel
│   ├── hid_driver.py           # Re-export kompatibel driver 4-Zone ITE
│   ├── drivers/
│   │   ├── base.py             # BaseRGBDriver & PersistentHidDriver (lock, backoff, D3 retry)
│   │   ├── ite_4zone.py        # Driver 4-Zone ITE 8295 (PID 0xC9xx, 33-byte 0xCC 0x16)
│   │   ├── lamparray_24zone.py # Driver 24-Zone USB-IF HID LampArray (0x0059/0x0001, 65-byte)
│   │   └── manager.py          # DriverManager auto-detect (24-Zone dulu, lalu 4-Zone)
│   └── engine.py               # Background worker (native 24-Zone / 24->4, lerp, frame-diff)
└── modes/
    ├── __init__.py             # Ekspor eksplisit 20 plugin bawaan untuk PyInstaller
    ├── base.py                 # Kontrak BaseMode & RenderContext
    ├── loader.py               # Hybrid plugin discovery (built-in + folder eksternal plugins/)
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

## Protokol Hardware

### 4-Zone (USB HID 33-Byte Feature Report)

Target: `VID 0x048D`, `PID 0xC9xx`, `Usage Page 0xFF89`, `Usage 0x00CC` (`send_feature_report`).

| Byte Index | Aktif | Hardware Off | Keterangan |
| :---: | :---: | :---: | :--- |
| `0` | `0xCC` | `0xCC` | Report ID |
| `1` | `0x16` | `0x16` | RGB Control Header |
| `2` | `0x01` | `0x00` | Mode (`0x01` = Static software-driven, `0x00` = Off) |
| `3` | `0x01`–`0x04` | `0x01` | Speed level (`1–4`, default `4`) |
| `4` | `0x02` | `0x00` | Hardware Brightness (`0x02` = High dikunci aman; skala 1–4 via RGB scaling `25/50/75/100%`) |
| `5..16` | `12 byte RGB` | `0x00` | `Z1_R, Z1_G, Z1_B, ..., Z4_R, Z4_G, Z4_B` (integer `0–255`) |
| `17..32` | `0x00` | `0x00` | Zero padding |

### 24-Zone (USB-IF HID LampArray 65-Byte Feature Report — Beta)

Target: `VID 0x048D`, `Usage Page 0x0059`, `Usage 0x0001`.

- **Control (`0x06`, 2 byte):** `[0x06, 0x00]` untuk mengambil kontrol host (mematikan *autonomous mode* firmware).
- **Range Update (`0x05`, 65 byte):** 1 paket untuk warna solid atau *Turn Off* (`start=0`, `end=23`, `R, G, B, 0x01`).
- **Multi Update (`0x04`, 3 × 65 byte):** 3 paket × 8 zona (`0..7`, `8..15`, `16..23`) dengan `commit_flag=0x01` pada paket ke-3 untuk animasi 24-zona independen.

---

## Instalasi & Menjalankan dari Source

### Prasyarat
- **Windows 11** (64-bit, teruji penuh) atau **Windows 10** (64-bit 1809+, diperkirakan kompatibel, belum diuji fisik) dengan laptop Lenovo LOQ / Legion 4-Zone atau 24-Zone RGB (`VID 0x048D`).
- **Python 3.10+** (teruji di Python 3.14).

### 1. Clone & siapkan environment
```powershell
git clone https://github.com/RamliFarijiZamhuri/LOQ-RGB-Controller.git
cd LOQ-RGB-Controller

python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

### 2. Cek hardware & benchmark (opsional)
Diagnostik *read-only* untuk melihat controller ITE (4-Zone atau 24-Zone LampArray) yang terdeteksi dan menyimpan laporan ke `%APPDATA%\LOQ-RGB-Controller\loq-rgb-diagnose.txt`:
```powershell
.\.venv\Scripts\python.exe main.py --diagnose
```
Setelah selesai, buka `%APPDATA%\LOQ-RGB-Controller\loq-rgb-diagnose.txt` dan salin isinya jika ingin melaporkan kompatibilitas hardware.
Benchmark throughput 60 FPS, latency `avg/p95/max`, idle keep-alive/wake, dan `force_reconnect`:
```powershell
.\.venv\Scripts\python.exe benchmark_hardware.py --frames 120 --fps 60 --idle-sec 4.0
```

### 3. Jalankan GUI & perintah CLI (IPC)
```powershell
# Tampilkan GUI (atau munculkan jendela yang sudah berjalan)
.\.venv\Scripts\python.exe main.py

# Mode senyap di background (tanpa taskbar / tray)
.\.venv\Scripts\python.exe main.py --minimized

# Kontrol lewat CLI (diteruskan ke instance aktif via IPC lokal)
.\.venv\Scripts\python.exe main.py --cmd on
.\.venv\Scripts\python.exe main.py --cmd off
.\.venv\Scripts\python.exe main.py --cmd toggle
.\.venv\Scripts\python.exe main.py --profile profile_2
.\.venv\Scripts\python.exe main.py --mode breathing_glow
```
Perintah CLI yang sama bekerja langsung pada `LOQ-RGB-Controller.exe` (contoh: `LOQ-RGB-Controller.exe --cmd toggle`).

---

## Build Executable Windows (PyInstaller)

Kedua konfigurasi PyInstaller menyertakan `assets/` (ikon dan font lokal `Montserrat`), seluruh 20 mode bawaan (`collect_submodules("modes")`), dan mengecualikan modul Qt yang tidak dipakai (`QtWebEngine`, `QtPdf`, `QtQuick`, `Qt3D`, dll.).

1. **Bundle `--onedir` (fast startup)** lewat [`build.spec`](build.spec):
```powershell
.\.venv\Scripts\python.exe -m pip install pyinstaller
.\.venv\Scripts\python.exe -m PyInstaller --clean --noconfirm build.spec
```
Output ada di `dist\LOQ-RGB-Controller\` (`LOQ-RGB-Controller.exe` + `_internal\`).

2. **Portable `--onefile` (opsional lokal)** lewat [`build_exe.spec`](build_exe.spec):
```powershell
.\.venv\Scripts\python.exe -m PyInstaller --clean --noconfirm build_exe.spec
```
Output ada di `dist\LOQ-RGB-Controller.exe`.

3. **Windows Installer (`Setup.exe`, per-user tanpa Admin)** lewat [`installer/LOQ-RGB-Setup.iss`](installer/LOQ-RGB-Setup.iss) (membutuhkan [Inno Setup 6](https://jrsoftware.org/isinfo.php) setelah `build.spec`):
```powershell
& "C:\Program Files (x86)\Inno Setup 6\ISCC.exe" /DMyAppVersion=2.0.0 installer\LOQ-RGB-Setup.iss
```
Output ada di `dist\LOQ-RGB-Controller-v2.0.0-Setup.exe`.

> Karena installer dan `.exe` belum ditandatangani *code-signing certificate* berbayar, Windows SmartScreen dapat menampilkan peringatan saat pertama dijalankan. Periksa integritas file dengan `SHA256SUMS.txt` atau build sendiri dari source.

---

## Automated Tests & CI

Jalankan semua unit test (HID di-mock, tidak perlu hardware fisik):
```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

- **[ci.yml](.github/workflows/ci.yml):** Menjalankan `compileall` dan unit test di matriks Python `3.10`, `3.12`, dan `3.13`, memeriksa bundle `build.spec` (aset, font, 20 mode), menjalankan smoke test `.exe` (`--minimized` + IPC `--cmd off/show`), dan memverifikasi kompilasi `LOQ-RGB-Setup.iss` di `windows-latest`.
- **[release.yml](.github/workflows/release.yml):** Berjalan saat tag `v*.*.*` di-push untuk menguji Python `3.10`/`3.12`/`3.13`, smoke test `.exe`, membangun **`Setup.exe`**, dan menerbitkan `Setup.exe` + `SHA256SUMS.txt` ke GitHub Release.

---

## Membuat Plugin Mode Kustom

> [!CAUTION]
> File `.py` di folder `plugins/` dijalankan sebagai kode Python penuh dengan hak akses akun Windows Anda (tanpa sandbox). Pasang hanya plugin dari sumber yang Anda percaya dan baca kodenya dulu.

Anda bisa menambah mode baru tanpa mengubah core engine atau rebuild `.exe`:
1. Buat folder `plugins\` di sebelah `LOQ-RGB-Controller.exe` (atau taruh file `.py` di `modes/` saat development).
2. Buat kelas turunan `BaseMode` yang mengembalikan **24 tuple RGB** (kanvas 24-Zone) atau **4 tuple RGB** (4 zona fisik):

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

Restart aplikasi agar mode baru muncul di grid.

---

## Troubleshooting

- **Windows SmartScreen ("Windows protected your PC"):** Klik **More info → Run anyway** (build open-source belum memakai *code-signing certificate* berbayar), atau verifikasi dengan `SHA256SUMS.txt`.
- **Lampu berkedip atau berebut warna:** Matikan efek RGB di **Lenovo Vantage** / **Legion Space**, pastikan **Dynamic Lighting Background Controller** di urutan **#1** pada `Settings → Personalization → Dynamic Lighting → Background light control`, atau matikan **Windows Dynamic Lighting** ke **Off**.
- **Device HID tidak terdeteksi / 24-Zone gagal tersambung:** Jalankan `LOQ-RGB-Controller.exe --diagnose` (atau `.\.venv\Scripts\python.exe main.py --diagnose`), lalu buka `%APPDATA%\LOQ-RGB-Controller\loq-rgb-diagnose.txt` dan salin isinya untuk melihat interface `VID 0x048D` (atau tempel di GitHub Issue). Khusus **24-Zone (LOQ Gen 10/11 & Legion)**, **tutup penuh Legion Space** (system tray / Task Manager), tarik **Dynamic Lighting Background Controller** ke atas **Legion Lighting Controller** (atau matikan **Windows Dynamic Lighting** ke **Off**), lalu klik tombol **Reconnect** di kanan atas.
- **Jendela tidak muncul saat dibuka lagi:** Saat berjalan di background, membuka `.exe` kedua kali memunculkan GUI lewat socket `127.0.0.1:49152`. Pastikan firewall lokal tidak memblokir loopback `127.0.0.1`.

---

## Dukung Proyek

Aplikasi ini gratis dan open-source. Kalau bermanfaat di laptopmu, kamu bisa ikut mendukung pengembangannya lewat:

- **Saweria:** [saweria.co/FarrAway](https://saweria.co/FarrAway) *(QRIS, e-wallet, transfer bank)*
- **Tanpa donasi:** Beri bintang di repo, laporkan bug, atau kirim hasil `--diagnose` dari seri laptop lain

Tombol **Sponsor** di bagian atas halaman repo juga mengarah ke link yang sama.

---

## Disclaimer & Lisensi

- Aplikasi ini mengontrol backlight lewat perintah software USB HID standar dan tidak memodifikasi firmware EC/keyboard. Gunakan dengan risiko Anda sendiri.
- Berlisensi **[GNU GPLv3](LICENSE)** — bebas digunakan, dimodifikasi, dan dibagikan selama turunan tetap open-source dengan lisensi yang sama. *(Rilis `v1.0.0 – v2.0.0-beta.1` sebelumnya dirilis di bawah MIT.)*
