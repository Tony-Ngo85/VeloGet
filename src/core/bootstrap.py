"""Tự kiểm tra & tải công cụ nền dự phòng vào bin/ (dùng khi chạy bản không kèm bin/).

- ffmpeg.exe + ffprobe.exe (bản essentials từ GitHub GyanD/codexffmpeg)
- deno.exe (JS runtime mặc định cho yt-dlp, nếu máy chưa có cả node lẫn deno)

Bảo mật:
- Chỉ tải qua HTTPS từ domain chính thức (allowlist).
- Tự phân giải URL asset mới nhất qua GitHub Releases API (tránh lỗi 404).
- Giải nén kiểm tra từng member path (chống Zip Slip / Path Traversal).
"""

from __future__ import annotations

import json
import re
import shutil
import ssl
import subprocess
import sys
import zipfile
from pathlib import Path
from typing import Callable, Optional
from urllib.parse import urlparse
from urllib.request import Request, urlopen

from .config import get_app_root
from .tools import find_deno, find_ffmpeg, find_ffprobe, find_node

FFMPEG_RELEASE_API = "https://api.github.com/repos/GyanD/codexffmpeg/releases/latest"
DENO_RELEASE_API = "https://api.github.com/repos/denoland/deno/releases/latest"

ALLOWED_DOWNLOAD_HOSTS = {
    "api.github.com",
    "github.com",
    "objects.githubusercontent.com",
    "release-assets.githubusercontent.com",
    "codeload.github.com",
}


def is_safe_download_url(url: str) -> bool:
    try:
        parsed = urlparse(url)
        if parsed.scheme.lower() != "https":
            return False
        host = (parsed.hostname or "").lower().rstrip(".")
        return host in ALLOWED_DOWNLOAD_HOSTS
    except Exception:
        return False


def get_bin_dir() -> Path:
    bin_dir = get_app_root() / "bin"
    bin_dir.mkdir(parents=True, exist_ok=True)
    return bin_dir


def get_missing_components() -> list[str]:
    missing: list[str] = []
    if not find_ffmpeg() or not find_ffprobe():
        missing.append("ffmpeg")
    if not find_node() and not find_deno():
        missing.append("deno")
    return missing


def _build_ssl_context() -> ssl.SSLContext:
    try:
        import certifi

        cafile = certifi.where()
        if cafile and Path(cafile).is_file():
            return ssl.create_default_context(cafile=cafile)
    except Exception:
        pass
    return ssl.create_default_context()


def _curl_download_fallback(url: str, dest: Path) -> None:
    curl = shutil.which("curl.exe") or shutil.which("curl")
    if not curl:
        raise RuntimeError("Không tìm thấy curl.exe dự phòng.")
    cmd = [
        curl,
        "-fsSL",
        "--proto",
        "=https",
        "--proto-redir",
        "=https",
        "--max-redirs",
        "5",
        "--max-time",
        "180",
        "-o",
        str(dest),
        url,
    ]
    res = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        shell=False,
        creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0,
    )
    if res.returncode != 0 or not dest.is_file():
        raise RuntimeError(f"curl.exe tải thất bại: {(res.stderr or res.stdout).strip()[:200]}")


def resolve_release_asset_url(api_url: str, name_pattern: str) -> str:
    if not is_safe_download_url(api_url):
        raise ValueError(f"API URL không nằm trong allowlist HTTPS: {api_url}")
    req = Request(
        api_url,
        headers={
            "User-Agent": "VeloGet/1.2.2",
            "Accept": "application/vnd.github+json",
        },
    )
    with urlopen(req, timeout=30, context=_build_ssl_context()) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    regex = re.compile(name_pattern)
    for asset in data.get("assets") or []:
        name = str(asset.get("name") or "")
        url = str(asset.get("browser_download_url") or "")
        if regex.search(name) and is_safe_download_url(url):
            return url
    raise RuntimeError(f"Không tìm thấy gói tải khớp '{name_pattern}' trên GitHub Releases.")


def extract_named_executables(zip_path: Path, target_dir: Path, wanted_names: set[str]) -> list[str]:
    """Giải nén an toàn chỉ các file .exe nằm trong wanted_names (chống Zip Slip)."""
    target_dir = target_dir.resolve()
    target_dir.mkdir(parents=True, exist_ok=True)
    extracted: list[str] = []
    wanted_lower = {w.lower() for w in wanted_names}

    with zipfile.ZipFile(zip_path, "r") as zf:
        for info in zf.infolist():
            if info.is_dir():
                continue
            member_name = info.filename.replace("\\", "/")
            if member_name.startswith("/") or ".." in member_name.split("/"):
                continue
            base = Path(member_name).name
            if base.lower() not in wanted_lower:
                continue
            dest = (target_dir / base).resolve()
            if dest.parent != target_dir:
                continue
            with zf.open(info, "r") as src, open(dest, "wb") as dst:
                shutil.copyfileobj(src, dst)
            extracted.append(base)

    return extracted


