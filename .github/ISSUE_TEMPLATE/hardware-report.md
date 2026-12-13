---
name: Hardware Compatibility Report
about: Laporkan hasil uji coba di model Lenovo LOQ / Legion / IdeaPad 4-Zone RGB
title: "[Hardware Report] <Model Laptop, mis. Lenovo LOQ 15APH8>"
labels: hardware-compatibility
assignees: ""
---

Terima kasih sudah membantu menguji **LOQ RGB Controller** di perangkat lain! Isi informasi berikut agar model laptop Anda bisa ditambahkan ke daftar **Teruji Langsung** di `README.md`.

### Informasi Perangkat
- **Model Laptop & MTM:** *(contoh: Lenovo LOQ 15APH8 — 82XT...)*
- **Versi Windows & Build:** *(contoh: Windows 11 24H2 Build 26100)*
- **Versi LOQ RGB Controller:** *(contoh: v1.2.2 — Setup.exe / Portable)*
- **Controller HID yang Terdeteksi:** *(lihat badge kanan atas app atau jalankan `test_hardware.py`, contoh: `ITE Device(8295) VID:0x048D PID:0xC993`)*

### Hasil Pengujian
- [ ] Koneksi HID terdeteksi otomatis (indikator hijau)
- [ ] Ke-4 zona keyboard (`Z1–Z4`) merespons warna dengan benar
- [ ] Mode animasi berjalan mulus (`Smooth Wave`, `Breathing Glow`, dll.)
- [ ] Mode `Off` benar-benar mematikan lampu (*True Hardware Off*)
- [ ] `Brightness 1–4` & `Speed 1–4` bekerja normal
- [ ] Global shortcut (`Ctrl + Alt + Space`, `Ctrl + Alt + ↑/↓`) bekerja normal
- [ ] `Ripple Type` merespons keyboard internal (dan mengabaikan keyboard eksternal jika diuji)
- [ ] Pemulihan setelah *Sleep → Wake* berjalan normal

### Catatan Tambahan / Output `benchmark_hardware.py` (Opsional)
*(Tempelkan output `python benchmark_hardware.py --markdown` atau catatan kendala jika ada)*
