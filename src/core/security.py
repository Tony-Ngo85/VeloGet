"""Lớp kiểm duyệt bảo mật cho VeloGet.

Bảo vệ ứng dụng khi bắt link từ Clipboard hoặc dán tay:
- Chỉ chấp nhận giao thức http/https, giới hạn độ dài, chặn ký tự điều khiển.
- Chặn SSRF (localhost, IP nội bộ, link-local, file://, đường dẫn UNC).
- Allowlist tên miền video cho popup tự bắt link từ Clipboard.
- Làm sạch tên file & ép lưu trong thư mục đích (chống Path Traversal).
"""

from __future__ import annotations

import ipaddress
import re
from pathlib import Path
from typing import Tuple
from urllib.parse import urlparse

MAX_URL_LENGTH = 2048

# Allowlist các nền tảng video phổ biến được phép tự bật popup từ Clipboard.
# Người dùng vẫn có thể dán tay các URL công khai khác (vẫn qua kiểm tra SSRF/scheme).
CLIPBOARD_ALLOWED_DOMAINS = (
    "youtube.com",
    "youtu.be",
    "music.youtube.com",
    "facebook.com",
    "fb.watch",
    "fb.com",
    "tiktok.com",
    "vt.tiktok.com",
    "vm.tiktok.com",
    "instagram.com",
    "vimeo.com",
    "dailymotion.com",
    "dai.ly",
    "twitter.com",
    "x.com",
    "threads.net",
    "reddit.com",
    "v.redd.it",
    "twitch.tv",
    "bilibili.com",
    "b23.tv",
    "soundcloud.com",
)

_WINDOWS_RESERVED_NAMES = {
    "CON",
    "PRN",
    "AUX",
    "NUL",
    *(f"COM{i}" for i in range(1, 10)),
    *(f"LPT{i}" for i in range(1, 10)),
}

_CTRL_CHARS_RE = re.compile(r"[\x00-\x1f\x7f]")
_INVALID_FILENAME_CHARS_RE = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


def _is_blocked_host(host: str) -> bool:
    """Chặn localhost, .local, .internal và mọi IP nội bộ / loopback / link-local."""
    h = host.strip().lower().rstrip(".")
    if not h:
        return True
    if h in {"localhost", "localhost.localdomain", "ip6-localhost", "ip6-loopback"}:
        return True
    if h.endswith(".local") or h.endswith(".internal") or h.endswith(".localhost"):
        return True

    # Kiểm tra nếu host là địa chỉ IP trực tiếp
    candidate = h.strip("[]")
    try:
        ip = ipaddress.ip_address(candidate)
        if (
            ip.is_private
            or ip.is_loopback
            or ip.is_link_local
            or ip.is_multicast
            or ip.is_reserved
            or ip.is_unspecified
        ):
            return True
    except ValueError:
        pass
    return False


def validate_url(raw_url: str, *, require_allowed_domain: bool = False) -> Tuple[bool, str, str]:
    """Kiểm tra tính an toàn của URL.

    Returns:
        (is_valid, cleaned_url_or_empty, reason_if_invalid)
    """
    if not isinstance(raw_url, str):
        return False, "", "URL không hợp lệ."

    url = raw_url.strip()
    if not url:
        return False, "", "URL trống."

    if len(url) > MAX_URL_LENGTH:
        return False, "", f"URL quá dài (tối đa {MAX_URL_LENGTH} ký tự)."

    if _CTRL_CHARS_RE.search(url):
        return False, "", "URL chứa ký tự điều khiển không an toàn."

    # Chặn argument injection nếu ai đó nhập chuỗi bắt đầu bằng '-'
    if url.startswith("-"):
        return False, "", "URL không được bắt đầu bằng dấu '-'."

    # Chặn đường dẫn cục bộ / UNC
    if url.startswith("\\\\") or re.match(r"^[a-zA-Z]:\\", url):
        return False, "", "Không chấp nhận đường dẫn file nội bộ."

    # Không cho phép khoảng trắng thô trong URL
    if any(ch.isspace() for ch in url):
        return False, "", "URL chứa khoảng trắng không hợp lệ."

    try:
        parsed = urlparse(url)
    except ValueError:
        return False, "", "Không thể phân tích cú pháp URL."

    scheme = parsed.scheme.lower()
    if scheme not in ("http", "https"):
        return False, "", "Chỉ hỗ trợ giao thức http:// hoặc https://."

    host = (parsed.hostname or "").lower().rstrip(".")
    if not host:
        return False, "", "URL thiếu tên miền."

    # Không chấp nhận thông tin đăng nhập nhúng user:pass@host
    if parsed.username is not None or parsed.password is not None:
        return False, "", "Không chấp nhận URL chứa user:password."

    if _is_blocked_host(host):
        return False, "", "Đã chặn địa chỉ nội bộ (bảo vệ SSRF)."

    if require_allowed_domain and not is_allowed_video_domain(host):
        return False, "", "Tên miền không nằm trong danh sách tự bắt Clipboard."

    return True, url, ""


def is_allowed_video_domain(host: str) -> bool:
    h = host.strip().lower().rstrip(".")
    for domain in CLIPBOARD_ALLOWED_DOMAINS:
        if h == domain or h.endswith("." + domain):
            return True
    return False


def sanitize_filename(name: str, max_length: int = 120) -> str:
    """Làm sạch tên file cho Windows, chống Path Traversal và tên thiết bị cấm."""
    if not isinstance(name, str):
        return "video"
    cleaned = name.replace("..", " ")
    cleaned = _INVALID_FILENAME_CHARS_RE.sub("_", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" .")
    if not cleaned:
        cleaned = "video"
    stem = cleaned.split(".")[0].upper()
    if stem in _WINDOWS_RESERVED_NAMES:
        cleaned = f"_{cleaned}"
    return cleaned[:max_length].strip(" .") or "video"


def ensure_safe_output_dir(target_dir: str | Path) -> Path:
    """Đảm bảo thư mục đích là đường dẫn hợp lệ, tồn tại và có thể ghi."""
    path = Path(target_dir).expanduser().resolve()
    path.mkdir(parents=True, exist_ok=True)
    return path


def is_path_within(base_dir: Path, candidate: Path) -> bool:
    """Xác nhận candidate nằm bên trong base_dir (chống thoát thư mục)."""
    try:
        candidate.resolve().relative_to(base_dir.resolve())
        return True
    except ValueError:
        return False
