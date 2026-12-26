"""Persistent JSON configuration storage with Profiles 1-4, Favorites, and clean migration."""

from __future__ import annotations

import json
import logging
import shutil
import tempfile
import threading
from copy import deepcopy
from pathlib import Path
from typing import Any

from core.palettes import PALETTES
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
    "start_with_windows": False,     # Synced with Task Scheduler ONLOGON / HKCU\...\Run (--minimized)
    "show_tray_icon": False,         # Optional Windows System Tray icon (default: full silent background)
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
    # Per-mode custom accent overrides (1 single color + Palette vs Accent toggle)
    "accent_use_palette": {
        "pulse_scanner": True,
        "breathing_glow": True,
        "heartbeat": True,
        "matrix_pulse": False,
        "dual_clash": True,
        "step_ladder": True,
        "audio_visualizer": True,
    },
    "accent_colors": {
        "pulse_scanner": [0, 230, 255],
        "breathing_glow": [37, 99, 235],
        "heartbeat": [255, 35, 95],
        "matrix_pulse": [0, 255, 85],
        "dual_clash": [0, 210, 255],
        "step_ladder": [0, 212, 255],
        "audio_visualizer": [0, 230, 255],
    },
    "dual_clash_right_color": [255, 40, 180],
    "dual_clash_sync_both": False,
    # Music Visualizer style: "center_out" | "left_right"
    "audio_style": "center_out",
    "audio_zone_colors": [
        [0, 212, 255],
        [0, 150, 255],
        [130, 80, 255],
        [255, 40, 180],
    ],
    "audio_sync_all": False,
    "step_ladder_zone_colors": [
        [0, 212, 255],
        [0, 150, 255],
        [130, 80, 255],
        [255, 40, 180],
    ],
    "step_ladder_sync_all": False,
}


