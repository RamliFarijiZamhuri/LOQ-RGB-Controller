from __future__ import annotations

import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from urllib.error import URLError

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from core.config import ConfigManager
from ui.theme import LoadedFonts
from ui.widgets import AppHeaderWidget


def _ensure_qapp() -> QApplication:
    app = QApplication.instance()
    if app is None:
        app = QApplication(sys.argv[:1])
    return app


class _FakeHTTPResponse:
    def __init__(self, payload: dict) -> None:
        self._buf = io.BytesIO(json.dumps(payload).encode("utf-8"))

    def read(self) -> bytes:
        return self._buf.read()

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


class TestV130Features(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = _ensure_qapp()
        cls.fonts = LoadedFonts(ui_family="Segoe UI", mono_family="Consolas")

    def test_semver_comparison_handles_v_prefix_and_multidigit(self) -> None:
        from core.updater import is_newer_version, parse_semver

        self.assertEqual(parse_semver("v1.3.0"), (1, 3, 0))
        self.assertEqual(parse_semver("1.10.2"), (1, 10, 2))
        self.assertIsNone(parse_semver("not-a-version"))

        self.assertTrue(is_newer_version("v1.3.0", "v1.3.1"))
        self.assertTrue(is_newer_version("v1.9.0", "v1.10.0"))
        self.assertFalse(is_newer_version("v1.3.0", "v1.3.0"))
        self.assertFalse(is_newer_version("v1.3.1", "v1.3.0"))

    def test_check_latest_release_returns_update_info_for_newer_github_release(self) -> None:
        from core.updater import check_latest_release

        payload = {
            "tag_name": "v1.3.1",
            "html_url": "https://github.com/RamliFarijiZamhuri/LOQ-RGB-Controller/releases/tag/v1.3.1",
            "body": "Bug fixes",
            "draft": False,
            "prerelease": False,
        }
        info = check_latest_release(
            "v1.3.0",
            opener=lambda req, timeout=4.0: _FakeHTTPResponse(payload),
        )
        self.assertIsNotNone(info)
        self.assertEqual(info.version, "v1.3.1")
        self.assertTrue(info.release_url.startswith("https://github.com/"))

    def test_check_latest_release_ignores_same_version_draft_prerelease_offline_and_bad_url(self) -> None:
        from core.updater import check_latest_release

        # Already up to date
        same = {
            "tag_name": "v1.3.0",
            "html_url": "https://github.com/RamliFarijiZamhuri/LOQ-RGB-Controller/releases/tag/v1.3.0",
            "draft": False,
            "prerelease": False,
        }
        self.assertIsNone(check_latest_release("v1.3.0", opener=lambda req, timeout=4.0: _FakeHTTPResponse(same)))

        # Draft or prerelease ignored
        prerelease = dict(same, tag_name="v1.4.0", prerelease=True)
        self.assertIsNone(check_latest_release("v1.3.0", opener=lambda req, timeout=4.0: _FakeHTTPResponse(prerelease)))

        # Non-GitHub URL rejected
        evil_url = dict(same, tag_name="v1.4.0", html_url="https://evil.example.com/setup.exe")
        self.assertIsNone(check_latest_release("v1.3.0", opener=lambda req, timeout=4.0: _FakeHTTPResponse(evil_url)))

        # Offline / network failure returns None cleanly
        def _offline(req, timeout=4.0):
            raise URLError("offline")

        self.assertIsNone(check_latest_release("v1.3.0", opener=_offline))

    def test_header_update_pill_checks_manually_and_emits_url_when_available(self) -> None:
        header = AppHeaderWidget(self.fonts, version="v1.3.0")
        self.assertFalse(header.btn_update.isHidden())
        self.assertEqual(header.btn_update.text(), "Check Update")

        manual_clicks: list[int] = []
        header.check_update_clicked.connect(lambda: manual_clicks.append(1))
        header.btn_update.click()
        self.assertEqual(len(manual_clicks), 1)
        header.set_check_feedback("Up to date", reset_after_ms=0)
        self.assertEqual(header.btn_update.text(), "Up to date")

        clicked_urls: list[str] = []
        header.update_clicked.connect(clicked_urls.append)

        url = "https://github.com/RamliFarijiZamhuri/LOQ-RGB-Controller/releases/tag/v1.3.1"
        header.set_update_available("v1.3.1", url)
        self.assertFalse(header.btn_update.isHidden())
        self.assertIn("v1.3.1", header.btn_update.text())

        header.btn_update.click()
        self.assertEqual(clicked_urls, [url])
        header.deleteLater()

    def test_config_defaults_show_tray_icon_false_and_persists_toggle(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            cfg_path = Path(tmpdir) / "config.json"
            mgr = ConfigManager(cfg_path)
            self.assertFalse(mgr.get("show_tray_icon"))

            mgr.set("show_tray_icon", True, autosave=True)
            mgr2 = ConfigManager(cfg_path)
            self.assertTrue(mgr2.get("show_tray_icon"))


if __name__ == "__main__":
    unittest.main()
