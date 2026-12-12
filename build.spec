# -*- mode: python ; coding: utf-8 -*-
r"""
PyInstaller --onedir --windowed build specification for LOQ 4-Zone RGB Controller v1.2.0.

Build command:
    .\.venv\Scripts\python.exe -m PyInstaller --noconfirm build.spec

Output:
    dist\LOQ-RGB-Controller\LOQ-RGB-Controller.exe  (fast-startup --onedir Windows bundle)

External user plugins:
    Place extra `.py` mode files inside a `plugins\` folder next to the `.exe`
    and they will be discovered automatically on launch.
"""

from pathlib import Path
from PyInstaller.utils.hooks import collect_submodules

block_cipher = None
project_root = Path(SPECPATH)
icon_path = project_root / "assets" / "app_icon.ico"

# Dynamically collect all 20 built-in modes + UI submodules so no mode is ever missed
hidden_modes = collect_submodules("modes")
hidden_ui = collect_submodules("ui")

a = Analysis(
    ["main.py"],
    pathex=[str(project_root)],
    binaries=[],
    datas=[
        # Bundle read-only assets (app_icon.ico, app_icon.png, assets/fonts/*.ttf) into sys._MEIPASS/assets
        ("assets", "assets"),
    ],
    hiddenimports=[
        *hidden_modes,
        *hidden_ui,
        "hid",
        "mss.windows",
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        # Exclude heavy unused PySide6 modules & removed legacy/audio dependencies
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
        "pyaudiowpatch",
        "pyaudio",
        "numpy",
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
    [],
    exclude_binaries=True,  # --onedir mode for fast instant startup (no %TEMP% unpack delay)
    name="LOQ-RGB-Controller",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,  # --windowed mode (no black terminal window)
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=str(icon_path) if icon_path.exists() else None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name="LOQ-RGB-Controller",
)
