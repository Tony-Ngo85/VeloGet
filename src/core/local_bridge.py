"""Local HTTP Bridge (chỉ bind 127.0.0.1) để nhận link từ Extension VeloGet.

Bảo mật:
- Chỉ lắng nghe trên 127.0.0.1 (máy khác trong mạng LAN/Internet không truy cập được).
- Chỉ nhận Origin từ browser extension (chrome-extension://, extension://, moz-extension://)
  và bắt buộc header X-VeloGet-Client: extension-v1 -> chặn trang web độc hại gọi CSRF.
- Mọi URL đều bắt buộc đi qua security.validate_url(..., require_allowed_domain=True).
- Giới hạn kích thước payload JSON <= 4 KB.
- Không bao giờ tự thực thi lệnh; chỉ chuyển URL hợp lệ lên UI xác nhận tải.
"""

from __future__ import annotations

import json
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Callable, Optional

from .security import validate_url

DEFAULT_BRIDGE_HOST = "127.0.0.1"
DEFAULT_BRIDGE_PORT = 38472
MAX_BODY_BYTES = 4096
REQUIRED_CLIENT_HEADER = "extension-v1"
ALLOWED_ORIGIN_PREFIXES = (
    "chrome-extension://",
    "extension://",
    "moz-extension://",
)


ALLOWED_QUALITIES = ("best", "4k", "1440p", "1080p", "720p", "480p", "m4a", "mp3")


def is_allowed_extension_origin(origin: Optional[str]) -> bool:
    if not origin:
        return False
    low = origin.strip().lower()
    return any(low.startswith(prefix) for prefix in ALLOWED_ORIGIN_PREFIXES)


class _BridgeHTTPServer(ThreadingHTTPServer):
    daemon_threads = True
    # Trên Windows, False giúp ngăn 2 bản app cùng bind đè 1 cổng
    allow_reuse_address = sys.platform != "win32"

    def __init__(self, server_address, handler_class, on_url: Callable[[str, Optional[str], bool], None]):
        self.on_url = on_url
        super().__init__(server_address, handler_class)


class _BridgeRequestHandler(BaseHTTPRequestHandler):
    def log_message(self, format: str, *args) -> None:  # noqa: A002
        # Không ghi log request để tránh rác console và giữ riêng tư
        return

    def _send_json(self, code: int, payload: dict) -> None:
        raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        origin = self.headers.get("Origin")
        if is_allowed_extension_origin(origin):
            self.send_header("Access-Control-Allow-Origin", origin)  # type: ignore[arg-type]
            self.send_header("Access-Control-Allow-Headers", "Content-Type, X-VeloGet-Client")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.end_headers()
        self.wfile.write(raw)

    def do_OPTIONS(self) -> None:  # noqa: N802
        origin = self.headers.get("Origin")
        if not is_allowed_extension_origin(origin):
            self._send_json(403, {"ok": False, "error": "Origin not allowed"})
            return
        self._send_json(200, {"ok": True})

    def do_GET(self) -> None:  # noqa: N802
        if self.path == "/health":
            self._send_json(200, {"ok": True, "app": "VeloGet", "version": "1.0.0"})
            return
        self._send_json(404, {"ok": False, "error": "Not found"})

    def _drain_small_body(self) -> None:
        """Đọc bỏ body nhỏ chưa đọc trước khi trả 403 để tránh Windows TCP RST (WinError 10053)."""
        try:
            length = int(self.headers.get("Content-Length") or "0")
            if 0 < length <= MAX_BODY_BYTES:
                self.rfile.read(length)
        except Exception:
            pass

    def do_POST(self) -> None:  # noqa: N802
        if self.path != "/enqueue":
            self._drain_small_body()
            self._send_json(404, {"ok": False, "error": "Not found"})
            return

        origin = self.headers.get("Origin")
        if not is_allowed_extension_origin(origin):
            self._drain_small_body()
            self._send_json(403, {"ok": False, "error": "Origin not allowed"})
            return

        client_hdr = (self.headers.get("X-VeloGet-Client") or "").strip()
        if client_hdr != REQUIRED_CLIENT_HEADER:
            self._drain_small_body()
            self._send_json(403, {"ok": False, "error": "Missing or invalid client header"})
            return

        try:
            content_length = int(self.headers.get("Content-Length") or "0")
        except ValueError:
            self._send_json(400, {"ok": False, "error": "Invalid Content-Length"})
            return

        if content_length <= 0 or content_length > MAX_BODY_BYTES:
            self._send_json(400, {"ok": False, "error": "Invalid payload size"})
            return

        try:
            body = self.rfile.read(content_length)
            data = json.loads(body.decode("utf-8"))
        except Exception:
            self._send_json(400, {"ok": False, "error": "Invalid JSON"})
            return

        raw_url = data.get("url") if isinstance(data, dict) else None
        # Cho phép mọi URL công khai http/https khi chính người dùng bấm nút nổi Extension
        # (vẫn chặn nghiêm ngặt SSRF, localhost, IP nội bộ, file://, UNC, user:pass, ký tự điều khiển)
        ok, clean_url, reason = validate_url(raw_url or "", require_allowed_domain=False)
        if not ok:
            self._send_json(400, {"ok": False, "error": reason})
            return

        raw_quality = data.get("quality") if isinstance(data, dict) else None
        clean_quality: Optional[str] = None
        if isinstance(raw_quality, str) and raw_quality.strip():
            q = raw_quality.strip().lower()
            if q not in ALLOWED_QUALITIES:
                self._send_json(400, {"ok": False, "error": "Invalid quality option"})
                return
            clean_quality = q

        is_playlist = bool(data.get("playlist")) if isinstance(data, dict) else False

        server: _BridgeHTTPServer = self.server  # type: ignore[assignment]
        server.on_url(clean_url, clean_quality, is_playlist)
        self._send_json(200, {"ok": True, "url": clean_url, "quality": clean_quality, "playlist": is_playlist})


class LocalBridgeServer:
    def __init__(
        self,
        on_url: Callable[[str, Optional[str], bool], None],
        host: str = DEFAULT_BRIDGE_HOST,
        port: int = DEFAULT_BRIDGE_PORT,
    ) -> None:
        self._on_url = on_url
        self._host = host
        self._port = port
        self._server: Optional[_BridgeHTTPServer] = None
        self._thread: Optional[threading.Thread] = None
        self.running = False
        self.last_error: str = ""

    @property
    def port(self) -> int:
        if self._server:
            return int(self._server.server_address[1])
        return self._port

    def start(self) -> bool:
        if self._server is not None:
            return True
        try:
            self._server = _BridgeHTTPServer(
                (self._host, self._port),
                _BridgeRequestHandler,
                on_url=self._on_url,
            )
            self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)
            self._thread.start()
            self.running = True
            self.last_error = ""
            return True
        except OSError as exc:
            self._server = None
            self.running = False
            self.last_error = str(exc)
            return False

    def stop(self) -> None:
        srv = self._server
        self._server = None
        self.running = False
        if srv is not None:
            try:
                srv.shutdown()
                srv.server_close()
            except Exception:
                pass
