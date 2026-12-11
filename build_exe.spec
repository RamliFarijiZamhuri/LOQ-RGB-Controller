# -*- mode: python ; coding: utf-8 -*-
r"""
PyInstaller build specification for Lenovo LOQ 4-Zone RGB Controller.

Build command (after `pip install pyinstaller`):
    .\.venv\Scripts\pyinstaller.exe build_exe.spec

Output:
    dist\LOQ-RGB-Controller.exe  (single-file windowed Windows executable)

External user plugins:
    Place extra `.py` mode files inside a `plugins\` folder next to the `.exe`
    and they will be discovered automatically on launch.
"""

from pathlib import Path

block_cipher = None
project_root = Path(SPECPATH)
icon_path = project_root / "assets" / "app_icon.ico"

a = Analysis(
    ["main.py"],
    pathex=[str(project_root)],
    binaries=[],
    datas=[
        # Bundle read-only assets into sys._MEIPASS/assets
        ("assets", "assets"),
    ],
    hiddenimports=[
        # Built-in mode plugins (20 total, also imported via modes/__init__.py)
        "modes.static",
        "modes.smooth_wave",
        "modes.cyberpunk_wave",
        "modes.ripple_type",
        "modes.pulse_scanner",
        "modes.aurora_rain",
        "modes.screen_ambilight",
        "modes.system_monitor",
        "modes.breathing_glow",
        "modes.wpm_heatmap",
        "modes.campfire",
        "modes.lightning_storm",
        "modes.heartbeat",
        "modes.matrix_pulse",
        "modes.starlight",
        "modes.police_strobe",
        "modes.glitch_cyber",
        "modes.party_burst",
        "modes.meteor_shower",
        "modes.dual_clash",
        # UI package & Windows backends dynamically imported at runtime
        "ui.theme",
        "ui.widgets",
        "hid",
        "mss.windows",
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        # Exclude heavy unused PySide6 modules to keep .exe lightweight
        "PySide6.QtWebEngine",
        "PySide6.QtWebEngineCore",
        "PySide6.QtWebEngineWidgets",
        "PySide6.QtWebChannel",
        "PySide6.QtPdf",
        "PySide6.QtPdfWidgets",
        "PySide6.QtQuick",
        "PySide6.QtQuickWidgets",
        "PySide6.QtQml",
        "PySide6.Qt3DCore",
        "PySide6.Qt3DRender",
        "PySide6.Qt3DInput",
        "PySide6.Qt3DLogic",
        "PySide6.Qt3DExtras",
        "PySide6.QtMultimedia",
        "PySide6.QtMultimediaWidgets",
        "PySide6.QtCharts",
        "PySide6.QtDataVisualization",
        "PySide6.QtDesigner",
        "PySide6.QtHelp",
        "PySide6.QtNetwork",
        "PySide6.QtOpenGL",
        "PySide6.QtOpenGLWidgets",
        "PySide6.QtPositioning",
        "PySide6.QtPrintSupport",
        "PySide6.QtSensors",
        "PySide6.QtSerialPort",
        "PySide6.QtSql",
        "PySide6.QtSvg",
        "PySide6.QtSvgWidgets",
        "PySide6.QtTest",
        "PySide6.QtXml",
        "tkinter",
        "pystray",
        "pynput",
        "unittest",
    ],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.zipfiles,
    a.datas,
    [],
    name="LOQ-RGB-Controller",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,  # Windowed GUI app (no black console window)
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=str(icon_path) if icon_path.exists() else None,
)
