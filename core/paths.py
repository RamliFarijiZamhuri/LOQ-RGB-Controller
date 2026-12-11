"""PyInstaller-safe path resolution helpers for resources, plugins, and config."""

from __future__ import annotations

import os
import sys
from pathlib import Path

APP_NAME = "LOQ-RGB-Controller"


def is_frozen() -> bool:
    """Return True when running from a PyInstaller-frozen executable."""
    return bool(getattr(sys, "frozen", False))


def get_bundle_dir() -> Path:
    """
    Return the root directory containing bundled read-only resources.
    - Frozen (PyInstaller --onefile or --onedir 6+): sys._MEIPASS
    - Development: repository root (parent of `core/`)
    """
    meipass = getattr(sys, "_MEIPASS", None)
    if is_frozen() and meipass:
        return Path(meipass).resolve()
    if is_frozen():
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


def get_executable_dir() -> Path:
    """
    Return the directory containing the running executable (or project root in dev).
    Useful for optional sidecar user plugins placed next to the .exe.
    """
    if is_frozen():
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


def get_resource_path(*relative_parts: str) -> Path:
    """
    Resolve a read-only resource/asset path safely in both dev and PyInstaller builds.
    Checks the bundle directory (`sys._MEIPASS`) first, then falls back to the exe dir.
    """
    bundle_candidate = get_bundle_dir().joinpath(*relative_parts)
    if bundle_candidate.exists():
        return bundle_candidate
    return get_executable_dir().joinpath(*relative_parts)


def get_modes_search_dirs() -> list[Path]:
    """
    Return candidate directories to scan for mode plugins (deduplicated).
    Includes bundled `modes/` (dev or --add-data) and optional external `plugins/`
    next to the executable so users can add custom modes without rebuilding the .exe.
    """
    candidates = [
        get_bundle_dir() / "modes",
        get_executable_dir() / "modes",
        get_executable_dir() / "plugins",
    ]
    seen: set[Path] = set()
    result: list[Path] = []
    for path in candidates:
        try:
            resolved = path.resolve()
        except OSError:
            continue
        if resolved not in seen and resolved.is_dir():
            seen.add(resolved)
            result.append(resolved)
    return result


def get_config_dir() -> Path:
    """
    Return a persistent writable directory for user settings.
    Never writes inside `sys._MEIPASS` (which is ephemeral in --onefile builds).
    Falls back cleanly if APPDATA is unavailable or restricted.
    """
    import tempfile

    candidates: list[Path] = []
    appdata = os.environ.get("APPDATA")
    if appdata:
        candidates.append(Path(appdata) / APP_NAME)
    candidates.append(Path.home() / f".{APP_NAME.lower()}")
    candidates.append(get_executable_dir() / ".config")
    candidates.append(Path(tempfile.gettempdir()) / APP_NAME)

    for base in candidates:
        try:
            base.mkdir(parents=True, exist_ok=True)
            return base
        except OSError:
            continue

    return Path(tempfile.gettempdir())


def get_config_file() -> Path:
    """Return full path to the JSON user configuration file."""
    return get_config_dir() / "config.json"
