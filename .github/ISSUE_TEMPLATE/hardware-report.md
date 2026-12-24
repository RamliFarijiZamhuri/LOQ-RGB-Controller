---
name: Keyboard Support & Compatibility Report
about: Report whether your Lenovo laptop works (4-Zone / 24-Zone) or request support for a new model
title: "[Keyboard Support] <Laptop Model, e.g. Lenovo LOQ 15IRX10>"
labels: hardware-compatibility
assignees: ""
---

Thanks for helping test or request support in **LOQ RGB Controller**!

### Device Information
- **Laptop model & MTM:** *(e.g., Lenovo LOQ 15IRX10 — 83JE...)*
- **Keyboard RGB type:** *(1-Zone RGB / 4-Zone RGB / 24-Zone RGB / Per-Key)*
- **Windows version & build:** *(e.g., Windows 11 24H2 Build 26100)*
- **App version:** *(e.g., v2.0.0)*
- **Status badge in top-right corner:** *(e.g., green `ITE 8295`, `24-Zone Controller`, or red/error message)*

### Test Results (if already tested)
- [ ] **Windows Dynamic Lighting** turned **Off** *(required for 24-Zone)*
- [ ] Controller detected automatically (green dot + `4-Zone` or `24-Zone Controller` header)
- [ ] Colors & animations respond smoothly (`Static`, `Smooth Wave`, `Breathing Glow`, etc.)
- [ ] For **24-Zone**: wave flows cleanly left-to-right across all 24 zones
- [ ] `Off` mode turns LEDs completely off
- [ ] `Brightness 1–4` & `Speed 1–4` work as expected
- [ ] Global shortcuts (`Ctrl + Alt + Space`, `Ctrl + Alt + ↑/↓`) work
- [ ] `Ripple Type` reacts to the internal keyboard (and ignores external keyboards if tested)
- [ ] Recovers cleanly after *Sleep → Wake*

### `--diagnose` Output (highly recommended)
Run `LOQ-RGB-Controller.exe --diagnose` and paste the contents of `%APPDATA%\LOQ-RGB-Controller\loq-rgb-diagnose.txt` below:

```text
(paste diagnostic output here)
```

### Additional Notes (optional)
*(Any quirks, flickering, or `benchmark_hardware.py --markdown` results.)*
