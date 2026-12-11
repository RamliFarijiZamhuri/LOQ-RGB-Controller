"""Persistent JSON configuration storage with Profiles 1-4, Favorites, and clean migration."""

from __future__ import annotations

import json
import logging
from copy import deepcopy
from typing import Any

from core.paths import get_config_file

logger = logging.getLogger(__name__)

CURRENT_CONFIG_VERSION = 3

DEFAULT_PROFILES: dict[str, dict[str, Any]] = {
    "profile_1": {
        "mode": "smooth_wave",
        "palette": "Cyberpunk",
        "speed": 4,
        "brightness": 4,
        "smoothness": 55,
    },
    "profile_2": {
        "mode": "ripple_type",
        "palette": "Rainbow",
        "speed": 4,
        "brightness": 4,
        "smoothness": 0,
    },
    "profile_3": {
        "mode": "aurora_rain",
        "palette": "Vaporwave",
        "speed": 2,
        "brightness": 4,
        "smoothness": 75,
    },
    "profile_4": {
        "mode": "screen_ambilight",
        "palette": "Cyberpunk",
        "speed": 3,
        "brightness": 4,
        "smoothness": 60,
    },
}

DEFAULT_CONFIG: dict[str, Any] = {
    "config_version": CURRENT_CONFIG_VERSION,
    "active_profile": "profile_1",   # "profile_1".."profile_4" | "off"
    "last_active_profile": "profile_1",
    "active_mode": "ripple_type",    # Mode ID or "off" (persists Off state across restarts!)
    "last_active_mode": "ripple_type",
    "favorite_modes": ["smooth_wave", "ripple_type"],
    "profiles": deepcopy(DEFAULT_PROFILES),
    "fps": 60,                       # Hardware refresh rate (15 | 30 | 45 | 60 FPS), default 60
    "brightness": 4,                 # Discrete scale 1..4 (25%, 50%, 75%, 100%), default 4
    "speed": 4,                      # Discrete scale 1..4 (default 4 = max speed)
    "smoothness": 55,                # 0..100 exponential lerp smoothing
    "palette": "Cyberpunk",          # Rainbow | Cyberpunk | Vaporwave | Pastel
    "start_with_windows": False,     # Synced with HKCU\...\Run (--minimized)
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
    "wave_direction": "right",       # "right" | "left"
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


LEGACY_MODE_FALLBACKS: dict[str, str] = {
    "reactive_typing": "ripple_type",
    "audio_visualizer": "breathing_glow",
    "audio visualizer": "breathing_glow",
}


def _sanitize_mode_id(mode_id: Any, fallback: str = "breathing_glow") -> tuple[str, bool]:
    """Map removed/legacy mode IDs cleanly to supported replacements."""
    raw = str(mode_id or "").strip()
    mapped = LEGACY_MODE_FALLBACKS.get(raw.lower())
    if mapped is not None:
        return mapped, True
    if not raw:
        return fallback, True
    return raw, False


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

                for key in ("active_mode", "last_active_mode"):
                    clean_id, changed = _sanitize_mode_id(self._data.get(key), fallback="smooth_wave")
                    if changed:
                        self._data[key] = clean_id
                        migrated = True

                # Ensure all 4 profiles exist cleanly without overwriting user customizations
                profiles = self._data.get("profiles")
                if not isinstance(profiles, dict):
                    profiles = {}
                    migrated = True
                merged_profiles: dict[str, dict[str, Any]] = {}
                for pid, defaults in DEFAULT_PROFILES.items():
                    entry = deepcopy(defaults)
                    if isinstance(profiles.get(pid), dict):
                        entry.update(profiles[pid])
                    clean_pmode, p_changed = _sanitize_mode_id(entry.get("mode"), fallback=defaults["mode"])
                    if p_changed:
                        entry["mode"] = clean_pmode
                        migrated = True
                    entry["brightness"] = max(1, min(4, int(entry.get("brightness", 4))))
                    entry["speed"] = max(1, min(4, int(entry.get("speed", 4))))
                    entry["smoothness"] = max(0, min(100, int(entry.get("smoothness", 55))))
                    merged_profiles[pid] = entry
                self._data["profiles"] = merged_profiles

                # Migrate pre-v2 (0..100 sliders) or v2 -> v3 (seed profile_1 from current mode)
                ver = int(self._data.get("config_version", 1))
                if ver < 2:
                    self._data["brightness"] = 4
                    self._data["speed"] = 4
                    self._data["reactive_base_glow"] = False
                    migrated = True
                if ver < CURRENT_CONFIG_VERSION:
                    cur_mode = str(self._data.get("last_active_mode") or self._data.get("active_mode") or "ripple_type")
                    if cur_mode != "off":
                        self._data["profiles"]["profile_1"]["mode"] = cur_mode
                        self._data["profiles"]["profile_1"]["palette"] = str(self._data.get("palette", "Cyberpunk"))
                        self._data["profiles"]["profile_1"]["speed"] = max(1, min(4, int(self._data.get("speed", 4))))
                        self._data["profiles"]["profile_1"]["brightness"] = max(1, min(4, int(self._data.get("brightness", 4))))
                        self._data["profiles"]["profile_1"]["smoothness"] = max(0, min(100, int(self._data.get("smoothness", 55))))
                    if str(self._data.get("active_mode", "")).lower() == "off":
                        self._data["active_profile"] = "off"
                    else:
                        self._data["active_profile"] = "profile_1"
                    self._data["config_version"] = CURRENT_CONFIG_VERSION
                    migrated = True

                # Sanitize numeric bounds & favorites list
                self._data["brightness"] = max(1, min(4, int(self._data.get("brightness", 4))))
                self._data["speed"] = max(1, min(4, int(self._data.get("speed", 4))))
                self._data["smoothness"] = max(0, min(100, int(self._data.get("smoothness", 55))))
                self._data["fps"] = max(10, min(60, int(self._data.get("fps", 60))))
                self._data["start_with_windows"] = bool(self._data.get("start_with_windows", False))

                favs = self._data.get("favorite_modes")
                if not isinstance(favs, list):
                    self._data["favorite_modes"] = list(DEFAULT_CONFIG["favorite_modes"])
                else:
                    cleaned_favs: list[str] = []
                    for item in favs:
                        clean_id, f_changed = _sanitize_mode_id(item)
                        if f_changed:
                            migrated = True
                        if clean_id not in cleaned_favs:
                            cleaned_favs.append(clean_id)
                    self._data["favorite_modes"] = cleaned_favs

                if migrated:
                    self.save()
        except Exception as exc:
            logger.warning("Failed to load config (%s), using defaults.", exc)
        return self._data

    def get_profile(self, profile_id: str) -> dict[str, Any]:
        profiles = self._data.get("profiles", {})
        if isinstance(profiles, dict) and isinstance(profiles.get(profile_id), dict):
            return deepcopy(profiles[profile_id])
        return deepcopy(DEFAULT_PROFILES.get(profile_id, DEFAULT_PROFILES["profile_1"]))

    def update_profile(self, profile_id: str, updates: dict[str, Any], autosave: bool = True) -> None:
        if profile_id not in DEFAULT_PROFILES:
            return
        profiles = self._data.setdefault("profiles", deepcopy(DEFAULT_PROFILES))
        prof = profiles.setdefault(profile_id, deepcopy(DEFAULT_PROFILES[profile_id]))
        prof.update(updates)
        if autosave:
            self.save()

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
