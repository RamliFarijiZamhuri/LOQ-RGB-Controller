"""
Lightweight non-blocking GitHub Releases auto-updater for LOQ RGB Controller.

Uses only Python's standard library (`urllib.request`, `hashlib`, `hmac`, `json`,
`subprocess`, `threading`) so zero extra dependencies are required.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import logging
import os
import re
import subprocess
import sys
import tempfile
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable
from urllib.request import HTTPRedirectHandler, Request, build_opener

from core.paths import is_frozen

logger = logging.getLogger(__name__)

DEFAULT_REPO = "RamliFarijiZamhuri/LOQ-RGB-Controller"
_SEMVER_RE = re.compile(r"^\s*v?(\d+)\.(\d+)\.(\d+)(?:[-+].*)?$")
_SHA256_LINE_RE = re.compile(r"^\s*([0-9a-fA-F]{64})\s+\*?(.+?)\s*$")
_ALLOWED_DOWNLOAD_PREFIXES = (
    "https://github.com/",
    "https://objects.githubusercontent.com/",
    "https://release-assets.githubusercontent.com/",
)
_CHUNK_SIZE = 64 * 1024
_MAX_CHECKSUMS_BYTES = 64 * 1024
_MAX_INSTALLER_BYTES = 150 * 1024 * 1024


class _TrustedRedirectHandler(HTTPRedirectHandler):
    """Reject HTTP redirects leaving the trusted GitHub HTTPS origins."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not _is_trusted_download_url(newurl):
            raise RuntimeError(f"Blocked untrusted update redirect: {newurl}")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


_SAFE_OPENER = build_opener(_TrustedRedirectHandler())


def _safe_urlopen(req: Request, timeout: float = 30.0):
    return _SAFE_OPENER.open(req, timeout=timeout)


@dataclass(frozen=True)
class UpdateInfo:
    version: str
    release_url: str
    notes: str = ""
    installer_url: str = ""
    installer_name: str = ""
    checksums_url: str = ""


def parse_semver(tag: str) -> tuple[int, int, int] | None:
    """Parse a release tag like 'v1.4.0' or '1.10.2' into a (major, minor, patch) tuple."""
    if not isinstance(tag, str):
        return None
    m = _SEMVER_RE.match(tag)
    if not m:
        return None
    return int(m.group(1)), int(m.group(2)), int(m.group(3))


def is_newer_version(current: str, latest: str) -> bool:
    """Return True strictly when `latest` is newer than `current` (stable > same pre-release)."""
    cur_v = parse_semver(current)
    lat_v = parse_semver(latest)
    if cur_v is None or lat_v is None:
        return False
    if lat_v != cur_v:
        return lat_v > cur_v
    return ("-" in current.strip()) and ("-" not in latest.strip())


def _is_trusted_download_url(url: str) -> bool:
    return isinstance(url, str) and url.startswith(_ALLOWED_DOWNLOAD_PREFIXES)


def is_installed_via_setup(executable: str | Path | None = None, frozen: bool | None = None) -> bool:
    """True only when running from an Inno Setup install directory containing unins000.exe."""
    if not (is_frozen() if frozen is None else frozen):
        return False
    exe_dir = Path(executable or sys.executable).resolve().parent
    return (exe_dir / "unins000.exe").is_file()


def parse_sha256sums(text: str, filename: str) -> str | None:
    """Extract the expected 64-hex SHA-256 digest for `filename` from SHA256SUMS.txt."""
    target = Path(filename).name.lower()
    for line in text.splitlines():
        m = _SHA256_LINE_RE.match(line)
        if m and Path(m.group(2).strip()).name.lower() == target:
            return m.group(1).lower()
    return None


def check_latest_release_with_status(
    current_version: str,
    repo: str = DEFAULT_REPO,
    timeout: float = 4.0,
    opener: Callable[..., Any] | None = None,
) -> tuple[UpdateInfo | None, bool]:
    """Return `(UpdateInfo | None, network_ok)` so callers distinguish up-to-date vs offline."""
    url = f"https://api.github.com/repos/{repo}/releases/latest"
    req = Request(
        url,
        headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": f"LOQ-RGB-Controller/{current_version}",
        },
    )
    open_fn = opener or _safe_urlopen
    try:
        with open_fn(req, timeout=timeout) as resp:
            raw = resp.read()
        data = json.loads(raw.decode("utf-8"))
    except Exception as exc:
        logger.debug("Update check skipped/offline: %s", exc)
        return None, False

    if not isinstance(data, dict) or data.get("draft") or data.get("prerelease"):
        return None, True

    tag = str(data.get("tag_name") or "").strip()
    html_url = str(data.get("html_url") or "").strip()
    if not html_url.startswith("https://github.com/"):
        return None, True
    if not is_newer_version(current_version, tag):
        return None, True

    installer_url = ""
    installer_name = ""
    checksums_url = ""
    assets = data.get("assets")
    if isinstance(assets, list):
        for asset in assets:
            if not isinstance(asset, dict):
                continue
            name = str(asset.get("name") or "").strip()
            dl_url = str(asset.get("browser_download_url") or "").strip()
            if not _is_trusted_download_url(dl_url):
                continue
            if name.lower().endswith("-setup.exe"):
                installer_url = dl_url
                installer_name = name
            elif name.upper() == "SHA256SUMS.TXT":
                checksums_url = dl_url

    notes = str(data.get("body") or "").strip()
    return (
        UpdateInfo(
            version=tag,
            release_url=html_url,
            notes=notes,
            installer_url=installer_url,
            installer_name=installer_name,
            checksums_url=checksums_url,
        ),
        True,
    )