LEGACY_MODE_FALLBACKS: dict[str, str] = {
    "reactive_typing": "ripple_type",
    "audio visualizer": "audio_visualizer",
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


def _safe_int(value: Any, default: int, low: int, high: int) -> tuple[int, bool]:
    """Coerce numeric value safely into [low, high] without throwing on corrupt types."""
    if isinstance(value, bool):
        return default, True
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        return default, True
    clamped = max(low, min(high, parsed))
    return clamped, (clamped != value)


def _safe_rgb(value: Any, default: list[int]) -> tuple[list[int], bool]:
    """Validate a 3-channel RGB list/tuple safely."""
    if not isinstance(value, (list, tuple)) or len(value) != 3:
        return list(default), True
    out: list[int] = []
    changed = False
    for idx, ch in enumerate(value):
        coerced, ch_changed = _safe_int(ch, default[idx], 0, 255)
        out.append(coerced)
        if ch_changed:
            changed = True
    return out, changed


def _safe_static_colors(value: Any, default: list[list[int]]) -> tuple[list[list[int]], bool]:
    """Validate 4-zone static RGB color list without losing valid entries."""
    if not isinstance(value, (list, tuple)) or len(value) != 4:
        return deepcopy(default), True
    out: list[list[int]] = []
    changed = False
    for idx, zone in enumerate(value):
        rgb, z_changed = _safe_rgb(zone, default[idx])
        out.append(rgb)
        if z_changed:
            changed = True
    return out, changed


def _safe_palette(value: Any, default: str = "Cyberpunk") -> tuple[str, bool]:
    """Ensure palette name exists in PALETTES."""
    if isinstance(value, str) and value in PALETTES:
        return value, False
    return default, True


class ConfigManager:
    """Loads and saves application settings to %APPDATA%/LOQ-RGB-Controller/config.json."""

    def __init__(self, config_path: Path | None = None) -> None:
        self._path = Path(config_path) if config_path is not None else get_config_file()
        self._data: dict[str, Any] = deepcopy(DEFAULT_CONFIG)
        self._load_error: str | None = None
        self._lock = threading.RLock()
        self.load()

    @property
    def path(self) -> Path:
        return self._path

    @property
    def load_error(self) -> str | None:
        return self._load_error

    def _backup_corrupt_file(self) -> Path | None:
        """Preserve unreadable/corrupt config.json so user data is never silently destroyed."""
        if not self._path.exists():
            return None
        backup = self._path.with_name(f"{self._path.name}.corrupt.bak")
        try:
            shutil.copy2(self._path, backup)
            logger.warning("Backed up corrupted config file to %s", backup)
            return backup
        except OSError as exc:
            logger.error("Failed to back up corrupted config file %s: %s", self._path, exc)
            return None

    def load(self) -> dict[str, Any]:
        self._load_error = None
        if not self._path.exists():
            return self._data
        try:
            with self._path.open("r", encoding="utf-8") as fh:
                loaded = json.load(fh)
        except Exception as exc:
            self._load_error = f"Failed to parse config JSON: {exc}"
            logger.error("Failed to load config '%s' (%s); preserving backup and using defaults.", self._path, exc)
            self._backup_corrupt_file()
            self._data = deepcopy(DEFAULT_CONFIG)
            return self._data

        if not isinstance(loaded, dict):
            self._load_error = f"Config root must be a JSON object, got {type(loaded).__name__}"
            logger.error("%s; preserving backup and using defaults.", self._load_error)
            self._backup_corrupt_file()
            self._data = deepcopy(DEFAULT_CONFIG)
            return self._data

        self._data = deepcopy(DEFAULT_CONFIG)
        self._data.update(loaded)
        migrated = False

        # Sanitize mode IDs (preserve explicit "off" on active_mode)
        raw_active = str(self._data.get("active_mode") or "").strip()
        if raw_active.lower() == "off":
            if self._data.get("active_mode") != "off":
                self._data["active_mode"] = "off"
                migrated = True
        else:
            clean_active, a_changed = _sanitize_mode_id(raw_active, fallback="smooth_wave")
            if a_changed:
                self._data["active_mode"] = clean_active
                migrated = True

        clean_last, l_changed = _sanitize_mode_id(self._data.get("last_active_mode"), fallback="smooth_wave")
        if clean_last.lower() == "off":
            clean_last = "smooth_wave"
            l_changed = True
        if l_changed:
            self._data["last_active_mode"] = clean_last
            migrated = True

        # Sanitize top-level palette & numeric bounds safely per field
        pal, pal_changed = _safe_palette(self._data.get("palette"), DEFAULT_CONFIG["palette"])
        if pal_changed:
            self._data["palette"] = pal
            migrated = True

        for key, low, high in (
            ("brightness", 1, 4),
            ("speed", 1, 4),
            ("smoothness", 0, 100),
            ("fps", 10, 60),
            ("ambilight_boost", 100, 180),
        ):
            val, changed = _safe_int(self._data.get(key), int(DEFAULT_CONFIG[key]), low, high)
            if changed:
                self._data[key] = val
                migrated = True

        for bkey in ("start_with_windows", "show_tray_icon", "turn_off_on_exit", "static_sync_all", "reactive_base_glow", "reactive_use_palette", "dual_clash_sync_both", "audio_sync_all", "step_ladder_sync_all"):
            raw_b = self._data.get(bkey)
            if not isinstance(raw_b, bool):
                if isinstance(raw_b, str):
                    self._data[bkey] = raw_b.strip().lower() in ("true", "1", "yes", "on")
                else:
                    self._data[bkey] = bool(DEFAULT_CONFIG[bkey]) if raw_b is None else bool(raw_b)
                migrated = True

        static_colors, sc_changed = _safe_static_colors(self._data.get("static_colors"), DEFAULT_CONFIG["static_colors"])
        if sc_changed:
            self._data["static_colors"] = static_colors
            migrated = True

        reactive_color, rc_changed = _safe_rgb(self._data.get("reactive_color"), DEFAULT_CONFIG["reactive_color"])
        if rc_changed:
            self._data["reactive_color"] = reactive_color
            migrated = True

        # Sanitize per-mode accent toggle/color dictionaries
        default_aup = DEFAULT_CONFIG["accent_use_palette"]
        raw_aup = self._data.get("accent_use_palette")
        clean_aup = dict(default_aup)
        if isinstance(raw_aup, dict):
            for mid, dval in default_aup.items():
                if mid in raw_aup:
                    if isinstance(raw_aup[mid], bool):
                        clean_aup[mid] = raw_aup[mid]
                    else:
                        migrated = True
        elif raw_aup is not None:
            migrated = True
        if clean_aup != raw_aup:
            self._data["accent_use_palette"] = clean_aup
            migrated = True

        default_ac = DEFAULT_CONFIG["accent_colors"]
        raw_ac = self._data.get("accent_colors")
        clean_ac = {mid: list(rgb) for mid, rgb in default_ac.items()}
        if isinstance(raw_ac, dict):
            for mid, drgb in default_ac.items():
                if mid in raw_ac:
                    rgb, c_changed = _safe_rgb(raw_ac[mid], drgb)
                    clean_ac[mid] = rgb
                    if c_changed:
                        migrated = True
        elif raw_ac is not None:
            migrated = True
        if clean_ac != raw_ac:
            self._data["accent_colors"] = clean_ac
            migrated = True

        dc_right, dc_changed = _safe_rgb(
            self._data.get("dual_clash_right_color"),
            DEFAULT_CONFIG["dual_clash_right_color"],
        )
        if dc_changed:
            self._data["dual_clash_right_color"] = dc_right
            migrated = True

        audio_zones, az_changed = _safe_static_colors(
            self._data.get("audio_zone_colors"),
            DEFAULT_CONFIG["audio_zone_colors"],
        )
        if az_changed:
            self._data["audio_zone_colors"] = audio_zones
            migrated = True

        sl_zones, sl_changed = _safe_static_colors(
            self._data.get("step_ladder_zone_colors"),
            DEFAULT_CONFIG["step_ladder_zone_colors"],
        )
        if sl_changed:
            self._data["step_ladder_zone_colors"] = sl_zones
            migrated = True

        # Ensure all 4 profiles exist cleanly without overwriting valid user customizations
        profiles = self._data.get("profiles")
        if not isinstance(profiles, dict):
            profiles = {}
            migrated = True
        merged_profiles: dict[str, dict[str, Any]] = {}
        for pid, defaults in DEFAULT_PROFILES.items():
            entry = deepcopy(defaults)
            raw_entry = profiles.get(pid)
            if isinstance(raw_entry, dict):
                entry.update(raw_entry)
            elif raw_entry is not None:
                migrated = True

            clean_pmode, p_changed = _sanitize_mode_id(entry.get("mode"), fallback=defaults["mode"])
            if clean_pmode.lower() == "off":
                clean_pmode = defaults["mode"]
                p_changed = True
            if p_changed:
                entry["mode"] = clean_pmode
                migrated = True

            ppal, ppal_changed = _safe_palette(entry.get("palette"), defaults["palette"])
            if ppal_changed:
                entry["palette"] = ppal
                migrated = True

            for pkey, low, high in (("brightness", 1, 4), ("speed", 1, 4), ("smoothness", 0, 100)):
                pval, pv_changed = _safe_int(entry.get(pkey), int(defaults[pkey]), low, high)
                if pv_changed:
                    entry[pkey] = pval
                    migrated = True

            merged_profiles[pid] = entry
        self._data["profiles"] = merged_profiles

        # Migrate pre-v2 (0..100 sliders) or v2 -> v3 (seed profile_1 from current mode)
        ver, ver_changed = _safe_int(self._data.get("config_version", 1), 1, 0, CURRENT_CONFIG_VERSION)
        if ver_changed:
            migrated = True
        if ver < 2:
            self._data["brightness"] = 4
            self._data["speed"] = 4
            self._data["reactive_base_glow"] = False
            migrated = True
        if ver < CURRENT_CONFIG_VERSION:
            cur_mode = str(self._data.get("last_active_mode") or self._data.get("active_mode") or "ripple_type")
            if cur_mode.lower() != "off":
                self._data["profiles"]["profile_1"]["mode"] = cur_mode
                self._data["profiles"]["profile_1"]["palette"] = self._data["palette"]
                self._data["profiles"]["profile_1"]["speed"] = self._data["speed"]
                self._data["profiles"]["profile_1"]["brightness"] = self._data["brightness"]
                self._data["profiles"]["profile_1"]["smoothness"] = self._data["smoothness"]
            if str(self._data.get("active_mode", "")).lower() == "off":
                self._data["active_profile"] = "off"
            else:
                self._data["active_profile"] = "profile_1"
            self._data["config_version"] = CURRENT_CONFIG_VERSION
            migrated = True

        if self._data.get("active_profile") not in (*DEFAULT_PROFILES.keys(), "off"):
            self._data["active_profile"] = "profile_1"
            migrated = True
        if self._data.get("last_active_profile") not in DEFAULT_PROFILES:
            self._data["last_active_profile"] = "profile_1"
            migrated = True

        favs = self._data.get("favorite_modes")
        if not isinstance(favs, list):
            self._data["favorite_modes"] = list(DEFAULT_CONFIG["favorite_modes"])
            migrated = True
        else:
            cleaned_favs: list[str] = []
            for item in favs:
                if not isinstance(item, str) or not item.strip():
                    migrated = True
                    continue
                clean_id, f_changed = _sanitize_mode_id(item)
                if clean_id.lower() == "off":
                    migrated = True
                    continue
                if f_changed:
                    migrated = True
                if clean_id not in cleaned_favs:
                    cleaned_favs.append(clean_id)
                else:
                    migrated = True
            self._data["favorite_modes"] = cleaned_favs

        if migrated:
            self.save()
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
        with self._lock:
            tmp_path: Path | None = None
            try:
                self._path.parent.mkdir(parents=True, exist_ok=True)
                with tempfile.NamedTemporaryFile(
                    mode="w",
                    encoding="utf-8",
                    dir=self._path.parent,
                    prefix=f".{self._path.stem}.",
                    suffix=".tmp",
                    delete=False,
                ) as fh:
                    tmp_path = Path(fh.name)
                    json.dump(self._data, fh, indent=2)
                tmp_path.replace(self._path)
            except Exception as exc:
                logger.warning("Failed to save config: %s", exc)
                if tmp_path is not None:
                    try:
                        tmp_path.unlink(missing_ok=True)
                    except OSError:
                        pass

    def get(self, key: str, default: Any = None) -> Any:
        with self._lock:
            return self._data.get(key, default)

    def set(self, key: str, value: Any, autosave: bool = False) -> None:
        with self._lock:
            self._data[key] = value
            if autosave:
                self.save()

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            return deepcopy(self._data)
