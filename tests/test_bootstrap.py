"""Unit test bảo mật cho src/core/bootstrap.py."""

from __future__ import annotations

import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

SRC_DIR = Path(__file__).resolve().parents[1] / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from core.bootstrap import extract_named_executables, is_safe_download_url


class TestBootstrapSecurity(unittest.TestCase):
    def test_download_url_allowlist(self) -> None:
        self.assertTrue(
            is_safe_download_url(
                "https://github.com/GyanD/codexffmpeg/releases/latest/download/ffmpeg-release-essentials.zip"
            )
        )
        self.assertTrue(
            is_safe_download_url(
                "https://objects.githubusercontent.com/some/asset.zip"
            )
        )
        # Chặn http không mã hóa và domain lạ
        self.assertFalse(is_safe_download_url("http://github.com/file.zip"))
        self.assertFalse(is_safe_download_url("https://evil.example/ffmpeg.zip"))
        self.assertFalse(is_safe_download_url("file:///C:/temp/a.zip"))

    def test_extract_blocks_zip_slip_and_unwanted_files(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            zip_file = tmp_path / "test.zip"
            target_dir = tmp_path / "bin"

            with zipfile.ZipFile(zip_file, "w") as zf:
                zf.writestr("pkg/bin/ffmpeg.exe", b"ok-ffmpeg")
                zf.writestr("pkg/bin/evil.bat", b"bad-script")
                zf.writestr("../../outside/ffmpeg.exe", b"zip-slip")
                zf.writestr("/abs/ffprobe.exe", b"abs-path")

            extracted = extract_named_executables(zip_file, target_dir, {"ffmpeg.exe", "ffprobe.exe"})
            self.assertEqual(extracted, ["ffmpeg.exe"])
            self.assertTrue((target_dir / "ffmpeg.exe").is_file())
            self.assertEqual((target_dir / "ffmpeg.exe").read_bytes(), b"ok-ffmpeg")
            self.assertFalse((target_dir / "evil.bat").exists())
            self.assertFalse((target_dir / "ffprobe.exe").exists())


if __name__ == "__main__":
    unittest.main()
