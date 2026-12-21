from __future__ import annotations

import hashlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from core.updater import (
    UpdateInfo,
    check_latest_release,
    download_and_verify_installer,
    is_installed_via_setup,
    parse_sha256sums,
)


class _FakeStreamResponse:
    def __init__(self, data: bytes, include_length: bool = True) -> None:
        self._buf = io.BytesIO(data)
        self.headers = {"Content-Length": str(len(data))} if include_length else {}

    def read(self, size: int = -1) -> bytes:
        return self._buf.read(size)

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


class TestAutoUpdater(unittest.TestCase):
    def test_check_latest_release_extracts_trusted_setup_and_checksums_assets(self) -> None:
        payload = {
            "tag_name": "v1.4.1",
            "html_url": "https://github.com/RamliFarijiZamhuri/LOQ-RGB-Controller/releases/tag/v1.4.1",
            "draft": False,
            "prerelease": False,
            "assets": [
                {
                    "name": "LOQ-RGB-Controller-v1.4.1-Setup.exe",
                    "browser_download_url": "https://github.com/RamliFarijiZamhuri/LOQ-RGB-Controller/releases/download/v1.4.1/LOQ-RGB-Controller-v1.4.1-Setup.exe",
                },
                {
                    "name": "SHA256SUMS.txt",
                    "browser_download_url": "https://github.com/RamliFarijiZamhuri/LOQ-RGB-Controller/releases/download/v1.4.1/SHA256SUMS.txt",
                },
                {
                    "name": "evil-Setup.exe",
                    "browser_download_url": "https://evil.example.com/evil-Setup.exe",
                },
            ],
        }
        raw = json.dumps(payload).encode("utf-8")
        info = check_latest_release("v1.4.0", opener=lambda req, timeout=4.0: _FakeStreamResponse(raw))
        self.assertIsNotNone(info)
        self.assertEqual(info.installer_name, "LOQ-RGB-Controller-v1.4.1-Setup.exe")
        self.assertTrue(info.installer_url.startswith("https://github.com/"))
        self.assertTrue(info.checksums_url.endswith("SHA256SUMS.txt"))

    def test_parse_sha256sums_matches_exact_filename(self) -> None:
        digest = "a" * 64
        text = f"{digest.upper()}  LOQ-RGB-Controller-v1.4.1-Setup.exe\n{'b' * 64}  other.zip\n"
        self.assertEqual(parse_sha256sums(text, "LOQ-RGB-Controller-v1.4.1-Setup.exe"), digest)
        self.assertIsNone(parse_sha256sums(text, "missing-Setup.exe"))

    def test_download_and_verify_installer_succeeds_with_matching_sha256(self) -> None:
        installer_bytes = b"MZ" + b"LOQ-SETUP-PAYLOAD" * 5000
        expected = hashlib.sha256(installer_bytes).hexdigest().upper()
        sums_bytes = f"{expected}  LOQ-RGB-Controller-v1.4.1-Setup.exe\n".encode("ascii")

        info = UpdateInfo(
            version="v1.4.1",
            release_url="https://github.com/RamliFarijiZamhuri/LOQ-RGB-Controller/releases/tag/v1.4.1",
            installer_url="https://github.com/RamliFarijiZamhuri/LOQ-RGB-Controller/releases/download/v1.4.1/LOQ-RGB-Controller-v1.4.1-Setup.exe",
            installer_name="LOQ-RGB-Controller-v1.4.1-Setup.exe",
            checksums_url="https://github.com/RamliFarijiZamhuri/LOQ-RGB-Controller/releases/download/v1.4.1/SHA256SUMS.txt",
        )

        def _opener(req, timeout=30.0):
            if req.full_url.endswith("SHA256SUMS.txt"):
                return _FakeStreamResponse(sums_bytes)
            return _FakeStreamResponse(installer_bytes)

        progress_marks: list[int] = []
        with tempfile.TemporaryDirectory() as tmpdir:
            out = download_and_verify_installer(
                info,
                on_progress=progress_marks.append,
                dest_dir=Path(tmpdir),
                opener=_opener,
            )
            self.assertTrue(out.is_file())
            self.assertEqual(out.read_bytes(), installer_bytes)
            self.assertIn(100, progress_marks)

    def test_download_and_verify_installer_rejects_and_deletes_on_sha256_mismatch(self) -> None:
        installer_bytes = b"tampered-installer-bytes"
        wrong_hash = "0" * 64
        sums_bytes = f"{wrong_hash}  LOQ-RGB-Controller-v1.4.1-Setup.exe\n".encode("ascii")

        info = UpdateInfo(
            version="v1.4.1",
            release_url="https://github.com/RamliFarijiZamhuri/LOQ-RGB-Controller/releases/tag/v1.4.1",
            installer_url="https://github.com/RamliFarijiZamhuri/LOQ-RGB-Controller/releases/download/v1.4.1/LOQ-RGB-Controller-v1.4.1-Setup.exe",
            installer_name="LOQ-RGB-Controller-v1.4.1-Setup.exe",
            checksums_url="https://github.com/RamliFarijiZamhuri/LOQ-RGB-Controller/releases/download/v1.4.1/SHA256SUMS.txt",
        )

        def _opener(req, timeout=30.0):
            if req.full_url.endswith("SHA256SUMS.txt"):
                return _FakeStreamResponse(sums_bytes)
            return _FakeStreamResponse(installer_bytes)

        with tempfile.TemporaryDirectory() as tmpdir:
            with self.assertRaises(RuntimeError):
                download_and_verify_installer(info, dest_dir=Path(tmpdir), opener=_opener)
            # Tampered file must be deleted cleanly
            self.assertEqual(list(Path(tmpdir).iterdir()), [])

    def test_is_installed_via_setup_distinguishes_installed_vs_portable(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            exe = Path(tmpdir) / "LOQ-RGB-Controller.exe"
            exe.write_bytes(b"")
            # Portable (no unins000.exe) -> False
            self.assertFalse(is_installed_via_setup(executable=exe, frozen=True))
            # Non-frozen dev mode -> False even if unins000.exe exists
            (Path(tmpdir) / "unins000.exe").write_bytes(b"")
            self.assertFalse(is_installed_via_setup(executable=exe, frozen=False))
            # Frozen + unins000.exe present -> True
            self.assertTrue(is_installed_via_setup(executable=exe, frozen=True))

    def test_format_update_error_explains_defender_quarantine(self) -> None:
        from main import _format_update_error

        blocked = OSError("Operation did not complete successfully because the file contains a virus")
        blocked.winerror = 225
        self.assertIn("Windows Defender", _format_update_error(blocked))
        self.assertIn("Windows Defender", _format_update_error(FileNotFoundError("Setup.exe missing")))
        self.assertEqual(_format_update_error(RuntimeError("network timeout")), "network timeout")

    def test_build_diagnose_report_lists_matching_and_non_matching_ite_devices(self) -> None:
        from main import build_diagnose_report

        fake_devs = [
            {
                "product_id": 0xC993,
                "usage_page": 0xFF89,
                "usage": 0x00CC,
                "interface_number": 0,
                "product_string": "ITE Device(8295)",
            },
            {
                "product_id": 0xC996,
                "usage_page": 0x0001,
                "usage": 0x0006,
                "interface_number": 1,
                "product_string": "ITE Keyboard",
            },
        ]
        report = build_diagnose_report(devices=fake_devs, model="83DV")
        self.assertIn("83DV", report)
        self.assertIn("PID=0xC993", report)
        self.assertIn("[MATCH 4-Zone]", report)
        self.assertIn("1 matching 4-Zone RGB target", report)

        empty_report = build_diagnose_report(devices=[], model="TestPC")
        self.assertIn("none found", empty_report)


if __name__ == "__main__":
    unittest.main()
