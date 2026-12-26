"""Theo dõi Clipboard trên RAM, lọc an toàn qua security.py, chống spam popup."""

from __future__ import annotations

from typing import Callable, Optional, Set

from .security import MAX_URL_LENGTH, validate_url


class ClipboardWatcher:
    """Không tự chạy thread riêng mà được gọi định kỳ trên luồng UI (Tkinter after).

    Ưu điểm: đọc clipboard trực tiếp bằng Tkinter an toàn, không ghi log nội dung
    clipboard không phải link video (tránh lộ mật khẩu/token).
    """

    def __init__(
        self,
        read_clipboard: Callable[[], str],
        on_video_url: Callable[[str], None],
        is_enabled: Callable[[], bool],
    ) -> None:
        self._read_clipboard = read_clipboard
        self._on_video_url = on_video_url
        self._is_enabled = is_enabled
        self._last_seen_raw_hash: Optional[int] = None
        self._notified_urls: Set[str] = set()

    def prime_current(self) -> None:
        """Ghi nhận nội dung hiện có lúc mới mở app để không bật popup ngoài ý muốn."""
        text = self._safe_read()
        if text is not None:
            self._last_seen_raw_hash = hash(text)

    def ignore_url(self, url: str) -> None:
        self._notified_urls.add(url.strip())

    def poll(self) -> None:
        if not self._is_enabled():
            return
        text = self._safe_read()
        if not text:
            return

        # Chỉ giữ mã băm trong RAM để phát hiện thay đổi; không lưu nội dung thô.
        current_hash = hash(text)
        if current_hash == self._last_seen_raw_hash:
            return
        self._last_seen_raw_hash = current_hash

        # Bỏ qua nhanh text quá dài hoặc nhiều dòng (vd đoạn văn bản, code)
        if len(text) > MAX_URL_LENGTH or "\n" in text.strip() or "\r" in text.strip():
            return

        ok, clean_url, _ = validate_url(text, require_allowed_domain=True)
        if not ok:
            return

        if clean_url in self._notified_urls:
            return

        self._notified_urls.add(clean_url)
        self._on_video_url(clean_url)

    def _safe_read(self) -> Optional[str]:
        try:
            value = self._read_clipboard()
            return value if isinstance(value, str) else None
        except Exception:
            return None
