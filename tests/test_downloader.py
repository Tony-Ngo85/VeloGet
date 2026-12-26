"""Unit test cho cách ly video lẻ / playlist và dọn file tạm khi hủy tải."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

SRC_DIR = Path(__file__).resolve().parents[1] / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from core.downloader import (
    _build_format_selector,
    _cleanup_partial_files,
    _describe_actual_quality,
    _extract_youtube_video_id,
    is_playlist_url,
    strip_playlist_params,
)


class TestDownloaderIsolation(unittest.TestCase):
    def test_strip_playlist_params(self) -> None:
        url = "https://www.youtube.com/watch?v=W4P8gl4dnrg&list=RDW4P8gl4dnrg&start_radio=1&index=2"
        self.assertEqual(strip_playlist_params(url), "https://www.youtube.com/watch?v=W4P8gl4dnrg")

        keep = "https://www.youtube.com/watch?v=abc123&t=45s"
        self.assertEqual(strip_playlist_params(keep), keep)

    def test_is_playlist_url_ignores_mix_radio(self) -> None:
        self.assertFalse(
            is_playlist_url("https://www.youtube.com/watch?v=W4P8gl4dnrg&list=RDW4P8gl4dnrg&start_radio=1")
        )
        self.assertFalse(is_playlist_url("https://www.youtube.com/watch?v=abc123"))
        self.assertTrue(is_playlist_url("https://www.youtube.com/playlist?list=PL1234567890"))
        self.assertTrue(is_playlist_url("https://www.youtube.com/watch?v=abc123&list=PL1234567890"))

    def test_extract_video_id_and_cleanup_partials(self) -> None:
        self.assertEqual(
            _extract_youtube_video_id("https://www.youtube.com/watch?v=W4P8gl4dnrg&t=12s"),
            "W4P8gl4dnrg",
        )
        self.assertEqual(_extract_youtube_video_id("https://youtu.be/dQw4w9WgXcQ"), "dQw4w9WgXcQ")

        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            part1 = out / "Song A [W4P8gl4dnrg].f399.mp4.part"
            ytdl = out / "Song A [W4P8gl4dnrg].mp4.ytdl"
            aria = out / "Song A [W4P8gl4dnrg].mp4.aria2"
            keep_done = out / "Song A [W4P8gl4dnrg].mp4"
            keep_other = out / "Song B [OTHERID].mp4.part"
            for f in (part1, ytdl, aria, keep_done, keep_other):
                f.write_bytes(b"data")

            _cleanup_partial_files(out, "W4P8gl4dnrg")

            self.assertFalse(part1.exists())
            self.assertFalse(ytdl.exists())
            self.assertFalse(aria.exists())
            self.assertTrue(keep_done.exists())
            self.assertTrue(keep_other.exists())

    def test_format_selector_prefers_h264_and_vp9(self) -> None:
        sel_1080 = _build_format_selector("1080p")
        self.assertIn("vcodec^=avc1", sel_1080)
        self.assertIn("vcodec^=vp9", sel_1080)
        self.assertLess(sel_1080.index("avc1"), sel_1080.index("vp9"))

        sel_4k = _build_format_selector("4k")
        self.assertIn("height<=2160", sel_4k)
        self.assertIn("vcodec^=avc1", sel_4k)

    def test_describe_actual_quality(self) -> None:
        self.assertEqual(
            _describe_actual_quality({"height": 1080, "vcodec": "avc1.640028"}, "4k"),
            "1080p • H.264",
        )
        self.assertEqual(
            _describe_actual_quality({"height": 2160, "vcodec": "vp09.00.51.08"}, "4k"),
            "2160p • VP9",
        )
        self.assertEqual(_describe_actual_quality({}, "mp3"), "MP3")


if __name__ == "__main__":
    unittest.main()