def _download_file(
    url: str,
    dest: Path,
    label: str,
    on_progress: Optional[Callable[[float, str], None]],
) -> None:
    if not is_safe_download_url(url):
        raise ValueError(f"URL tải không nằm trong allowlist HTTPS: {url}")

    req = Request(url, headers={"User-Agent": "VeloGet/1.2.2"})
    try:
        with urlopen(req, timeout=60, context=_build_ssl_context()) as resp:
            final_url = resp.geturl()
            if not is_safe_download_url(final_url):
                raise ValueError(f"Redirect tới nguồn không được phép: {final_url}")

            total = int(resp.headers.get("Content-Length") or "0")
            downloaded = 0
            chunk_size = 256 * 1024
            with open(dest, "wb") as out:
                while True:
                    chunk = resp.read(chunk_size)
                    if not chunk:
                        break
                    out.write(chunk)
                    downloaded += len(chunk)
                    if on_progress and total > 0:
                        pct = min(99.0, downloaded / total * 100.0)
                        mb_done = downloaded / (1024 * 1024)
                        mb_total = total / (1024 * 1024)
                        on_progress(pct, f"Đang tải {label}: {mb_done:.1f}/{mb_total:.1f} MB")
                    elif on_progress:
                        mb_done = downloaded / (1024 * 1024)
                        on_progress(0.0, f"Đang tải {label}: {mb_done:.1f} MB")
    except Exception as exc:
        if "CERTIFICATE_VERIFY_FAILED" in str(exc) or isinstance(exc, ssl.SSLError):
            if on_progress:
                on_progress(10.0, f"Đang tải {label} qua Windows Schannel (SSL)...")
            _curl_download_fallback(url, dest)
        else:
            raise


def _clear_tool_cache() -> None:
    from .tools import find_tool

    find_tool.cache_clear()


def ensure_runtime_tools(
    on_progress: Optional[Callable[[float, str], None]] = None,
) -> tuple[bool, str]:
    """Tải các công cụ nền còn thiếu vào bin/ (chạy trong thread nền)."""
    missing = get_missing_components()
    if not missing:
        return True, "Đã có đầy đủ công cụ nền (ffmpeg + JS runtime)."

    bin_dir = get_bin_dir()
    temp_dir = bin_dir / "_tmp"
    temp_dir.mkdir(parents=True, exist_ok=True)
    installed: list[str] = []

    try:
        if "ffmpeg" in missing:
            if on_progress:
                on_progress(0.0, "Đang tìm bản ffmpeg-essentials mới nhất...")
            ff_url = resolve_release_asset_url(FFMPEG_RELEASE_API, r"essentials_build\.zip$")
            zip_path = temp_dir / "ffmpeg-essentials.zip"
            _download_file(ff_url, zip_path, "ffmpeg-essentials", on_progress)
            if on_progress:
                on_progress(99.0, "Đang giải nén ffmpeg & ffprobe...")
            found = extract_named_executables(zip_path, bin_dir, {"ffmpeg.exe", "ffprobe.exe"})
            if "ffmpeg.exe" not in found:
                return False, "Không tìm thấy ffmpeg.exe trong gói tải về."
            installed.extend(found)

        if "deno" in missing:
            if on_progress:
                on_progress(0.0, "Đang tìm bản deno mới nhất...")
            deno_url = resolve_release_asset_url(DENO_RELEASE_API, r"^deno-x86_64-pc-windows-msvc\.zip$")
            zip_path = temp_dir / "deno.zip"
            _download_file(deno_url, zip_path, "deno (JS runtime)", on_progress)
            if on_progress:
                on_progress(99.0, "Đang giải nén deno.exe...")
            found = extract_named_executables(zip_path, bin_dir, {"deno.exe"})
            if "deno.exe" not in found:
                return False, "Không tìm thấy deno.exe trong gói tải về."
            installed.extend(found)

        _clear_tool_cache()
        if on_progress:
            on_progress(100.0, f"Hoàn tất cài đặt: {', '.join(installed)}")
        return True, f"Đã cài xong: {', '.join(installed)}"
    except Exception as exc:
        return False, f"Lỗi tải công cụ nền: {exc}"
    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)
