"""
Lightweight non-blocking GitHub Releases update checker for LOQ RGB Controller.

Uses only Python's standard library (`urllib.request`, `json`, `threading`) so zero
extra dependencies are required. Silently returns `None` when offline, timed out,
or already up to date.
"""

from __future__ import annotations

import json
import logging
import re
import threading
import time
from dataclasses import dataclass
from typing import Any, Callable
from urllib.request import Request, urlopen

logger = logging.getLogger(__name__)

DEFAULT_REPO = "RamliFarijiZamhuri/LOQ-RGB-Controller"
_SEMVER_RE = re.compile(r"^\s*v?(\d+)\.(\d+)\.(\d+)(?:[-+].*)?$")


@dataclass(frozen=True)
class UpdateInfo:
    version: str
    release_url: str
    notes: str = ""


def parse_semver(tag: str) -> tuple[int, int, int] | None:
    """Parse a release tag like 'v1.3.0' or '1.10.2' into a (major, minor, patch) tuple."""
    if not isinstance(tag, str):
        return None
    m = _SEMVER_RE.match(tag)
    if not m:
        return None
    return int(m.group(1)), int(m.group(2)), int(m.group(3))


def is_newer_version(current: str, latest: str) -> bool:
    """Return True strictly when `latest` has a higher semantic version than `current`."""
    cur_v = parse_semver(current)
    lat_v = parse_semver(latest)
    if cur_v is None or lat_v is None:
        return False
    return lat_v > cur_v


def check_latest_release(
    current_version: str,
    repo: str = DEFAULT_REPO,
    timeout: float = 4.0,
    opener: Callable[..., Any] | None = None,
) -> UpdateInfo | None:
    """Query GitHub Releases API for the latest non-draft, non-prerelease version."""
    url = f"https://api.github.com/repos/{repo}/releases/latest"
    req = Request(
        url,
        headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": f"LOQ-RGB-Controller/{current_version}",
        },
    )
    open_fn = opener or urlopen
    try:
        with open_fn(req, timeout=timeout) as resp:
            raw = resp.read()
        data = json.loads(raw.decode("utf-8"))
    except Exception as exc:
        logger.debug("Update check skipped/offline: %s", exc)
        return None

    if not isinstance(data, dict):
        return None
    if data.get("draft") or data.get("prerelease"):
        return None

    tag = str(data.get("tag_name") or "").strip()
    html_url = str(data.get("html_url") or "").strip()
    if not html_url.startswith("https://github.com/"):
        return None
    if not is_newer_version(current_version, tag):
        return None

    notes = str(data.get("body") or "").strip()
    return UpdateInfo(version=tag, release_url=html_url, notes=notes)


def check_for_updates_async(
    current_version: str,
    on_update: Callable[[UpdateInfo], None],
    repo: str = DEFAULT_REPO,
    delay_sec: float = 2.5,
    timeout: float = 4.0,
) -> threading.Thread:
    """Run `check_latest_release` on a background daemon thread after `delay_sec`."""
    def _worker() -> None:
        if delay_sec > 0.0:
            time.sleep(delay_sec)
        info = check_latest_release(current_version, repo=repo, timeout=timeout)
        if info is not None:
            try:
                on_update(info)
            except Exception as exc:
                logger.debug("Update callback error: %s", exc)

    t = threading.Thread(target=_worker, name="LOQ-UpdateCheck", daemon=True)
    t.start()
    return t