def check_latest_release(
    current_version: str,
    repo: str = DEFAULT_REPO,
    timeout: float = 4.0,
    opener: Callable[..., Any] | None = None,
) -> UpdateInfo | None:
    """Query GitHub Releases API for the latest non-draft, non-prerelease version."""
    info, _ok = check_latest_release_with_status(
        current_version, repo=repo, timeout=timeout, opener=opener
    )
    return info


def get_updates_dir() -> Path:
    """Return per-user app-private updates folder (%LOCALAPPDATA%\\LOQ-RGB-Controller\\Updates)."""
    local_app_data = os.environ.get("LOCALAPPDATA")
    if local_app_data:
        return Path(local_app_data) / "LOQ-RGB-Controller" / "Updates"
    return Path(tempfile.gettempdir()) / "LOQ-RGB-Controller" / "Updates"


def download_and_verify_installer(
    info: UpdateInfo,
    on_progress: Callable[[int], None] | None = None,
    dest_dir: Path | None = None,
    timeout: float = 30.0,
    opener: Callable[..., Any] | None = None,
) -> Path:
    """
    Download `Setup.exe` + `SHA256SUMS.txt` into `dest_dir` (default `%LOCALAPPDATA%\\LOQ-RGB-Controller\\Updates`)
    and verify SHA-256. Deletes the downloaded file and raises RuntimeError on any error.
    """
    if not (_is_trusted_download_url(info.installer_url) and _is_trusted_download_url(info.checksums_url)):
        raise RuntimeError("Release is missing trusted installer or SHA256SUMS.txt asset.")
    safe_name = Path(info.installer_name).name
    if not safe_name.lower().endswith("-setup.exe"):
        raise RuntimeError(f"Unexpected installer filename: {info.installer_name!r}")

    open_fn = opener or _safe_urlopen
    headers = {"User-Agent": f"LOQ-RGB-Controller/{info.version}"}

    with open_fn(Request(info.checksums_url, headers=headers), timeout=timeout) as resp:
        raw_sums = resp.read(_MAX_CHECKSUMS_BYTES + 1)
        if len(raw_sums) > _MAX_CHECKSUMS_BYTES:
            raise RuntimeError("SHA256SUMS.txt exceeded maximum allowed size.")
        sums_text = raw_sums.decode("ascii", errors="ignore")
    expected_hash = parse_sha256sums(sums_text, safe_name)
    if not expected_hash:
        raise RuntimeError(f"SHA-256 entry for {safe_name} not found in SHA256SUMS.txt.")

    out_dir = Path(dest_dir) if dest_dir is not None else get_updates_dir()
    out_dir.mkdir(parents=True, exist_ok=True)
    for old_setup in out_dir.glob("*-Setup.exe"):
        try:
            old_setup.unlink(missing_ok=True)
        except OSError:
            pass
    dest_path = out_dir / safe_name

    hasher = hashlib.sha256()
    try:
        with open_fn(Request(info.installer_url, headers=headers), timeout=timeout) as resp:
            total = 0
            hdrs = getattr(resp, "headers", None)
            if hdrs is not None:
                try:
                    total = int(hdrs.get("Content-Length") or 0)
                except (TypeError, ValueError):
                    total = 0
            downloaded = 0
            last_pct = -1
            with dest_path.open("wb") as fh:
                while True:
                    chunk = resp.read(_CHUNK_SIZE)
                    if not chunk:
                        break
                    fh.write(chunk)
                    hasher.update(chunk)
                    downloaded += len(chunk)
                    if downloaded > _MAX_INSTALLER_BYTES:
                        raise RuntimeError("Downloaded installer exceeded maximum allowed size.")
                    if on_progress is not None and total > 0:
                        pct = min(100, int(downloaded * 100 / total))
                        if pct != last_pct:
                            last_pct = pct
                            on_progress(pct)

        actual_hash = hasher.hexdigest().lower()
        if not hmac.compare_digest(actual_hash, expected_hash):
            raise RuntimeError("SHA-256 checksum mismatch — downloaded installer was rejected.")
    except Exception:
        try:
            dest_path.unlink(missing_ok=True)
        except OSError:
            pass
        raise

    if on_progress is not None:
        on_progress(100)
    return dest_path


def launch_silent_installer(installer_path: Path) -> None:
    """Spawn the verified Inno Setup installer detached in silent upgrade mode."""
    flags = (
        getattr(subprocess, "DETACHED_PROCESS", 0x00000008)
        | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0x00000200)
    )
    subprocess.Popen(
        [str(installer_path), "/SILENT", "/CLOSEAPPLICATIONS", "/RELAUNCH=1"],
        creationflags=flags,
        close_fds=True,
    )


def check_for_updates_async(
    current_version: str,
    on_update: Callable[[UpdateInfo], None],
    repo: str = DEFAULT_REPO,
    delay_sec: float = 2.5,
    timeout: float = 4.0,
    on_complete: Callable[[bool], None] | None = None,
) -> threading.Thread:
    """Run `check_latest_release` on a background daemon thread after `delay_sec`."""
    def _worker() -> None:
        if delay_sec > 0.0:
            time.sleep(delay_sec)
        info, ok = check_latest_release_with_status(current_version, repo=repo, timeout=timeout)
        if info is not None:
            try:
                on_update(info)
            except Exception as exc:
                logger.debug("Update callback error: %s", exc)
        if on_complete is not None:
            try:
                on_complete(ok)
            except Exception as exc:
                logger.debug("Update complete callback error: %s", exc)

    t = threading.Thread(target=_worker, name="LOQ-UpdateCheck", daemon=True)
    t.start()
    return t
