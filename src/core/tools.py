"""Tự dò đường dẫn công cụ hỗ trợ: ffmpeg, ffprobe, aria2c."""

from __future__ import annotations

import os
import shutil
from functools import lru_cache
from pathlib import Path
from typing import Optional

from .config import get_app_root


def _find_in_winget(exe_name: str) -> Optional[str]:
    local_app_data = os.environ.get("LOCALAPPDATA")
    if not local_app_data:
        return None
    winget_dir = Path(local_app_data) / "Microsoft" / "WinGet" / "Packages"
    if not winget_dir.exists():
        return None
    try:
        for match in winget_dir.rglob(exe_name):
            if match.is_file():
                return str(match)
    except Exception:
        return None
    return None


@lru_cache(maxsize=8)
def find_tool(exe_name: str) -> Optional[str]:
    """Thứ tự ưu tiên: bin/ cạnh app -> PATH -> WinGet Packages (có cache)."""
    local_bin = get_app_root() / "bin" / exe_name
    if local_bin.is_file():
        return str(local_bin)

    on_path = shutil.which(exe_name) or shutil.which(exe_name.replace(".exe", ""))
    if on_path:
        return on_path

    if exe_name.lower() in ("ffmpeg.exe", "ffprobe.exe"):
        return _find_in_winget(exe_name)

    return None


def find_ffmpeg() -> Optional[str]:
    return find_tool("ffmpeg.exe")


def find_ffprobe() -> Optional[str]:
    return find_tool("ffprobe.exe")


def find_aria2c() -> Optional[str]:
    return find_tool("aria2c.exe")


def find_node() -> Optional[str]:
    return find_tool("node.exe")


def find_deno() -> Optional[str]:
    return find_tool("deno.exe")


def get_tool_status() -> dict[str, Optional[str]]:
    return {
        "ffmpeg": find_ffmpeg(),
        "ffprobe": find_ffprobe(),
        "aria2c": find_aria2c(),
        "node": find_node(),
        "deno": find_deno(),
    }
