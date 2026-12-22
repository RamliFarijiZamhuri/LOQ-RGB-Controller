# Lenovo LOQ RGB Controller (4-Zone & 24-Zone)

![Version](https://img.shields.io/badge/Version-v1.5.0-38BDF8?style=flat-square)
![Platform](https://img.shields.io/badge/Platform-Windows%2011-0078D6?style=flat-square&logo=windows11)
![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?style=flat-square&logo=python)
![GUI](https://img.shields.io/badge/GUI-PySide6-41CD52?style=flat-square&logo=qt)
![Modes](https://img.shields.io/badge/RGB%20Modes-20%20Built--in-A78BFA?style=flat-square)
![License](https://img.shields.io/badge/License-MIT-yellow?style=flat-square)

Aplikasi desktop ringan berbasis Python untuk mengontrol keyboard **4-Zone RGB** (teruji penuh di **Lenovo LOQ 15IRX9 — `83DV00A8ID`**, `ITE Device(8295)` `VID 0x048D / PID 0xC993`, keyboard internal `PID 0xC996`) dan **24-Zone RGB LampArray *(Beta)*** pada **Lenovo LOQ Gen 10/11** di Windows 11 — **100% software control via USB HID Feature Report tanpa memodifikasi firmware** dan tanpa memerlukan hak Administrator.

> [!NOTE]
> **Download Rilis Terbaru (`v1.5.0`):** Unduh **[LOQ-RGB-Controller-v1.5.0-Setup.exe](https://github.com/RamliFarijiZamhuri/LOQ-RGB-Controller/releases/latest)** (Windows Installer per-user, tanpa hak Admin, otomatis upgrade & jaga `config.json`) atau versi Portable (`.zip` / `.exe`) beserta `SHA256SUMS.txt` di halaman [GitHub Releases](https://github.com/RamliFarijiZamhuri/LOQ-RGB-Controller/releases/tag/v1.5.0). Mulai `v1.4.0`, pembaruan ke versi berikutnya cukup **1-klik langsung dari dalam aplikasi**.

> [!WARNING]
> **Hindari Konflik dengan Software RGB Lain (Lenovo Vantage, Legion Toolkit, OpenRGB, dll.)!**
> Aplikasi ini mengirim perintah langsung ke controller USB HID `ITE 8295 (0x048D)`. Karena semua pengendali RGB memakai jalur HID yang sama, menjalankan dua aplikasi RGB bersamaan akan membuat lampu keyboard **berkedip / berebut warna**:
> - **Lenovo Vantage**: Matikan profil RGB di Vantage (atau nonaktifkan izin background Vantage / gunakan **Lenovo Legion Toolkit** dengan opsi *Disable Lenovo Vantage*). Jika suatu saat Anda membuka Vantage, matikan sementara aplikasi ini lewat `Ctrl + Alt + Space` hingga **Off** agar tidak bentrok.
> - **Software RGB Pihak Ketiga Lain**: Jangan jalankan bersamaan dengan modul RGB **Lenovo Legion Toolkit**, **L5P-Keyboard-RGB**, **OpenRGB**, atau utilitas HID ITE lainnya — pastikan hanya satu pengendali RGB yang aktif.
> - **Windows Dynamic Lighting**: Pastikan `Settings → Personalization → Dynamic Lighting` dalam posisi **Off**.
> - **Shortcut `Fn + Space`**: Hindari menekan `Fn + Space` (shortcut EC bawaan Lenovo) saat aplikasi aktif — gunakan **`Ctrl + Alt + Space`** milik aplikasi ini.

---

## Pratinjau Antarmuka (Screenshots)

<p align="center">
  <img src="docs/screenshots/dashboard-full.jpg" alt="Tampilan Utama LOQ RGB Controller v1.4.1" width="760" />
  <br />
  <sub><b>Tampilan Utama Dashboard (Storm Grey Matte)</b> — Grid 20 mode & profil di kiri, Live Preview miniatur keyboard LOQ + kontrol real-time di kanan, indikator <code>ITE 8295</code> & 1-Click Auto-Update di pojok kanan atas.</sub>
</p>

| Grid 20 Mode, Profiles `1–4`, & `Favorites (★)` | Live Preview `24→4` Zona & Kontrol | Opsi Mode, Shortcut Keycaps, & Utilitas |
| :---: | :---: | :---: |
| <img src="docs/screenshots/modes-and-profiles.jpg" alt="Grid 20 Mode dan Profile Tabs" width="320" /> | <img src="docs/screenshots/live-preview-controls.jpg" alt="Live Preview dan Kontrol" width="210" /> | <img src="docs/screenshots/shortcuts-and-actions.jpg" alt="Shortcut dan Utilitas Background" width="320" /> |
| Simpan 4 profil + `Off`, animasi pratinjau hover di tiap kartu, dan bintang `★` untuk filter & siklus `Ctrl+Alt+Space`. | Miniatur keyboard LOQ (`Z1–Z4`) live 60 FPS, `Brightness`/`Speed` `1–4`, `Smoothness` (`0–100%`), `Refresh rate`, & 4 palet. | Kontrol kontekstual per mode, keycap shortcut interaktif, toggle `Auto-start` & `Tray icon`, serta tombol `Hide` / `Quit`. |

> *Klik gambar mana saja untuk melihat ukuran penuh.*

---

## Kompatibilitas Perangkat (Hardware Compatibility)

Aplikasi ini **tidak mengunci PID perangkat tunggal** (*Product ID*). [`DriverManager`](core/drivers/manager.py) otomatis memindai dua jalur hardware Lenovo ITE (`VID 0x048D`) saat startup:
1. **24-Zone LampArray (Prioritas 1):** `Usage Page 0x0059`, `Usage 0x0001` (protokol standar USB-IF HID LampArray 65-byte untuk LOQ Gen 10/11).
2. **4-Zone ITE (Prioritas 2):** `PID 0xC9xx`, `Usage Page 0xFF89`, `Usage 0x00CC` (protokol 33-byte `0xCC 0x16` untuk LOQ Gen 8/9, Legion 4-Zone, & IdeaPad Gaming 3).

### Status Kompatibilitas (Lenovo 4-Zone & 24-Zone RGB ITE)

| Seri Laptop | Generasi | Status | Keterangan |
| :--- | :---: | :---: | :--- |
| **Lenovo LOQ 15IRX9** (`83DV00A8ID`) | Gen 9 (2024) | **Teruji Langsung** | **Unit referensi utama** (Windows 11 Home Build `26300`, `ITE Device(8295)` `VID 0x048D / PID 0xC993`, internal keyboard `PID 0xC996`): teruji penuh — `benchmark_hardware.py` 60 FPS `120/120` paket (`avg 1.02 ms`, `p95 1.22 ms`, `max 1.62 ms`, `0 error`), loop `RGBEngine` idle keep-alive (`1` engine packet) + wake (`12.32 ms`), reconnect (`110.02 ms`), Sleep/Wake & `powercfg /requests` bersih (tidak menahan Sleep), soak test stabil, isolasi keyboard eksternal di `Ripple Type`/`WPM Heatmap`, konflik Lenovo Vantage, serta installer `Setup.exe` (install, upgrade, & uninstall bersih). |
| **Lenovo LOQ Gen 8** (`15IRH8`, `15APH8`, `16IRH8`, `16APH8`) | Gen 8 (2023) | Diperkirakan Kompatibel *(Belum Diuji Fisik)* | Khusus varian **4-Zone RGB** (bukan *White Backlight*) yang memakai chip ITE (`VID 0x048D`, `PID 0xC9xx`, `0xFF89/0x00CC`, protokol `0xCC 0x16`); PID dideteksi otomatis. |
| **Lenovo LOQ Gen 9 Lainnya** (`15AHP9`, `15ARP9`, `15IAX9` varian 4-Zone) | Gen 9 (2024) | Diperkirakan Kompatibel *(Belum Diuji Fisik)* | Khusus SKU **4-Zone RGB** (sebagian SKU `15IAX9` hanya *White Backlight*, cek spesifikasi SKU/PSREF unit Anda). |
| **Lenovo LOQ Gen 10 & Gen 11 (24-Zone RGB)** (`15IRX10`, `17IRX10`, `15AHP10`, `15AHP11` varian 24-Zone) | Gen 10–11 (2025–2026) | **Beta *(Belum Diuji Fisik)*** | Didukung lewat driver native 24-Zone [`LampArray24ZoneDriver`](core/drivers/lamparray_24zone.py) (`VID 0x048D`, `Usage Page 0x0059 / Usage 0x0001`). **Wajib matikan *Windows Dynamic Lighting*** (`Settings → Personalization → Dynamic Lighting → Off`) agar handle HID tidak dikunci Windows. |
| **Lenovo Legion 4-Zone RGB** (`Legion 5`, `Legion 5 Pro`, `Legion Slim 5` varian 4-Zone) | Gen 6–9 | Diperkirakan Kompatibel *(Belum Diuji Fisik)* | Diperkirakan cocok khusus varian 4-Zone yang menggunakan controller ITE standar Lenovo (`VID 0x048D`, `PID 0xC9xx`, `0xFF89/0x00CC`). |
| **Lenovo IdeaPad Gaming 3 4-Zone RGB** | Gen 6–7 | Diperkirakan Kompatibel *(Belum Diuji Fisik)* | Diperkirakan cocok pada varian 4-Zone RGB yang memakai chip ITE (`VID 0x048D`, `PID 0xC9xx`, `0xFF89/0x00CC`). |

### TIDAK Didukung

- **Varian 1-Zone RGB & White Backlight / LOQ Essential** — Termasuk SKU **1-Zone RGB** (`LOQ 15AHP11` varian 1-Zone), **`LOQ Essential 15IAX9E`**, **`LOQ Essential 15IRX11`**, dan semua SKU dengan lampu putih tunggal atau tanpa backlight.
- **Lenovo Legion Per-Key RGB (Spectrum 960-byte)** — Memakai protokol paket Spectrum 960-byte (`0x03C0`) yang berbeda.
- **Laptop RGB Merek Non-Lenovo** (**ASUS TUF / ROG**, **Acer Nitro / Predator**, **MSI**, **HP Victus / Omen**, **Gigabyte**, dll.) — Filter ketat `VID 0x048D` memastikan paket tidak pernah salah kirim ke hardware merek lain.

> [!TIP]
> **Cara Cek Cepat & Kirim Laporan Model Lain:** Jalankan `LOQ-RGB-Controller.exe --diagnose` (atau `.\.venv\Scripts\python.exe main.py --diagnose` dari source) untuk melihat interface `VID 0x048D` yang cocok (`[MATCH 24-Zone LampArray]` atau `[MATCH 4-Zone]`). Punya seri Lenovo LOQ / Legion lain? Bagikan hasil `--diagnose` dan tes Anda lewat [Hardware Compatibility Report](https://github.com/RamliFarijiZamhuri/LOQ-RGB-Controller/issues/new?template=hardware-report.md) agar model Anda bisa dipindahkan ke status **Teruji Langsung**!

---

## Apa yang Baru di v1.5.0

- **Re-Check Update Otomatis Tanpa Quit (`core/updater.py`, `main.py`):** Aplikasi kini otomatis mengecek rilis baru saat jendela dibuka kembali dari background dengan cooldown standar **2 jam** setelah cek berhasil (aman dari batas rate-limit GitHub), dan langsung mengulang tanpa menunggu jika cek awal saat boot gagal karena Wi-Fi belum tersambung.
- **Adaptive Sleep untuk `Ripple Type` (`core/engine.py`, `modes/ripple_type.py`):** Saat mode `Ripple Type` dalam kondisi diam total, worker thread otomatis menurunkan polling ke ~5 Hz untuk menghemat CPU background dan langsung bangun dalam `<1 ms` pada ketukan tombol pertama.
- **Plugin Safety & Fault Isolation (`modes/loader.py`, `core/engine.py`):** Guard `ast.parse()` ringan memblokir import/call berisiko tinggi (`os`, `subprocess`, `socket`, `shutil`, `ctypes`, `sys`, `eval`, `exec`) pada plugin eksternal sebelum dieksekusi (*defense-in-depth*), serta batas **5× error render beruntun** di engine yang otomatis menonaktifkan mode bermasalah dan mengalihkan aman ke mode `static`.

### Ringkasan v1.4.1

- **Diagnostik Hardware `--diagnose` Langsung di `.exe` (`main.py`):** Pengguna `.exe` (tanpa Python) kini bisa menjalankan `LOQ-RGB-Controller.exe --diagnose` untuk mengekspor info model laptop, versi Windows, dan seluruh interface HID `VID 0x048D` (`PID / Usage Page / Usage`) ke `%APPDATA%\LOQ-RGB-Controller\loq-rgb-diagnose.txt` (100% *read-only*, aman di semua laptop).
- **Pesan Ramah Karantina Windows Defender (`main.py`):** Jika `Setup.exe` hasil unduhan auto-updater diblokir atau dikarantina Windows Defender/SmartScreen (`WinError 225` / `FileNotFoundError`), aplikasi menampilkan penjelasan yang jelas beserta panduan unduh manual.
- **Pembaruan Issue Template ([hardware-report.md](.github/ISSUE_TEMPLATE/hardware-report.md)):** Menyertakan instruksi `--diagnose` agar laporan kompatibilitas seri LOQ/Legion lain seragam (`52` unit test otomatis).

### Ringkasan v1.4.0

- **1-Click In-App Auto-Updater (`core/updater.py`, `main.py`, `installer/LOQ-RGB-Setup.iss`)** — Pill **`Update vX.Y.Z`** di header kanan atas kini langsung mengunduh `Setup.exe` + `SHA256SUMS.txt` dari domain resmi GitHub Release di background (dengan progres `%` di header), memverifikasi kecocokan **SHA-256** secara ketat (`hmac.compare_digest` — otomatis menolak & menghapus file temp bila korup/tidak cocok), lalu menjalankan upgrade senyap (`/SILENT /CLOSEAPPLICATIONS /RELAUNCH=1`) tanpa hak Admin, tanpa menghapus `config.json`, dan langsung membuka ulang aplikasi versi baru.
- **Fallback Aman Mode Portable & Unit Tests (`tests/test_updater.py`)** — Mendeteksi otomatis instalasi Inno Setup (`unins000.exe`) vs mode Portable/dev (membuka halaman GitHub Release di browser), dilengkapi `50` unit test otomatis yang lulus pada Python `3.10`, `3.12`, dan `3.13`.

### Ringkasan v1.3.0

- **In-App Update Checker (`core/updater.py`)** — Pemeriksaan versi terbaru ke GitHub Releases API secara non-blocking di background (0 ms penundaan startup, 100% aman saat offline, memakai stdlib tanpa library tambahan). Jika ada rilis baru, muncul pill halus **`Update vX.Y.Z`** di header kanan atas yang langsung membuka halaman Release dengan 1 klik.
- **Toggle System Tray Opsional (`Show tray icon`)** — Default tetap **OFF** (*full silent background* seperti sebelumnya). Saat dinyalakan, muncul ikon di System Tray Windows dengan klik kiri/double-click untuk buka/sembunyikan GUI serta menu klik-kanan cepat (*Open*, *Profile 1–4*, *Toggle LEDs On/Off*, *Quit*).
- **Perbaikan Bug & Efisiensi Background (Hasil Audit Menyeluruh)**:
  - **Sleep/Wake saat `--minimized`:** Native Win32 `HWND` kini dibuat saat startup sehingga `WM_POWERBROADCAST` & `WM_ENDSESSION` selalu diterima walau GUI belum pernah dibuka.
  - **0% Background UI Timer Wake-ups:** Menghentikan 6 timer `AnimatedPaletteButton` (45ms) & `LiveStatusIndicator` (50ms) saat jendela disembunyikan/diminimize, serta menghentikan leak `QPropertyAnimation` di `AnimatedFadeStack`.
  - **Hardening Core, Autostart & Uninstaller:** Task Scheduler `ONLOGON` kini memakai XML (aman untuk path berspasi), uninstaller ikut membersihkan Scheduled Task & `HKCU\...\Run`, `Screen Ambilight` kebal `IndexError` & rate-limit log Lock Screen/UAC, `InternalKeyboardMonitor` mencegah blacklist permanen pada kegagalan transien (`0xFFFFFFFF`), `RGBEngine` selalu refresh setelah reconnect/resume, `SingleInstanceGuard` memakai `SO_EXCLUSIVEADDRUSE`, dan `ConfigManager.save()` kini thread-safe dengan temp file unik.
  - **UI & Kontrol Polish:** Cold-start `Off` bebas kedipan LED, `--cmd on`/`toggle` dari `Off` memulihkan `last_active_mode`, slider `Smoothness`/`Vibrance` tersimpan dengan debounce pada klik track/scroll/panah, pemilihan warna `Accent` di `Ripple Type` otomatis mematikan `Palette`, dan *restore* mempertahankan status Maximize.
  - **Benchmark `RGBEngine` Keep-Alive Sungguhan (`benchmark_hardware.py`):** Tahap keep-alive & wake kini menjalankan loop `RGBEngine` aktual terhadap hardware `ITE 8295` (`45` unit test otomatis).

### Ringkasan v1.2.2

- **Animasi Klik & Ambient Unik 20 Mode (`ui/fx.py`)** — Overlay ambient *click-through* (0% CPU saat diam, menghormati `prefers-reduced-motion`) dengan efek klik khas per mode (bara naik `Campfire`, tetesan turun `Aurora`/`Matrix`, kilat ganda `Lightning Storm`, *chromatic split* `Glitch Cyber`, *lub-dub* `Heartbeat`, dll.), *cursor sheen*, *neighbor micro-nudge*, pantulan pegas bintang emas `#F59E0B`, serta dukungan tombol **`Ctrl` & `Alt` tunggal** di mode `Ripple Type`.
- **Startup Lebih Cepat (`main.py` & `core/autostart.py`)** — Engine HID mulai lebih dulu sebelum widget Qt selesai dibangun, dengan dukungan Task Scheduler `ONLOGON` dan fallback otomatis ke `HKCU\...\Run`.
- **Skrip Benchmark Hardware Reproducible (`benchmark_hardware.py`)** — Skrip CLI untuk mengukur throughput 60 FPS, latency `avg/p95/max`, idle keep-alive/wake, dan `force_reconnect()` dengan output laporan Markdown siap salin.
- **CI EXE Smoke Test, Matriks Python `3.10 / 3.12 / 3.13`, & Auto Release Notes** — Runner `windows-latest` kini menjalankan binary hasil build (`--minimized` + `--cmd off/show`) di CI, menguji 3 versi Python, serta otomatis menghasilkan catatan Release lengkap beserta tabel download & `SHA256SUMS.txt`.

### Ringkasan v1.2.1

- **Windows Installer (`Setup.exe`, Per-User Tanpa Admin)** — Menambahkan [installer/LOQ-RGB-Setup.iss](installer/LOQ-RGB-Setup.iss) (Inno Setup 6) yang memasang ke `%LOCALAPPDATA%\Programs\LOQ-RGB-Controller`, otomatis menutup instance lama saat upgrade, menjaga `config.json`, membuat shortcut Start Menu + uninstaller Windows, serta ikut dibangun otomatis di GitHub Actions Release.
- **Matriks CI Python `3.10` & `3.12` + Verifikasi Installer** — Workflow [.github/workflows/ci.yml](.github/workflows/ci.yml) kini menguji versi minimum Python `3.10` sekaligus `3.12`, plus memverifikasi kompilasi installer Inno Setup di `windows-latest`.
- **Validasi Hardware Fisik & Klarifikasi Dokumentasi** — Menambahkan hasil pengukuran fisik aktual pada Lenovo LOQ 15IRX9 (`Windows 11 Build 26300`), peringatan keamanan plugin Python eksternal, serta pemisahan jelas antara **target refresh rate (`15–60 FPS`)** dan **laju pengiriman HID efektif**.

### Ringkasan v1.2.0

- **Kontrol CLI Harian via IPC Lokal** — Kini mendukung `--cmd on`, `--cmd off`, `--cmd toggle`, `--profile profile_1..4`, dan `--mode <mode_id>` yang langsung diteruskan ke instance background aktif lewat socket lokal `127.0.0.1:49152`.
- **Hardening Keandalan HID, Engine, Config, & Plugin** — Kegagalan perintah HID (`send_feature_report` / `turn_off`), error `render()` mode, dan kegagalan registrasi hotkey kini terlihat jelas di log/status; file `config.json` korup otomatis di-backup (`config.json.corrupt.bak`) dan field rusak divalidasi per-field tanpa menghapus profil/favorit pengguna; plugin eksternal rusak, duplikat, atau `mode_id` reserved (`off`) diisolasi bersih.
- **Automated Unit Tests & GitHub Actions CI/Release** — 20 unit test otomatis (`unittest`, HID di-mock) serta workflow `.github/workflows/ci.yml` dan `.github/workflows/release.yml` (build otomatis `--onedir` `.zip` + `--onefile` `.exe` + `SHA256SUMS.txt`).
- **Indikator Controller Dinamis & Dokumentasi Akurat** — Badge status header kini menampilkan model/PID ITE yang terdeteksi secara aktual, dan tabel kompatibilitas membedakan tegas perangkat **Teruji Langsung** dari **Diperkirakan Kompatibel *(Belum Diuji Fisik)***.

### Ringkasan v1.1.0

- **20 Mode Pencahayaan Bawaan (12 Mode Baru)** — Ditambahkan **Breathing Glow** (kurva sinus + gamma correction `2.2`), **WPM Heatmap**, **Campfire**, **Lightning Storm**, **Heartbeat**, **Matrix Pulse**, **Starlight**, **Police Strobe**, **Glitch Cyber**, **Party Burst**, **Meteor Shower**, dan **Dual Clash**.
- **Desain Storm Grey Matte & Animasi Interaktif** — Antarmuka PySide6 bertema sasis matte **Lenovo LOQ Storm Grey** dengan dek `Live preview` miniatur keyboard LOQ 15IRX9, pratinjau animasi RGB langsung saat hover di tiap kartu mode, *click ripple*, *flowing palette swatches*, angka metrik *tweened*, kontrol *sliding segmented*, dan **keycap fisik interaktif** yang ikut tertekan saat shortcut dipicu.
- **Responsive Fullscreen / Maximized Layout** — Grid 20 mode otomatis beradaptasi dari 2 kolom (windowed) menjadi 3 kolom lega saat maximize/fullscreen, dengan skala visualizer dan kontrol yang proporsional tanpa elemen terpotong.
- **Win32 Native `RegisterHotKey` + Profiles 1–4 & Favorites (★)** — Global shortcut kini memakai Windows Native API `user32.RegisterHotKey` (`MOD_NOREPEAT`) di dedicated thread sehingga ketukan cepat beruntun sambil menahan `Ctrl + Alt` 100% responsif tanpa pernah macet. `Ctrl + Alt + Space` memutar **mode Favorite → Off** (jika `>= 2` favorit dibintangi) atau **seluruh 20 mode → Off** (jika `< 2` favorit).
- **Tipografi Lokal Bundled** — Memuat font Google Fonts lokal (`Montserrat`) + monospace tabular secara offline dengan helper path `sys._MEIPASS` (aman untuk PyInstaller) dan fallback otomatis ke `Segoe UI`.

---

## Fitur Utama

- **Auto-Detect Hardware ITE (`VID 0x048D`)** — Tidak me-hardcode PID; otomatis memindai interface HID dengan `usage_page == 0xFF89` dan `usage == 0x00CC` serta membedakannya dari chip ITE lain.
- **Virtual 24-Zone Canvas → 4 Zona Fisik** — Engine merender animasi pada kanvas virtual 24 zona lalu men-downsample rata-rata tiap 6 zona menjadi 1 zona fisik, ditambah layer **Exponential Smoothing (Lerp)** dengan **target refresh rate `15 / 30 / 45 / 60 FPS`** yang bisa diubah live. *Catatan:* angka FPS tersebut adalah target loop render; laju pengiriman paket USB HID efektif ke hardware bisa lebih rendah karena **frame-diffing** melewati frame dengan perubahan channel kecil/identik agar MCU tidak dibanjiri paket berulang.
- **20 Mode Plugin Modular (Strategy Pattern)** — Mendukung pemuatan plugin otomatis dari `modes/` maupun folder eksternal `plugins/` di sebelah `.exe`.
- **Internal Keyboard Only (Win32 Raw Input API)** — Mode **Ripple Type** dan **WPM Heatmap** memfilter perangkat berdasarkan `hDevice` (`ACPI#` / `VID_048D`), sehingga **keyboard eksternal (USB / Bluetooth) diabaikan total** dan tidak memicu efek ketikan.
- **Global Shortcuts Native Windows (`RegisterHotKey`)** — Berjalan pada thread message-loop `GetMessageW` khusus dengan `MOD_NOREPEAT`, tetap aktif saat diminimize ke background dan mendukung ketukan cepat beruntun tanpa macet.
- **Full Silent Background, System Tray Opsional, & Single-Instance IPC** — Default tanpa ikon di System Tray maupun Taskbar saat diminimize (`--minimized` atau tombol `X` / `Hide`), dengan opsi toggle **`Tray icon`** bagi pengguna yang menginginkan menu cepat klik-kanan. Membuka `.exe` kedua kalinya otomatis mendeteksi Windows Mutex (`ERROR_ALREADY_EXISTS`), mengirim sinyal `"SHOW"` ke socket lokal `127.0.0.1:49152`, lalu memunculkan kembali GUI yang sudah berjalan.
- **1-Click Auto-Updater (Verifikasi SHA-256)** — Mengecek rilis terbaru GitHub secara non-blocking di background dan mendukung pembaruan 1-klik langsung dari header aplikasi dengan verifikasi `SHA256SUMS.txt` otomatis.
- **True Hardware Off & Hardware-Safe Brightness (1–4)** — Level brightness `1–4` (`25% / 50% / 75% / 100%`) dilakukan lewat software RGB scaling dengan `byte[4]` dikunci aman ke `2` (High); saat mode **Off** atau **Ripple Type** diam, driver mengirim paket Hardware Off (`byte[2]=0x00, byte[4]=0x00`) agar lampu padam 100% tanpa cahaya sisa.
- **Auto-Reconnect Setelah Sleep/Wake** — Mendeteksi bangun dari Sleep lewat `WM_POWERBROADCAST` (respon cepat `0.4 detik`) maupun lonjakan waktu loop `> 1 detik`, otomatis menutup handle USB yang basi, re-enumerate dengan backoff `0.5 detik`, dan langsung mengirim ulang profil warna terakhir.
- **Persistent Config & Start with Windows** — Seluruh pengaturan (termasuk Profile 1–4, Favorites, state `Off`, palet, brightness, speed, smoothness, FPS) tersimpan secara atomic di `%APPDATA%\LOQ-RGB-Controller\config.json` dengan toggle 1-klik untuk auto-start senyap (`--minimized`) di `HKCU\Software\Microsoft\Windows\CurrentVersion\Run`.

---

## Mode Pencahayaan Bawaan (20 Plugin)

| # | Mode | File Plugin | Kanvas | Deskripsi |
| :-: | :--- | :--- | :---: | :--- |
| 1 | **Static** | `modes/static.py` | 4-Zone | Warna solid kustom per zona (klik langsung di preview atau swatch), *Sync all*, preset cepat, dan Color Palette. |
| 2 | **Smooth Wave** | `modes/smooth_wave.py` | 24-Zone | Gelombang warna mulus (`Left → Right` / `Right → Left`) mengikuti Color Palette aktif (`Rainbow`, `Cyberpunk`, `Vaporwave`, `Pastel`). |
| 3 | **Cyberpunk Wave** | `modes/cyberpunk_wave.py` | 24-Zone | Gelombang neon khas Cyan → Electric Blue → Ultraviolet → Hot Magenta. |
| 4 | **Ripple Type** | `modes/ripple_type.py` | 24-Zone | Reaktif ketikan **khusus keyboard internal LOQ 15IRX9** (Zona 1 kiri, Zona 2 tengah-kiri, Zona 3 tengah-kanan, Zona 4 Numpad & Panah). Default gelap total saat diam, langsung menyala & merambat saat tombol ditekan. |
| 5 | **Pulse & Scanner** | `modes/pulse_scanner.py` | 24-Zone | Sub-mode **Pulse Center** (memancar dari tengah ke pinggir) dan **Cylon Scanner** (sorotan bolak-balik halus). |
| 6 | **Aurora & Rain** | `modes/aurora_rain.py` | 24-Zone | Sub-mode **Aurora Borealis** (gradasi organik pelan) dan **Raindrop Shimmer** (kilatan tetesan cahaya acak dengan decay lembut). |
| 7 | **Screen Ambilight** | `modes/screen_ambilight.py` | 4-Zone | Mengambil warna dominan dari 4 potongan vertikal layar via `mss` dengan downscale ringan (`48×24` sampel, ~1 ms CPU, **0 beban GPU**) + slider *Vibrance*. |
| 8 | **System Monitor** | `modes/system_monitor.py` | 4-Zone | Memantau beban **CPU** di Zona 1–2 (Hijau → Kuning → Merah) dan **RAM** di Zona 3–4 (Cyan → Ungu → Magenta) via `psutil` non-blocking. |
| 9 | **Breathing Glow** | `modes/breathing_glow.py` | 24-Zone | Efek redup-terang klasik super halus memakai kurva sinus + *gamma correction* (`pow(v, 2.2)`), otomatis berganti warna dari Color Palette aktif di titik paling redup. |
| 10 | **WPM Heatmap** | `modes/wpm_heatmap.py` | 24-Zone | Menghitung kecepatan ketikan (WPM) real-time dari keyboard internal, menggeser suhu warna dari biru dingin → hijau → oranye → merah menyala. |
| 11 | **Campfire** | `modes/campfire.py` | 24-Zone | Bara api unggun organik dengan flicker hangat merah, oranye, dan percikan kuning keemasan. |
| 12 | **Lightning Storm** | `modes/lightning_storm.py` | 24-Zone | Awan badai biru tua/ungu gelap dengan sambaran kilat putih-cyan acak yang meredup cepat. |
| 13 | **Heartbeat** | `modes/heartbeat.py` | 24-Zone | Pola denyut jantung (*double-pulse*) halus memancar dari tengah menggunakan warna dari Color Palette aktif. |
| 14 | **Matrix Pulse** | `modes/matrix_pulse.py` | 24-Zone | Aliran pulse hijau siber bergaya Matrix melintasi kanvas 24 zona. |
| 15 | **Starlight** | `modes/starlight.py` | 24-Zone | Latar langit malam gelap dengan kerlip bintang acak ber-decay lembut mengikuti Color Palette aktif. |
| 16 | **Police Strobe** | `modes/police_strobe.py` | 24-Zone | Strobo darurat tegas bergantian Zona 1–2 (merah) dan Zona 3–4 (biru). |
| 17 | **Glitch Cyber** | `modes/glitch_cyber.py` | 24-Zone | Dasar warna tenang yang sesekali memicu kilatan *glitch* neon acak super cepat di salah satu zona lalu kembali normal. |
| 18 | **Party Burst** | `modes/party_burst.py` | 24-Zone | Ledakan warna acak penuh energi di seluruh zona dengan ritme cepat dan flicker dinamis mengikuti kontrol Speed. |
| 19 | **Meteor Shower** | `modes/meteor_shower.py` | 24-Zone | Kilatan meteor terang meluncur cepat melintasi 24 zona dengan jejak ekor (*trail*) yang meredup halus secara eksponensial. |
| 20 | **Dual Clash** | `modes/dual_clash.py` | 24-Zone | Dua bola cahaya warna kontras meluncur dari ujung kiri & kanan, bertabrakan di tengah (Zona 2–3) dengan kilatan terang, lalu memantul balik. |

---

## Global Keyboard Shortcuts (Win32 `RegisterHotKey`)

Shortcut tetap aktif meski jendela GUI disembunyikan ke background (`X` / `Hide` / `--minimized`) dan mendukung ketukan beruntun sambil menahan `Ctrl + Alt`:

| Shortcut | Fungsi |
| :--- | :--- |
| `Ctrl + Alt + Space` | Jika `>= 2` mode difavoritkan (★): cycle **Favorites → Off → Favorite pertama**. Jika `< 2` favorit: cycle seluruh **20 mode → Off → Static**. |
| `Ctrl + Alt + ↑` | Naikkan **Brightness** (+1, skala `1–4`) |
| `Ctrl + Alt + ↓` | Turunkan **Brightness** (-1, skala `1–4`) |

> **Catatan:** Pengaturan **Profiles 1–4**, **Favorites (★)**, **Speed (1–4)**, **Smoothness**, **Refresh rate (15/30/45/60 FPS)**, dan **Palette** diatur melalui GUI aplikasi. Untuk menutup proses background secara total, klik tombol **`Quit`** di pojok kanan bawah GUI.

---

## Arsitektur & Struktur Proyek

```text
loq-rgb-controller/
├── main.py                     # Entry point, PySide6 GUI responsif, silent background & power events
├── build.spec                  # Konfigurasi PyInstaller --onedir (fast-startup, direkomendasikan)
├── build_exe.spec              # Konfigurasi PyInstaller --onefile portable .exe (tanpa WebEngine)
├── installer/
│   └── LOQ-RGB-Setup.iss       # Script Inno Setup 6 untuk Windows Installer per-user (Setup.exe)
├── requirements.txt            # Daftar dependensi Python (hidapi, PySide6, psutil, mss)
├── benchmark_hardware.py       # Skrip benchmark hardware reproducible (throughput, latency, keepalive, reconnect)
├── assets/
│   ├── app_icon.ico            # Ikon aplikasi multi-resolusi (Windows .exe & GUI)
│   ├── app_icon.png
│   └── fonts/                  # Google Fonts lokal (Montserrat) untuk offline & PyInstaller
├── ui/
│   ├── __init__.py
│   ├── fx.py                   # Ambient click-through FX overlay & animasi klik/ambient unik 20 mode
│   ├── theme.py                # Tema Storm Grey Matte, loader font lokal & stylesheet 4px grid
│   └── widgets.py              # Widget animasi (LOQ Deck Visualizer, ModeTile, Glowing Wave Slider, Keycaps)
├── core/
│   ├── paths.py                # Helper path PyInstaller-safe (mendukung sys._MEIPASS)
│   ├── config.py               # Persistensi atomic thread-safe ke %APPDATA% (Profiles 1-4, Favorites & migrasi aman)
│   ├── autostart.py            # Toggle Auto-start (Task Scheduler XML ONLOGON + fallback HKCU\...\Run)
│   ├── updater.py              # 1-Click GitHub Releases auto-updater + verifikasi SHA-256 (stdlib murni)
│   ├── single_instance.py      # Windows Kernel Mutex + Socket IPC 127.0.0.1:49152
│   ├── internal_keyboard.py    # Win32 Raw Input (RIDEV_INPUTSINK) filter internal-only (Ripple & WPM)
│   ├── hotkeys.py              # Win32 Native RegisterHotKey (MOD_NOREPEAT) dedicated message-loop thread
│   ├── palettes.py             # Palet Rainbow, Cyberpunk, Vaporwave, Pastel
│   ├── hid_driver.py           # Re-export kompatibel untuk driver 4-Zone ITE
│   ├── drivers/
│   │   ├── base.py             # Kontrak BaseRGBDriver & PersistentHidDriver (lock, backoff, D3 retry)
│   │   ├── ite_4zone.py        # Driver 4-Zone ITE 8295 (PID 0xC9xx, 33-byte 0xCC 0x16)
│   │   ├── lamparray_24zone.py # Driver 24-Zone USB-IF HID LampArray (0x0059/0x0001, 65-byte)
│   │   └── manager.py          # DriverManager auto-detect (24-Zone dulu, lalu 4-Zone)
│   └── engine.py               # Background worker (native 24-Zone / 24->4 downsampling, lerp, frame-diff)
└── modes/
    ├── __init__.py             # Ekspor eksplisit 20 plugin bawaan untuk PyInstaller
    ├── base.py                 # Kontrak abstrak BaseMode & RenderContext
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

## Protokol Hardware (USB HID 33-Byte Feature Report)

Komunikasi menggunakan `hidapi` (`send_feature_report`) ke perangkat dengan:
- **Vendor ID**: `0x048D` (ITE Tech. Inc.)
- **Usage Page**: `0xFF89`
- **Usage**: `0x00CC`

### Struktur Paket 33 Byte

| Byte Index | Nilai (Aktif) | Nilai (Hardware Off) | Keterangan |
| :---: | :---: | :---: | :--- |
| `0` | `0xCC` | `0xCC` | Report ID |
| `1` | `0x16` | `0x16` | RGB Control Header |
| `2` | `0x01` | `0x00` | Mode (`0x01` = Static software-driven, `0x00` = Off) |
| `3` | `0x01`–`0x04` | `0x01` | Speed level (`1–4`, default `4`) |
| `4` | `0x02` | `0x00` | Hardware Brightness (`0x02` = High dikunci aman; skala 1–4 via RGB scaling `25/50/75/100%`) |
| `5..16` | `12 byte RGB` | `0x00` | `Z1_R, Z1_G, Z1_B, ..., Z4_R, Z4_G, Z4_B` (integer `0–255`) |
| `17..32` | `0x00` | `0x00` | Zero padding |

### Protokol 24-Zone (USB-IF HID LampArray 65-Byte Feature Report — Beta)

Untuk LOQ Gen 10/11 (`VID 0x048D`, `Usage Page 0x0059`, `Usage 0x0001`):
- **Control (`0x06`, 2 byte):** `[0x06, 0x00]` untuk mengambil kontrol host (mematikan *autonomous mode* firmware).
- **Range Update (`0x05`, 65 byte):** 1 paket untuk warna solid atau *Turn Off* (`start=0`, `end=23`, `R, G, B, 0x01`).
- **Multi Update (`0x04`, 3 × 65 byte):** 3 paket × 8 zona (`0..7`, `8..15`, `16..23`) dengan `commit_flag=0x01` pada paket ke-3 untuk animasi 24-zona independen.

---

## Instalasi & Menjalankan dari Source Code

### Prasyarat
- **Windows 11** (64-bit) dengan laptop Lenovo LOQ / Legion 4-Zone RGB berbasis ITE (`VID 0x048D`).
- **Python 3.10+** (teruji pada Python 3.14).

### 1. Clone & Siapkan Virtual Environment
```powershell
git clone https://github.com/RamliFarijiZamhuri/LOQ-RGB-Controller.git
cd LOQ-RGB-Controller

python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

### 2. Verifikasi & Benchmark Hardware (Opsional)
Jalankan diagnostik read-only untuk memastikan controller ITE (4-Zone atau 24-Zone LampArray) terdeteksi:
```powershell
.\.venv\Scripts\python.exe main.py --diagnose
```
Untuk menghasilkan laporan benchmark reproducible (throughput 60 FPS, latency `avg/p95/max`, idle keep-alive/wake, dan `force_reconnect`):
```powershell
.\.venv\Scripts\python.exe benchmark_hardware.py --frames 120 --fps 60 --idle-sec 4.0
```

### 3. Jalankan Aplikasi GUI & Kontrol CLI (IPC)
```powershell
# Normal (menampilkan jendela GUI, atau memunculkan jendela yang sudah berjalan)
.\.venv\Scripts\python.exe main.py

# Mode senyap penuh di background (tanpa taskbar / system tray)
.\.venv\Scripts\python.exe main.py --minimized

# Kontrol cepat lewat CLI (otomatis diteruskan ke instance yang sedang berjalan via IPC lokal)
.\.venv\Scripts\python.exe main.py --cmd on
.\.venv\Scripts\python.exe main.py --cmd off
.\.venv\Scripts\python.exe main.py --cmd toggle
.\.venv\Scripts\python.exe main.py --profile profile_2
.\.venv\Scripts\python.exe main.py --mode breathing_glow
```
Perintah CLI yang sama juga berfungsi langsung pada `LOQ-RGB-Controller.exe` (mis. `LOQ-RGB-Controller.exe --cmd toggle`).

---

## Build Executable Windows (PyInstaller)

Tersedia dua konfigurasi PyInstaller yang keduanya menyertakan folder `assets/` (ikon + font lokal `Montserrat`), seluruh 20 mode bawaan (`collect_submodules("modes")`), dan mengecualikan modul Qt berat (`QtWebEngine`, `QtPdf`, `QtQuick`, `Qt3D`, dll.):

1. **Fast Startup (`--onedir`, direkomendasikan untuk pemakaian harian)** via [`build.spec`](build.spec):
```powershell
.\.venv\Scripts\python.exe -m pip install pyinstaller
.\.venv\Scripts\python.exe -m PyInstaller --clean --noconfirm build.spec
```
Hasil build tersedia di `dist\LOQ-RGB-Controller\` (`LOQ-RGB-Controller.exe` + `_internal\`).

2. **Portable Single-File (`--onefile`)** via [`build_exe.spec`](build_exe.spec):
```powershell
.\.venv\Scripts\python.exe -m PyInstaller --clean --noconfirm build_exe.spec
```
Hasil build tersedia di `dist\LOQ-RGB-Controller.exe`.

3. **Windows Installer (`Setup.exe` — Per-User, Tanpa Hak Admin)** via [`installer/LOQ-RGB-Setup.iss`](installer/LOQ-RGB-Setup.iss) (membutuhkan [Inno Setup 6](https://jrsoftware.org/isinfo.php) setelah menjalankan `build.spec`):
```powershell
& "C:\Program Files (x86)\Inno Setup 6\ISCC.exe" /DMyAppVersion=1.4.0 installer\LOQ-RGB-Setup.iss
```
Hasil installer tersedia di `dist\LOQ-RGB-Controller-v1.4.0-Setup.exe`. Installer memasang ke `%LOCALAPPDATA%\Programs\LOQ-RGB-Controller`, otomatis menutup instance lama saat upgrade, membuat shortcut Start Menu + entri Uninstall Windows, dan mempertahankan `config.json`.

> **Catatan Windows SmartScreen:** Karena installer maupun `.exe` belum memiliki *code-signing certificate* berbayar, Windows SmartScreen dapat menampilkan peringatan saat pertama dijalankan. Verifikasi integritas file menggunakan `SHA256SUMS.txt` di halaman GitHub Release atau bangun sendiri dari source code.

---

## Automated Tests & CI

Jalankan seluruh unit test (HID di-mock, tidak memerlukan keyboard fisik terpasang):
```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Workflow GitHub Actions tersedia di `.github/workflows/`:
- **[ci.yml](.github/workflows/ci.yml):** Menjalankan `compileall` dan unit test pada matriks **Python `3.10`, `3.12`, dan `3.13`**, membangun & memverifikasi bundle PyInstaller (`build.spec`, aset, font, 20 mode), menjalankan **smoke test executable nyata** (`--minimized` + IPC `--cmd off/show`), serta memverifikasi kompilasi installer Inno Setup (`LOQ-RGB-Setup.iss`) di `windows-latest`.
- **[release.yml](.github/workflows/release.yml):** Dipicu otomatis oleh tag versi (`v*.*.*`) untuk menjalankan test Python `3.10`/`3.12`/`3.13`, smoke test `.exe`, membangun **Windows Installer (`Setup.exe`)**, paket `--onedir` (`.zip`), dan `--onefile` (`.exe`), serta menghasilkan `SHA256SUMS.txt` dan catatan Release otomatis ke GitHub Release.

---

## Membuat Plugin Mode Kustom

> [!CAUTION]
> **Peringatan Keamanan Plugin Eksternal:** File `.py` di folder `plugins/` dimuat dan **dieksekusi sebagai kode Python penuh** dengan hak akses akun Windows Anda (tanpa sandbox). **Hanya pasang plugin eksternal dari sumber yang Anda percaya** dan tinjau isi kodenya sebelum meletakkannya di folder `plugins/`.

Anda dapat menambahkan mode baru **tanpa perlu mengubah core engine atau me-rebuild `.exe`**:
1. Buat folder `plugins\` di sebelah `LOQ-RGB-Controller.exe` (atau taruh file `.py` baru di folder `modes/` saat development).
2. Buat kelas turunan `BaseMode` yang mengembalikan **24 tuple RGB** (Virtual 24-Zone Canvas) atau **4 tuple RGB** (langsung ke 4 zona fisik):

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

Restart aplikasi dan mode baru otomatis muncul di grid GUI!

---

## Troubleshooting

- **Popup Windows SmartScreen ("Windows protected your PC"):** Wajar muncul pada `.exe` open-source yang belum memiliki *code-signing certificate* berbayar. Klik **More info → Run anyway**, atau bangun sendiri `.exe`-nya langsung dari source code di repositori ini.
- **Lampu berkedip atau berebut warna:** Pastikan efek RGB bawaan di **Lenovo Vantage** tidak sedang berjalan bersamaan, dan matikan **Windows Dynamic Lighting** (`Settings → Personalization → Dynamic Lighting → Off`).
- **Device HID tidak terdeteksi / 24-Zone gagal tersambung:** Jalankan `LOQ-RGB-Controller.exe --diagnose` (atau `.\.venv\Scripts\python.exe main.py --diagnose`) untuk melihat daftar interface `VID 0x048D`. Khusus seri **24-Zone (LOQ Gen 10/11)**, pastikan `Settings → Personalization → Dynamic Lighting` dalam posisi **Off** lalu klik tombol **Reconnect** di pojok kanan atas.
- **Aplikasi tidak muncul saat dibuka lagi:** Jika sudah berjalan senyap di background, membuka `.exe` kedua kalinya otomatis memunculkan GUI lewat socket lokal `127.0.0.1:49152`. Pastikan tidak ada firewall lokal yang memblokir koneksi loopback `127.0.0.1`.

---

## Disclaimer & Lisensi

- Proyek ini mengontrol backlight **murni melalui perintah software HID standar** dan **tidak memodifikasi firmware EC/keyboard**. Gunakan dengan risiko Anda sendiri.
- Dirilis di bawah lisensi **[MIT License](LICENSE)** — bebas digunakan, dimodifikasi, dan dibagikan.
