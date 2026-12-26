"""Unit test cho lớp kiểm duyệt bảo mật src/core/security.py."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

SRC_DIR = Path(__file__).resolve().parents[1] / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from core.clipboard_watch import ClipboardWatcher
from core.security import is_path_within, sanitize_filename, validate_url


class TestSecurityValidation(unittest.TestCase):
    def test_valid_video_urls_clipboard_allowlist(self) -> None:
        valid_urls = [
            "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
            "https://youtu.be/dQw4w9WgXcQ",
            "https://www.tiktok.com/@user/video/1234567890",
            "https://vt.tiktok.com/ZSN123456/",
            "https://www.facebook.com/watch/?v=123456789",
            "https://fb.watch/abc123/",
            "https://x.com/user/status/1234567890",
            "https://vimeo.com/123456789",
        ]
        for url in valid_urls:
            ok, cleaned, reason = validate_url(url, require_allowed_domain=True)
            self.assertTrue(ok, f"Expected valid for {url}, got reason={reason}")
            self.assertEqual(cleaned, url)

    def test_clipboard_blocks_unknown_domains(self) -> None:
        ok, _, _ = validate_url("https://example.com/some-page", require_allowed_domain=True)
        self.assertFalse(ok)
        # Nhưng dán tay (allowlist=False) vẫn cho phép domain công khai hợp lệ
        ok_manual, _, _ = validate_url("https://example.com/video.mp4", require_allowed_domain=False)
        self.assertTrue(ok_manual)

    def test_blocks_dangerous_schemes_and_paths(self) -> None:
        bad_inputs = [
            "file:///C:/Windows/System32/cmd.exe",
            "javascript:alert(1)",
            "data:text/html,<script>alert(1)</script>",
            "ftp://example.com/video.mp4",
            r"\\server\share\file.mp4",
            r"C:\Users\Admin\video.mp4",
            "--exec=calc.exe",
            "https://youtube.com/watch?v=abc\ncalc.exe",
            "https://youtube.com/watch?v=abc\x00",
            "https://user:pass@youtube.com/watch?v=abc",
            "https://youtube.com/watch?v=" + "a" * 2100,
            "https://youtube.com/watch?v=abc def",
        ]
        for bad in bad_inputs:
            ok, _, _ = validate_url(bad, require_allowed_domain=False)
            self.assertFalse(ok, f"Should have blocked: {bad!r}")

    def test_blocks_ssrf_hosts(self) -> None:
        ssrf_urls = [
            "http://localhost:8080/video",
            "http://127.0.0.1/admin",
            "http://10.0.0.1/internal",
            "http://172.16.5.4/secret",
            "http://192.168.1.1/router",
            "http://169.254.169.254/latest/meta-data/",
            "http://[::1]:8000/",
            "http://printer.local/stream",
        ]
        for url in ssrf_urls:
            ok, _, _ = validate_url(url, require_allowed_domain=False)
            self.assertFalse(ok, f"SSRF should have been blocked: {url}")

    def test_sanitize_filename(self) -> None:
        self.assertNotIn("..", sanitize_filename("../../etc/passwd"))
        self.assertNotIn("\\", sanitize_filename(r"a\b\c:d*e?f"))
        self.assertTrue(sanitize_filename("CON").startswith("_"))
        self.assertTrue(sanitize_filename("nul.mp4").startswith("_"))
        self.assertEqual(sanitize_filename("   "), "video")

    def test_is_path_within(self) -> None:
        base = Path(r"E:\Code\VideoDownloader\downloads")
        self.assertTrue(is_path_within(base, base / "movie.mp4"))
        self.assertFalse(is_path_within(base, base.parent / "secret.txt"))

    def test_clipboard_watcher_dedup_and_privacy(self) -> None:
        seen = []
        state = {"text": "my-secret-password-123"}

        watcher = ClipboardWatcher(
            read_clipboard=lambda: state["text"],
            on_video_url=lambda u: seen.append(u),
            is_enabled=lambda: True,
        )
        watcher.poll()
        self.assertEqual(seen, [])

        # URL lạ -> không bật popup
        state["text"] = "https://phishing-site.example/login"
        watcher.poll()
        self.assertEqual(seen, [])

        # URL hợp lệ -> bật đúng 1 lần
        state["text"] = "https://youtu.be/dQw4w9WgXcQ"
        watcher.poll()
        watcher.poll()
        self.assertEqual(seen, ["https://youtu.be/dQw4w9WgXcQ"])


if __name__ == "__main__":
    unittest.main()
