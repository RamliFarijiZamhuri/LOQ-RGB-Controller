# Lenovo LOQ 4-Zone RGB Controller

![Platform](https://img.shields.io/badge/Platform-Windows%2011-0078D6?style=flat-square&logo=windows11)
![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?style=flat-square&logo=python)
![GUI](https://img.shields.io/badge/GUI-PySide6-41CD52?style=flat-square&logo=qt)
![License](https://img.shields.io/badge/License-MIT-yellow?style=flat-square)

Aplikasi desktop ringan berbasis Python untuk mengontrol keyboard **4-Zone RGB** pada laptop **Lenovo LOQ** (teruji di **Lenovo LOQ 15IRX9 — `83DV00A8ID`**, controller ITE 8295 `VID 0x048D / PID 0xC993`) di Windows 11 — **100% software control via USB HID Feature Report tanpa memodifikasi firmware** dan tanpa memerlukan hak Administrator.

> [!WARNING]
> **Hindari Konflik dengan Lenovo Vantage & Windows Dynamic Lighting!**
> Aplikasi ini mengirim perintah langsung ke controller USB HID `ITE 8295 (0x048D)`. Jika software lain mengakses jalur yang sama secara bersamaan, lampu keyboard akan **berkedip / berebut warna**:
> - **Lenovo Vantage**: Matikan profil RGB di Vantage (atau nonaktifkan izin background Vantage / gunakan **Lenovo Legion Toolkit** dengan opsi *Disable Lenovo Vantage*). Jika suatu saat Anda membuka Vantage, matikan sementara aplikasi ini lewat `Ctrl + Alt + Space` hingga **Off** agar tidak bentrok.
> - **Windows Dynamic Lighting**: Pastikan `Settings → Personalization → Dynamic Lighting` dalam posisi **Off**.
> - **Shortcut `Fn + Space`**: Hindari menekan `Fn + Space` (shortcut EC bawaan Lenovo) saat aplikasi aktif — gunakan **`Ctrl + Alt + Space`** milik aplikasi ini.

---

## Fitur Utama

- **Auto-Detect Hardware ITE (`VID 0x048D`)** — Tidak me-hardcode PID; otomatis memindai interface HID dengan `usage_page == 0xFF89` dan `usage == 0x00CC` serta membedakannya dari chip ITE lain.
- **Virtual 24-Zone Canvas → 4 Zona Fisik** — Engine merender animasi pada kanvas virtual 24 zona lalu men-downsample rata-rata tiap 6 zona menjadi 1 zona fisik, ditambah layer **Exponential Smoothing (Lerp)** agar gradasi terasa halus hingga **60 FPS** (`15 / 30 / 45 / 60 FPS` bisa diubah live).
- **8 Mode Plugin Modular (Strategy Pattern)** — Mendukung pemuatan plugin otomatis dari `modes/` maupun folder eksternal `plugins/` di sebelah `.exe`.
- **Internal Keyboard Only (Win32 Raw Input API)** — Mode **Ripple Type** dan **Global Shortcuts** memfilter perangkat berdasarkan `hDevice` (`ACPI#` / `VID_048D`), sehingga **keyboard eksternal (USB / Bluetooth) diabaikan total** dan tidak memicu kedipan maupun shortcut.
- **Full Silent Background & Single-Instance IPC** — Tanpa ikon di System Tray maupun Taskbar saat diminimize (`--minimized` atau tombol `X`). Membuka `.exe` kedua kalinya otomatis mendeteksi Windows Mutex (`ERROR_ALREADY_EXISTS`), mengirim sinyal `"SHOW"` ke socket lokal `127.0.0.1:49152`, lalu memunculkan kembali GUI yang sudah berjalan.
- **True Hardware Off & Hardware-Safe Brightness (1–4)** — Level brightness `1–4` (`25% / 50% / 75% / 100%`) dilakukan lewat software RGB scaling dengan `byte[4]` dikunci aman ke `2` (High); saat mode **Off** atau **Ripple Type** diam, driver mengirim paket Hardware Off (`byte[2]=0x00, byte[4]=0x00`) agar lampu padam 100% tanpa cahaya sisa.
- **Auto-Reconnect Setelah Sleep/Wake** — Mendeteksi bangun dari Sleep lewat `WM_POWERBROADCAST` maupun lonjakan waktu loop `> 3 detik`, otomatis menutup handle USB yang basi, re-enumerate dengan backoff 2 detik, dan langsung mengirim ulang profil warna terakhir.
- **Persistent Config & Start with Windows** — Seluruh pengaturan (termasuk state `Off`, palet, brightness, speed, smoothness, FPS) tersimpan di `%APPDATA%\LOQ-RGB-Controller\config.json` dengan toggle 1-klik untuk auto-start senyap (`--minimized`) di `HKCU\Software\Microsoft\Windows\CurrentVersion\Run`.

---

## Mode Pencahayaan Bawaan (8 Plugin)

| Mode | File Plugin | Kanvas | Deskripsi |
| :--- | :--- | :---: | :--- |
| **Static** | `modes/static.py` | 4-Zone | Warna statis per zona (klik langsung di preview atau swatch), *Sync all 4 zones*, preset cepat, serta dukungan Color Palette. |
| **Smooth Wave** | `modes/smooth_wave.py` | 24-Zone | Gelombang warna mulus (arah `Left → Right` / `Right → Left`) mengikuti Color Palette aktif (`Rainbow`, `Cyberpunk`, `Vaporwave`, `Pastel`). |
| **Cyberpunk Wave** | `modes/cyberpunk_wave.py` | 24-Zone | Gelombang neon khas Cyan → Electric Blue → Ultraviolet → Hot Magenta. |
| **Ripple Type** | `modes/ripple_type.py` | 24-Zone | Reaktif ketikan **khusus keyboard internal LOQ 15IRX9** (Zona 1 kiri, Zona 2 tengah-kiri, Zona 3 tengah-kanan, Zona 4 Numpad & Panah). Default gelap total saat diam, langsung menyala & merambat saat tombol ditekan. |
| **Pulse & Scanner** | `modes/pulse_scanner.py` | 24-Zone | Sub-mode **Pulse Center** (memancar dari tengah ke pinggir) dan **Cylon Scanner** (sorotan bolak-balik dengan jejak phosphor halus). |
| **Aurora & Rain** | `modes/aurora_rain.py` | 24-Zone | Sub-mode **Aurora Borealis** (gradasi organik pelan) dan **Raindrop Shimmer** (tetesan cahaya acak dengan decay halus). |
| **Screen Ambilight** | `modes/screen_ambilight.py` | 4-Zone | Mengambil warna dominan dari 4 potongan vertikal layar via `mss` dengan downscale striding ringan (`48×24` sampel, ~1 ms CPU, **0 beban GPU RTX 3050**) + slider *Color Vibrance Boost*. |
| **System Monitor** | `modes/system_monitor.py` | 4-Zone | Memantau beban **CPU** di Zona 1–2 (Hijau → Kuning → Merah) dan **RAM** di Zona 3–4 (Cyan → Ungu → Magenta) via `psutil` non-blocking. |

---

## Global Keyboard Shortcuts (Internal Keyboard Only)

Shortcut tetap aktif meski jendela GUI disembunyikan ke background (`X` / `--minimized`), dan **hanya merespons keyboard internal laptop**:

| Shortcut | Fungsi |
| :--- | :--- |
| `Ctrl + Alt + Space` | Cycle berurutan: `Static → Smooth Wave → ... → System Monitor → Off (Paused) → Static` |
| `Ctrl + Alt + ↑` | Naikkan **Brightness** (+1, skala `1–4`) |
| `Ctrl + Alt + ↓` | Turunkan **Brightness** (-1, skala `1–4`) |

> **Catatan:** Pengaturan **Speed (1–4)**, **Smoothness (Lerp)**, **Color Palette**, dan **FPS (15/30/45/60)** diatur melalui GUI aplikasi. Untuk menutup proses background secara total, klik tombol **`Quit App (Matikan Total)`** di pojok kanan bawah GUI.

---

## Arsitektur & Struktur Proyek

```text
loq-rgb-controller/
├── main.py                     # Entry point, PySide6 GUI, silent background & power events
├── build_exe.spec              # Konfigurasi PyInstaller single-file .exe (ringan, tanpa WebEngine)
├── requirements.txt            # Daftar dependensi Python
├── test_hardware.py            # Skrip CLI diagnostik Fase 1 untuk verifikasi hardware ITE
├── assets/
│   ├── app_icon.ico            # Ikon aplikasi multi-resolusi (Windows .exe & GUI)
│   └── app_icon.png
├── core/
│   ├── paths.py                # Helper path PyInstaller-safe (mendukung sys._MEIPASS)
│   ├── config.py               # Persistensi konfigurasi atomic ke %APPDATA%
│   ├── autostart.py            # Toggle Start with Windows di HKCU\...\Run (--minimized)
│   ├── single_instance.py      # Windows Kernel Mutex + Socket IPC 127.0.0.1:49152
│   ├── internal_keyboard.py    # Win32 Raw Input (RIDEV_INPUTSINK) filter internal-only
│   ├── hotkeys.py              # Global shortcut manager berbasis internal keyboard
│   ├── palettes.py             # Palet Rainbow, Cyberpunk, Vaporwave, Pastel
│   ├── hid_driver.py           # Wrapper hidapi thread-safe (persistent handle, 2s backoff)
│   └── engine.py               # Background worker (24->4 downsampling, lerp, frame-diff, sleep recovery)
└── modes/
    ├── __init__.py             # Ekspor eksplisit plugin bawaan untuk PyInstaller
    ├── base.py                 # Kontrak abstrak BaseMode & RenderContext
    ├── loader.py               # Hybrid plugin discovery (built-in + folder eksternal plugins/)
    ├── static.py
    ├── smooth_wave.py
    ├── cyberpunk_wave.py
    ├── ripple_type.py
    ├── pulse_scanner.py
    ├── aurora_rain.py
    ├── screen_ambilight.py
    └── system_monitor.py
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

### 2. Verifikasi Hardware (Opsional)
Jalankan tes cepat untuk memastikan controller ITE terdeteksi dan 4 zona merespons:
```powershell
.\.venv\Scripts\python.exe test_hardware.py
```

### 3. Jalankan Aplikasi GUI
```powershell
# Normal (menampilkan jendela GUI)
.\.venv\Scripts\python.exe main.py

# Mode senyap penuh di background (tanpa taskbar / system tray)
.\.venv\Scripts\python.exe main.py --minimized

# Langsung membuka mode tertentu
.\.venv\Scripts\python.exe main.py --mode smooth_wave
```

---

## Build Standalone `.exe` (PyInstaller)

File [build_exe.spec](build_exe.spec) sudah dioptimasi untuk mengecualikan modul Qt berat (`QtWebEngine`, `QtPdf`, `QtQuick`, `Qt3D`, dll.) sehingga menghasilkan 1 file `.exe` ringan (~46 MB):

```powershell
.\.venv\Scripts\python.exe -m pip install pyinstaller
.\.venv\Scripts\pyinstaller.exe --clean --noconfirm build_exe.spec
```

Hasil build tersedia di `dist\LOQ-RGB-Controller.exe`.

> **Tips Pemakaian Harian:** Salin `dist\LOQ-RGB-Controller.exe` ke folder permanen di drive `C:` (misalnya `%LOCALAPPDATA%\Programs\LOQ-RGB-Controller\`), jalankan sekali, lalu centang **`Start with Windows (--minimized)`**.

---

## Membuat Plugin Mode Kustom

Anda dapat menambahkan mode baru **tanpa perlu mengubah core engine atau me-rebuild `.exe`**:
1. Buat folder `plugins\` di sebelah `LOQ-RGB-Controller.exe` (atau taruh file `.py` baru di folder `modes/` saat development).
2. Buat kelas turunan `BaseMode` yang mengembalikan **24 tuple RGB** (Virtual 24-Zone Canvas) atau **4 tuple RGB** (langsung ke 4 zona fisik):

```python
from modes.base import BaseMode, RenderContext, VIRTUAL_ZONE_COUNT

class BreathingCyanMode(BaseMode):
    mode_id = "breathing_cyan"
    name = "Breathing Cyan"
    description = "Efek napas biru cyan lembut di seluruh zona."
    sort_order = 60
    supports_speed = True
    supports_palette = False

    def render(self, ctx: RenderContext):
        import math
        glow = 0.5 + 0.5 * math.sin(ctx.elapsed * 2.0 * ctx.speed)
        col = (0, int(220 * glow), int(255 * glow))
        return [col] * VIRTUAL_ZONE_COUNT
```

Restart aplikasi dan mode baru otomatis muncul di daftar GUI!

---

## Troubleshooting

- **Popup Windows SmartScreen ("Windows protected your PC"):** Wajar muncul pada `.exe` open-source yang belum memiliki *code-signing certificate* berbayar. Klik **More info → Run anyway**, atau bangun sendiri `.exe`-nya langsung dari source code di repositori ini.
- **Lampu berkedip atau berebut warna:** Pastikan efek RGB bawaan di **Lenovo Vantage** tidak sedang berjalan bersamaan, dan matikan **Windows Dynamic Lighting** (`Settings → Personalization → Dynamic Lighting → Off`).
- **Device HID tidak terdeteksi:** Jalankan `.\.venv\Scripts\python.exe test_hardware.py` untuk melihat daftar interface `VID 0x048D` yang terpasang di laptop Anda.
- **Aplikasi tidak muncul saat dibuka lagi:** Jika sudah berjalan senyap di background, membuka `.exe` kedua kalinya otomatis memunculkan GUI lewat socket lokal `127.0.0.1:49152`. Pastikan tidak ada firewall lokal yang memblokir koneksi loopback `127.0.0.1`.

---

## Disclaimer & Lisensi

- Proyek ini mengontrol backlight **murni melalui perintah software HID standar** dan **tidak memodifikasi firmware EC/keyboard**. Gunakan dengan risiko Anda sendiri.
- Dirilis di bawah lisensi **[MIT License](LICENSE)** — bebas digunakan, dimodifikasi, dan dibagikan.
