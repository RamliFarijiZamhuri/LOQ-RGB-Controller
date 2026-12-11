import colorsys
import math
import sys
import time
import hid

VENDOR_ID = 0x048D
TARGET_USAGE_PAGE = 0xFF89
TARGET_USAGE = 0x00CC
REPORT_LENGTH = 33


def build_feature_report(
    zones: list[tuple[int, int, int]],
    speed: int = 1,
    brightness: int = 2,
) -> bytes:
    """
    Build a 33-byte Feature Report for Lenovo LOQ / Legion 4-Zone ITE keyboard.
    byte[0] = 0xCC (Report ID)
    byte[1] = 0x16
    byte[2] = 0x01 (Static mode)
    byte[3] = speed (1-4)
    byte[4] = brightness (1-2)
    byte[5..16] = 4 zones RGB (12 bytes)
    byte[17..32] = 0x00
    """
    if len(zones) != 4:
        raise ValueError("Exactly 4 RGB tuples are required.")

    buf = bytearray(REPORT_LENGTH)
    buf[0] = 0xCC
    buf[1] = 0x16
    buf[2] = 0x01
    buf[3] = max(1, min(4, int(speed)))
    buf[4] = max(1, min(2, int(brightness)))

    idx = 5
    for r, g, b in zones:
        buf[idx] = max(0, min(255, int(r)))
        buf[idx + 1] = max(0, min(255, int(g)))
        buf[idx + 2] = max(0, min(255, int(b)))
        idx += 3

    return bytes(buf)


def discover_ite_devices() -> list[dict]:
    """Enumerate all HID interfaces matching VID 0x048D and print detailed info."""
    all_ite = hid.enumerate(VENDOR_ID, 0)
    print(f"=== Scanning HID Devices with VID 0x{VENDOR_ID:04X} ===")
    if not all_ite:
        print("Tidak ditemukan device HID dengan VID 0x048D.")
        return []

    matched = []
    for i, info in enumerate(all_ite, start=1):
        vid = info.get("vendor_id", 0)
        pid = info.get("product_id", 0)
        upage = info.get("usage_page", 0)
        usage = info.get("usage", 0)
        path = info.get("path", b"")
        path_str = path.decode("utf-8", errors="replace") if isinstance(path, (bytes, bytearray)) else str(path)
        product = info.get("product_string") or "-"
        manufacturer = info.get("manufacturer_string") or "-"

        is_target = (upage == TARGET_USAGE_PAGE and usage == TARGET_USAGE)
        marker = " <-- TARGET MATCH" if is_target else ""

        print(
            f"[{i}] VID=0x{vid:04X} PID=0x{pid:04X} | "
            f"usage_page=0x{upage:04X} usage=0x{usage:04X} | "
            f"product='{product}' mfr='{manufacturer}'{marker}\n"
            f"    path={path_str}"
        )
        if is_target:
            matched.append(info)

    print()
    return matched


def main() -> int:
    matched_devices = discover_ite_devices()
    if not matched_devices:
        print(
            f"[ERROR] Tidak ada interface dengan VID=0x{VENDOR_ID:04X}, "
            f"usage_page=0x{TARGET_USAGE_PAGE:04X}, usage=0x{TARGET_USAGE:04X}."
        )
        return 1

    target = matched_devices[0]
    print(
        f"Membuka target device: VID=0x{target['vendor_id']:04X} "
        f"PID=0x{target['product_id']:04X}..."
    )

    dev = hid.device()
    try:
        dev.open_path(target["path"])
        print("Berhasil terhubung ke controller keyboard ITE!\n")

        # 1) Test warna statis berbeda di tiap zona selama 3 detik
        static_zones = [
            (255, 0, 0),      # Zona 1: Merah
            (0, 255, 0),      # Zona 2: Hijau
            (0, 0, 255),      # Zona 3: Biru
            (255, 255, 255),  # Zona 4: Putih
        ]
        print("[TEST 1/2] Mengirim warna statis (Z1=Merah, Z2=Hijau, Z3=Biru, Z4=Putih) selama 3 detik...")
        report = build_feature_report(static_zones, speed=1, brightness=2)
        sent = dev.send_feature_report(report)
        if sent < 0:
            raise OSError("send_feature_report gagal (return < 0).")
        print(f"  Feature report terkirim ({sent} bytes). Menunggu 3 detik...")
        time.sleep(3.0)

        # 2) Test animasi wave + breathing lembut 20 FPS selama 5 detik
        fps = 20
        duration = 5.0
        frame_interval = 1.0 / fps
        total_frames = int(fps * duration)

        print(f"[TEST 2/2] Menjalankan animasi RGB Wave + Breathing ({fps} FPS) selama {duration:.0f} detik...")
        start_time = time.perf_counter()

        for frame in range(total_frames):
            t = time.perf_counter() - start_time
            # Breathing envelope (0.25 .. 1.0) + hue wave across 4 zones
            breath = 0.625 + 0.375 * math.sin(2.0 * math.pi * 0.5 * t)
            zones = []
            for z in range(4):
                hue = (t * 0.35 + z * 0.18) % 1.0
                r_f, g_f, b_f = colorsys.hsv_to_rgb(hue, 1.0, breath)
                zones.append((int(r_f * 255), int(g_f * 255), int(b_f * 255)))

            pkt = build_feature_report(zones, speed=1, brightness=2)
            dev.send_feature_report(pkt)

            next_tick = start_time + (frame + 1) * frame_interval
            sleep_for = next_tick - time.perf_counter()
            if sleep_for > 0:
                time.sleep(sleep_for)

        print("\nSelesai! Semua paket tes berhasil dikirim.")
        return 0

    except Exception as exc:
        print(f"\n[ERROR] Gagal berkomunikasi dengan HID device: {exc}")
        return 2
    finally:
        try:
            dev.close()
        except Exception:
            pass


if __name__ == "__main__":
    sys.exit(main())
