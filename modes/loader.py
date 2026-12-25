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

import ast
import hashlib
import importlib.util
import inspect
import logging
import sys
import types
from pathlib import Path
from typing import Sequence

from core.paths import get_modes_search_dirs
from modes.base import BaseMode

logger = logging.getLogger(__name__)

SKIP_FILENAMES = {"__init__.py", "base.py", "loader.py"}
RESERVED_MODE_IDS = {"off"}
_BLOCKED_PLUGIN_MODULES = frozenset({
    "os", "subprocess", "socket", "shutil", "ctypes", "sys",
    "urllib", "http", "ftplib", "ssl", "winreg", "importlib",
    "builtins", "pathlib", "tempfile", "pickle", "marshal",
})
_BLOCKED_PLUGIN_CALLS = frozenset({
    "eval", "exec", "__import__", "open", "compile",
    "getattr", "setattr", "delattr", "globals", "locals",
})


def _audit_external_plugin_ast(py_file: Path) -> str | None:
    """
    Lightweight AST guard for external plugins (defense-in-depth, not a full sandbox).
    Blocks obvious high-risk imports/calls before importlib executes the file.
    """
    try:
        source = py_file.read_text(encoding="utf-8")
        tree = ast.parse(source, filename=str(py_file))
    except SyntaxError as exc:
        return f"SyntaxError: {exc}"
    except OSError as exc:
        return f"OSError: {exc}"

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                root = alias.name.split(".", 1)[0]
                if root in _BLOCKED_PLUGIN_MODULES:
                    return f"Blocked import '{root}' in external plugin"
        elif isinstance(node, ast.ImportFrom) and node.module:
            root = node.module.split(".", 1)[0]
            if root in _BLOCKED_PLUGIN_MODULES:
                return f"Blocked import 'from {root}' in external plugin"
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            if node.func.id in _BLOCKED_PLUGIN_CALLS:
                return f"Blocked call '{node.func.id}()' in external plugin"
    return None


def _extract_mode_classes(module: types.ModuleType) -> list[type[BaseMode]]:
    """Return concrete BaseMode subclasses defined in `module`."""
    found: list[type[BaseMode]] = []
    for _, obj in inspect.getmembers(module, inspect.isclass):
        # On Python 3.10, GenericAlias (e.g. `tuple[int, int, int]`) passes inspect.isclass()
        # but raises TypeError in issubclass().
        if isinstance(obj, types.GenericAlias):
            continue
        try:
            is_mode = issubclass(obj, BaseMode)
        except TypeError:
            continue
        if (
            is_mode
            and obj is not BaseMode
            and not inspect.isabstract(obj)
            and obj.__module__ == module.__name__
        ):
            found.append(obj)
    return found


def _load_module_from_file(py_file: Path, errors: list[str] | None = None) -> types.ModuleType | None:
    """Safely import a standalone Python plugin file from disk with unique module name."""
    violation = _audit_external_plugin_ast(py_file)
    if violation is not None:
        msg = f"Failed to load plugin '{py_file}': {violation}"
        logger.error(msg)
        if errors is not None:
            errors.append(msg)
        return None

    path_hash = hashlib.sha1(str(py_file.resolve()).encode("utf-8", errors="replace")).hexdigest()[:10]
    mod_name = f"loq_plugin_{py_file.stem}_{path_hash}"
    try:
        spec = importlib.util.spec_from_file_location(mod_name, str(py_file))
        if spec is None or spec.loader is None:
            msg = f"Cannot build import spec for plugin: {py_file}"
            logger.warning(msg)
            if errors is not None:
                errors.append(msg)
            return None
        module = importlib.util.module_from_spec(spec)
        sys.modules[mod_name] = module
        try:
            spec.loader.exec_module(module)
        except Exception:
            sys.modules.pop(mod_name, None)
            raise
        return module
    except Exception as exc:
        msg = f"Failed to load plugin '{py_file}': {type(exc).__name__}: {exc}"
        logger.error(msg)
        if errors is not None:
            errors.append(msg)
        return None


def discover_modes(
    search_dirs: Sequence[Path] | None = None,
    errors: list[str] | None = None,
) -> list[BaseMode]:
    """
    Discover, instantiate, deduplicate, and sort all available RGB mode plugins.
    Broken, reserved, or duplicate external plugins are logged clearly and skipped
    without crashing the application.
    """
    from modes import BUILTIN_MODE_MODULES

    discovered_classes: dict[str, tuple[type[BaseMode], str]] = {}
    builtin_stems: set[str] = set()

    # 1. Load built-in compiled modes (guaranteed to work in PyInstaller frozen builds)
    for mod in BUILTIN_MODE_MODULES:
        stem = mod.__name__.rsplit(".", 1)[-1]
        builtin_stems.add(stem)
        for cls in _extract_mode_classes(mod):
            mode_id = (cls.mode_id or cls.__name__.lower()).strip()
            discovered_classes[mode_id] = (cls, f"built-in:{mod.__name__}")

    # 2. Dynamically scan `modes/` (dev or bundled via --add-data) and external `plugins/`
    dirs_to_scan = list(search_dirs) if search_dirs is not None else get_modes_search_dirs()
    for search_dir in dirs_to_scan:
        if not search_dir.is_dir():
            continue
        is_builtin_modes_dir = search_dir.name == "modes"
        for py_file in sorted(search_dir.glob("*.py")):
            if py_file.name in SKIP_FILENAMES or py_file.name.startswith("_"):
                continue
            # Avoid double-importing built-in modules already loaded via package imports
            if is_builtin_modes_dir and py_file.stem in builtin_stems:
                continue

            ext_mod = _load_module_from_file(py_file, errors=errors)
            if ext_mod is None:
                continue

            extracted = _extract_mode_classes(ext_mod)
            if not extracted:
                msg = f"Plugin '{py_file}' defines no concrete BaseMode subclass; skipped."
                logger.warning(msg)
                if errors is not None:
                    errors.append(msg)
                continue

            for cls in extracted:
                mode_id = (cls.mode_id or cls.__name__.lower()).strip()
                if not mode_id or mode_id.lower() in RESERVED_MODE_IDS:
                    msg = f"Skipping plugin '{py_file}' with invalid/reserved mode_id '{mode_id}'."
                    logger.warning(msg)
                    if errors is not None:
                        errors.append(msg)
                    continue
                if mode_id in discovered_classes:
                    existing_src = discovered_classes[mode_id][1]
                    msg = (
                        f"Skipping duplicate plugin mode_id '{mode_id}' from '{py_file}' "
                        f"(already registered by {existing_src})."
                    )
                    logger.warning(msg)
                    if errors is not None:
                        errors.append(msg)
                    continue
                discovered_classes[mode_id] = (cls, str(py_file))
                logger.info("Loaded dynamic mode plugin '%s' from %s", mode_id, py_file)

    instances: list[BaseMode] = []
    for mode_id, (cls, source) in discovered_classes.items():
        try:
            inst = cls()
            if not inst.mode_id or not inst.mode_id.strip():
                inst.mode_id = mode_id
            instances.append(inst)
        except Exception as exc:
            msg = f"Failed to instantiate mode '{mode_id}' ({source}): {type(exc).__name__}: {exc}"
            logger.error(msg)
            if errors is not None:
                errors.append(msg)

    instances.sort(key=lambda m: (m.sort_order, m.name.lower()))
    return instances
