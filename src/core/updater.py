"""Cập nhật yt-dlp an toàn ngay trong ứng dụng."""

from __future__ import annotations

import subprocess
import sys
from typing import Tuple

import yt_dlp


def get_ytdlp_version() -> str:
    try:
        return str(yt_dlp.version.__version__)
    except Exception:
        return "unknown"


def update_ytdlp() -> Tuple[bool, str]:
    """Chạy pip install -U yt-dlp (shell=False).

    Nếu đang chạy bản .exe đóng gói (PyInstaller frozen), hướng dẫn cập nhật lại gói.
    """
    if getattr(sys, "frozen", False):
        return (
            False,
            "Đang chạy bản .exe Portable. Hãy dùng bản build mới từ GitHub Releases để cập nhật lõi yt-dlp.",
        )

    cmd = [sys.executable, "-m", "pip", "install", "--upgrade", "yt-dlp"]
    try:
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            shell=False,
            timeout=120,
            creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0,
        )
        if result.returncode == 0:
            return True, "Đã cập nhật yt-dlp thành công! Khởi động lại app để áp dụng phiên bản mới."
        err = (result.stderr or result.stdout or "").strip()
        return False, f"Cập nhật thất bại: {err[:300]}"
    except Exception as exc:
        return False, f"Không thể cập nhật yt-dlp: {exc}"
