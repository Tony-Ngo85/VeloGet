"""Unit test bảo mật cho LocalBridgeServer (nhận link từ Extension VeloGet)."""

from __future__ import annotations

import http.client
import json
import sys
import unittest
from pathlib import Path

SRC_DIR = Path(__file__).resolve().parents[1] / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from core.local_bridge import LocalBridgeServer, REQUIRED_CLIENT_HEADER


class TestLocalBridgeSecurity(unittest.TestCase):
    def setUp(self) -> None:
        self.received: list[tuple[str, str | None, bool]] = []
        self.server = LocalBridgeServer(
            on_url=lambda u, q, pl: self.received.append((u, q, pl)),
            port=0,
        )
        started = self.server.start()
        self.assertTrue(started, f"Failed to start bridge: {self.server.last_error}")

    def tearDown(self) -> None:
        self.server.stop()

    def _request(
        self,
        method: str,
        path: str,
        payload: dict | None = None,
        headers: dict[str, str] | None = None,
    ) -> tuple[int, dict]:
        conn = http.client.HTTPConnection("127.0.0.1", self.server.port, timeout=5)
        try:
            body = json.dumps(payload).encode("utf-8") if payload is not None else None
            hdrs = dict(headers or {})
            if body is not None:
                hdrs["Content-Type"] = "application/json"
            conn.request(method, path, body=body, headers=hdrs)
            resp = conn.getresponse()
            raw = resp.read().decode("utf-8")
            return resp.status, json.loads(raw)
        finally:
            conn.close()

    def test_health_endpoint(self) -> None:
        code, body = self._request("GET", "/health")
        self.assertEqual(code, 200)
        self.assertTrue(body["ok"])

    def test_rejects_webpage_origin_csrf(self) -> None:
        code, _ = self._request(
            "POST",
            "/enqueue",
            {"url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ"},
            {
                "Origin": "https://evil-website.example",
                "X-VeloGet-Client": REQUIRED_CLIENT_HEADER,
            },
        )
        self.assertEqual(code, 403)
        self.assertEqual(self.received, [])

    def test_rejects_missing_client_header(self) -> None:
        code, _ = self._request(
            "POST",
            "/enqueue",
            {"url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ"},
            {"Origin": "chrome-extension://abcdefghijklmnop"},
        )
        self.assertEqual(code, 403)
        self.assertEqual(self.received, [])

    def test_rejects_ssrf_and_allows_public_video_url(self) -> None:
        ext_headers = {
            "Origin": "chrome-extension://abcdefghijklmnop",
            "X-VeloGet-Client": REQUIRED_CLIENT_HEADER,
        }
        for bad_url in (
            "http://127.0.0.1:8080/secret",
            "http://192.168.1.1/cam.mp4",
            "file:///C:/Windows/win.ini",
        ):
            code, _ = self._request("POST", "/enqueue", {"url": bad_url}, ext_headers)
            self.assertEqual(code, 400, f"Expected 400 for {bad_url}")
        self.assertEqual(self.received, [])

        # Trang web công khai ngoài allowlist vẫn được phép khi người dùng bấm nút nổi
        pub_url = "https://example.com/videos/demo.mp4"
        code, _ = self._request("POST", "/enqueue", {"url": pub_url}, ext_headers)
        self.assertEqual(code, 200)
        self.assertEqual(self.received, [(pub_url, None, False)])

    def test_accepts_valid_extension_request(self) -> None:
        url = "https://www.youtube.com/watch?v=dQw4w9WgXcQ"
        headers = {
            "Origin": "chrome-extension://abcdefghijklmnop",
            "X-VeloGet-Client": REQUIRED_CLIENT_HEADER,
        }
        code, body = self._request(
            "POST",
            "/enqueue",
            {"url": url, "quality": "m4a", "playlist": True},
            headers,
        )
        self.assertEqual(code, 200)
        self.assertTrue(body["ok"])
        self.assertEqual(body["quality"], "m4a")
        self.assertTrue(body["playlist"])
        self.assertEqual(self.received, [(url, "m4a", True)])

        # Từ chối quality không hợp lệ (chống injection)
        bad_code, _ = self._request("POST", "/enqueue", {"url": url, "quality": "--exec=calc"}, headers)
        self.assertEqual(bad_code, 400)


if __name__ == "__main__":
    unittest.main()
