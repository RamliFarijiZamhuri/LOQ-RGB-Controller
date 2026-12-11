"""Persistent JSON configuration storage with clean schema migration."""

from __future__ import annotations

import json
import logging
from copy import deepcopy
from typing import Any

from core.paths import get_config_file

logger = logging.getLogger(__name__)

CURRENT_CONFIG_VERSION = 2

DEFAULT_CONFIG: dict[str, Any] = {
    "config_version": CURRENT_CONFIG_VERSION,
    "active_mode": "ripple_type",   # Mode ID or "off" (persists Off state across restarts!)
    "last_active_mode": "ripple_type",
    "fps": 60,                      # Hardware refresh rate (15 | 30 | 45 | 60 FPS), default 60
    "brightness": 4,                # Discrete scale 1..4 (25%, 50%, 75%, 100%), default 4
    "speed": 4,                     # Discrete scale 1..4 (default 4 = max speed)
    "smoothness": 55,               # 0..100 exponential lerp smoothing
    "palette": "Cyberpunk",         # Rainbow | Cyberpunk | Vaporwave | Pastel
    "start_with_windows": False,    # Synced with HKCU\...\Run (--minimized)
    "turn_off_on_exit": False,
    # Static mode
    "static_colors": [
        [0, 212, 255],
        [0, 150, 255],
        [130, 80, 255],
        [255, 40, 180],
    ],
    "static_sync_all": False,
    # Smooth Wave options
    "wave_direction": "right",      # "right" | "left"
    # Ripple Type options (default True Blackout until internal keypress!)
    "reactive_base_glow": False,
    "reactive_color": [0, 230, 255],
    "reactive_use_palette": True,
    # Pulse & Scanner options
    "pulse_submode": "pulse_center",  # "pulse_center" | "cylon_scanner"
    # Aurora & Rain options
    "aurora_submode": "aurora",       # "aurora" | "raindrop"
    # Screen Ambilight options
    "ambilight_boost": 135,           # 100..180 saturation boost %
}


class ConfigManager:
    """Loads and saves application settings to %APPDATA%/LOQ-RGB-Controller/config.json."""

    def __init__(self) -> None:
        self._path = get_config_file()
        self._data: dict[str, Any] = deepcopy(DEFAULT_CONFIG)
        self.load()

    def load(self) -> dict[str, Any]:
        if not self._path.exists():
            return self._data
        try:
            with self._path.open("r", encoding="utf-8") as fh:
                loaded = json.load(fh)
            if isinstance(loaded, dict):
                self._data = deepcopy(DEFAULT_CONFIG)
                self._data.update(loaded)
                migrated = False

                if self._data.get("active_mode") == "reactive_typing":
                    self._data["active_mode"] = "ripple_type"
                    migrated = True

                # Migrate pre-v2 (0..100 sliders & glow-on) cleanly to discrete 1..4 defaults & Ripple blackout
                if int(self._data.get("config_version", 1)) < CURRENT_CONFIG_VERSION:
                    self._data["brightness"] = 4
                    self._data["speed"] = 4
                    self._data["reactive_base_glow"] = False
                    self._data["config_version"] = CURRENT_CONFIG_VERSION
                    migrated = True
                else:
                    b = int(self._data.get("brightness", 4))
                    s = int(self._data.get("speed", 4))
                    sm = int(self._data.get("smoothness", 55))
                    fps = int(self._data.get("fps", 60))
                    self._data["brightness"] = max(1, min(4, b))
                    self._data["speed"] = max(1, min(4, s))
                    self._data["smoothness"] = max(0, min(100, sm))
                    self._data["fps"] = max(10, min(60, fps))
                    self._data["start_with_windows"] = bool(self._data.get("start_with_windows", False))

                if migrated:
                    self.save()
        except Exception as exc:
            logger.warning("Failed to load config (%s), using defaults.", exc)
        return self._data

    def save(self) -> None:
        try:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            tmp_path = self._path.with_suffix(".tmp")
            with tmp_path.open("w", encoding="utf-8") as fh:
                json.dump(self._data, fh, indent=2)
            tmp_path.replace(self._path)
        except Exception as exc:
            logger.warning("Failed to save config: %s", exc)

    def get(self, key: str, default: Any = None) -> Any:
        return self._data.get(key, default)

    def set(self, key: str, value: Any, autosave: bool = False) -> None:
        self._data[key] = value
        if autosave:
            self.save()

    def snapshot(self) -> dict[str, Any]:
        return deepcopy(self._data)
