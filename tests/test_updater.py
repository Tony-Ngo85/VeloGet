"""Unit test bảo mật cho src/core/updater.py."""

from __future__ import annotations

import hashlib
import sys
import tempfile
import unittest
from pathlib import Path

SRC_DIR = Path(__file__).resolve().parents[1] / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from core.updater import is_newer_version, is_safe_update_url, verify_sha256


class TestUpdaterSecurity(unittest.TestCase):
    def test_version_comparison(self) -> None:
        self.assertTrue(is_newer_version("v1.2.0", "1.1.1"))
        self.assertTrue(is_newer_version("2.0.0", "v1.9.9"))
        self.assertFalse(is_newer_version("v1.1.1", "1.1.1"))
        self.assertFalse(is_newer_version("v1.0.0", "1.1.1"))

    def test_update_url_allowlist(self) -> None:
        self.assertTrue(
            is_safe_update_url(
                "https://github.com/Tony-Ngo85/VeloGet/releases/download/v1.2.0/VeloGet-Setup-v1.2.0.exe",
                require_repo_path=True,
            )
        )
        # Chặn repo lạ / HTTP không mã hóa / domain lạ
        self.assertFalse(
            is_safe_update_url(
                "https://github.com/evil-user/fake-repo/releases/download/v9/setup.exe",
                require_repo_path=True,
            )
        )
        self.assertFalse(is_safe_update_url("http://github.com/Tony-Ngo85/VeloGet/releases/a.exe"))
        self.assertFalse(is_safe_update_url("https://evil.example/VeloGet-Setup-v1.2.0.exe"))

    def test_sha256_verification(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            fp = Path(tmp) / "setup.exe"
            content = b"veloget-test-payload"
            fp.write_bytes(content)
            good_hash = hashlib.sha256(content).hexdigest()

            self.assertTrue(verify_sha256(fp, f"{good_hash}  VeloGet-Setup-v1.2.0.exe"))
            self.assertFalse(verify_sha256(fp, "0" * 64))
            self.assertFalse(verify_sha256(fp, "not-a-valid-hash"))


if __name__ == "__main__":
    unittest.main()
