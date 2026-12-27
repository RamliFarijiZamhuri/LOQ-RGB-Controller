//! Ultra-lightweight 4-slice screen ambilight via Windows GDI `BitBlt` (zero dGPU wake-up).

use windows::Win32::Graphics::Gdi::{
    CreateCompatibleBitmap, CreateCompatibleDC, DeleteDC, DeleteObject, GetDC, GetDIBits,
    ReleaseDC, SelectObject, SetStretchBltMode, StretchBlt, BITMAPINFO, BITMAPINFOHEADER, BI_RGB,
    COLORONCOLOR, DIB_RGB_COLORS, SRCCOPY,
};
use windows::Win32::UI::WindowsAndMessaging::{GetSystemMetrics, SM_CXSCREEN, SM_CYSCREEN};

use crate::drivers::base::Rgb;
use crate::modes::clamp_rgb;

/// Downscale capture grid (48x24 BGRA = ~4.5 KB, 12 cols per keyboard zone).
const SAMPLE_W: i32 = 48;
const SAMPLE_H: i32 = 24;

pub fn boost_saturation(r: f32, g: f32, b: f32, factor: f32) -> Rgb {
    let rf = (r / 255.0).clamp(0.0, 1.0);
    let gf = (g / 255.0).clamp(0.0, 1.0);
    let bf = (b / 255.0).clamp(0.0, 1.0);
    let cmax = rf.max(gf).max(bf);
    let cmin = rf.min(gf).min(bf);
    let delta = cmax - cmin;

    let h = if delta <= 1e-6 {
        0.0
    } else if (cmax - rf).abs() <= 1e-6 {
        ((gf - bf) / delta).rem_euclid(6.0)
    } else if (cmax - gf).abs() <= 1e-6 {
        (bf - rf) / delta + 2.0
    } else {
        (rf - gf) / delta + 4.0
    };
    let s = if cmax <= 1e-6 {
        0.0
    } else {
        (delta / cmax * factor).clamp(0.0, 1.0)
    };
    let v = if cmax > 0.05 {
        cmax.powf(0.85).clamp(0.0, 1.0)
    } else {
        cmax
    };

    let c = v * s;
    let x = c * (1.0 - (h.rem_euclid(2.0) - 1.0).abs());
    let m = v - c;
    let (ro, go, bo) = match h.floor() as i32 {
        0 => (c, x, 0.0),
        1 => (x, c, 0.0),
        2 => (0.0, c, x),
        3 => (0.0, x, c),
        4 => (x, 0.0, c),
        _ => (c, 0.0, x),
    };
    clamp_rgb((ro + m) * 255.0, (go + m) * 255.0, (bo + m) * 255.0)
}

/// Capture primary screen via GDI `BitBlt` into a tiny 48x24 buffer and return 4 zone colors.
pub fn capture_4_slices(boost_factor: f32) -> [Rgb; 4] {
    unsafe {
        let src_w = GetSystemMetrics(SM_CXSCREEN);
        let src_h = GetSystemMetrics(SM_CYSCREEN);
        if src_w < 4 || src_h < 4 {
            return [(0, 0, 0); 4];
        }
        let hdc_screen = GetDC(None);
        if hdc_screen.is_invalid() {
            return [(0, 0, 0); 4];
        }
        let hdc_mem = CreateCompatibleDC(Some(hdc_screen));
        let hbm = CreateCompatibleBitmap(hdc_screen, SAMPLE_W, SAMPLE_H);
        let old = SelectObject(hdc_mem, hbm.into());

        let _ = SetStretchBltMode(hdc_mem, COLORONCOLOR);
        let ok = StretchBlt(
            hdc_mem,
            0,
            0,
            SAMPLE_W,
            SAMPLE_H,
            Some(hdc_screen),
            0,
            (src_h as f32 * 0.06) as i32,
            src_w,
            (src_h as f32 * 0.88) as i32,
            SRCCOPY,
        )
        .as_bool();

        let mut pixels = vec![0u8; (SAMPLE_W * SAMPLE_H * 4) as usize];
        let mut out = [(0, 0, 0); 4];
        if ok {
            let mut bmi = BITMAPINFO {
                bmiHeader: BITMAPINFOHEADER {
                    biSize: std::mem::size_of::<BITMAPINFOHEADER>() as u32,
                    biWidth: SAMPLE_W,
                    biHeight: -SAMPLE_H, // top-down
                    biPlanes: 1,
                    biBitCount: 32,
                    biCompression: BI_RGB.0,
                    ..Default::default()
                },
                ..Default::default()
            };
            let copied = GetDIBits(
                hdc_mem,
                hbm,
                0,
                SAMPLE_H as u32,
                Some(pixels.as_mut_ptr().cast()),
                &mut bmi,
                DIB_RGB_COLORS,
            );
            if copied > 0 {
                let slice_w = (SAMPLE_W / 4) as usize;
                for (s, slot) in out.iter_mut().enumerate() {
                    let (mut ra, mut ga, mut ba, mut wa) = (0.0_f32, 0.0_f32, 0.0_f32, 0.0_f32);
                    for y in 0..SAMPLE_H as usize {
                        let row = y * (SAMPLE_W as usize) * 4;
                        for x in (s * slice_w)..((s + 1) * slice_w) {
                            let idx = row + x * 4;
                            let b = f32::from(pixels[idx]);
                            let g = f32::from(pixels[idx + 1]);
                            let r = f32::from(pixels[idx + 2]);
                            let cmax = r.max(g).max(b);
                            let cmin = r.min(g).min(b);
                            let w = 0.25 + ((cmax - cmin) / 255.0) * 1.75 + (cmax / 255.0) * 0.35;
                            ra += r * w;
                            ga += g * w;
                            ba += b * w;
                            wa += w;
                        }
                    }
                    if wa > 0.0 {
                        *slot = boost_saturation(ra / wa, ga / wa, ba / wa, boost_factor);
                    }
                }
            }
        }

        SelectObject(hdc_mem, old);
        let _ = DeleteObject(hbm.into());
        let _ = DeleteDC(hdc_mem);
        ReleaseDC(None, hdc_screen);
        out
    }
}
