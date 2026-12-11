"""
Hybrid plugin discovery loader for `modes/` and external user plugins.

Designed to work identically in:
1. Development mode (`python main.py`) — auto-discovers any new `.py` file dropped in `modes/`.
2. PyInstaller frozen builds (`--onefile` / `--onedir` via `sys._MEIPASS`):
   - Always loads built-in modes compiled into the bundle.
   - Also scans `sys._MEIPASS/modes`, `<exe_dir>/modes`, and `<exe_dir>/plugins`
     for any additional third-party `.py` plugins at runtime.
"""

from __future__ import annotations

import importlib.util
import inspect
import logging
import types
from pathlib import Path

from core.paths import get_modes_search_dirs
from modes.base import BaseMode

logger = logging.getLogger(__name__)

SKIP_FILENAMES = {"__init__.py", "base.py", "loader.py"}


def _extract_mode_classes(module: types.ModuleType) -> list[type[BaseMode]]:
    """Return concrete BaseMode subclasses defined in `module`."""
    found: list[type[BaseMode]] = []
    for _, obj in inspect.getmembers(module, inspect.isclass):
        if (
            issubclass(obj, BaseMode)
            and obj is not BaseMode
            and not inspect.isabstract(obj)
            and obj.__module__ == module.__name__
        ):
            found.append(obj)
    return found


def _load_module_from_file(py_file: Path) -> types.ModuleType | None:
    """Safely import a standalone Python plugin file from disk."""
    mod_name = f"loq_plugin_{py_file.stem}"
    try:
        spec = importlib.util.spec_from_file_location(mod_name, str(py_file))
        if spec is None or spec.loader is None:
            logger.warning("Cannot build import spec for plugin: %s", py_file)
            return None
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module
    except Exception as exc:
        logger.error("Failed to load plugin '%s': %s", py_file, exc)
        return None


def discover_modes() -> list[BaseMode]:
    """
    Discover, instantiate, deduplicate, and sort all available RGB mode plugins.
    """
    from modes import BUILTIN_MODE_MODULES

    discovered_classes: dict[str, type[BaseMode]] = {}
    builtin_stems: set[str] = set()

    # 1. Load built-in compiled modes (guaranteed to work in PyInstaller frozen builds)
    for mod in BUILTIN_MODE_MODULES:
        stem = mod.__name__.rsplit(".", 1)[-1]
        builtin_stems.add(stem)
        for cls in _extract_mode_classes(mod):
            mode_id = cls.mode_id or cls.__name__.lower()
            discovered_classes[mode_id] = cls

    # 2. Dynamically scan `modes/` (dev or bundled via --add-data) and external `plugins/`
    for search_dir in get_modes_search_dirs():
        is_builtin_modes_dir = search_dir.name == "modes"
        for py_file in sorted(search_dir.glob("*.py")):
            if py_file.name in SKIP_FILENAMES or py_file.name.startswith("_"):
                continue
            # Avoid double-importing built-in modules already loaded via package imports
            if is_builtin_modes_dir and py_file.stem in builtin_stems:
                continue

            ext_mod = _load_module_from_file(py_file)
            if ext_mod is None:
                continue

            for cls in _extract_mode_classes(ext_mod):
                mode_id = cls.mode_id or cls.__name__.lower()
                if mode_id in discovered_classes:
                    logger.info(
                        "Skipping duplicate plugin mode_id '%s' from %s.",
                        mode_id,
                        py_file,
                    )
                    continue
                discovered_classes[mode_id] = cls
                logger.info("Loaded dynamic mode plugin '%s' from %s", mode_id, py_file)

    instances: list[BaseMode] = []
    for mode_id, cls in discovered_classes.items():
        try:
            inst = cls()
            if not inst.mode_id:
                inst.mode_id = mode_id
            instances.append(inst)
        except Exception as exc:
            logger.error("Failed to instantiate mode '%s': %s", mode_id, exc)

    instances.sort(key=lambda m: (m.sort_order, m.name.lower()))
    return instances
