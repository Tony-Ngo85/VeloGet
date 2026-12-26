"""Kiểm tra & tự cập nhật VeloGet từ GitHub Releases (kèm kiểm tra SHA256) và yt-dlp."""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import ssl
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Optional, Tuple
from urllib.parse import urlparse
from urllib.request import Request, urlopen

import yt_dlp

GITHUB_REPO = "Tony-Ngo85/VeloGet"
LATEST_RELEASE_API = f"https://api.github.com/repos/{GITHUB_REPO}/releases/latest"

ALLOWED_UPDATE_HOSTS = {
    "api.github.com",
    "github.com",
    "objects.githubusercontent.com",
    "release-assets.githubusercontent.com",
}


@dataclass
class AppUpdateInfo:
    version: str
    tag_name: str
    download_url: str
    asset_name: str
    sha256_url: str = ""
    release_notes: str = ""


def parse_version(version_str: str) -> Tuple[int, ...]:
    cleaned = str(version_str or "").strip().lstrip("vV")
    nums = re.findall(r"\d+", cleaned)
    if not nums:
        return (0,)
    return tuple(int(n) for n in nums[:4])


def is_newer_version(latest: str, current: str) -> bool:
    return parse_version(latest) > parse_version(current)


def is_safe_update_url(url: str, *, require_repo_path: bool = False) -> bool:
    try:
        parsed = urlparse(url)
        if parsed.scheme.lower() != "https":
            return False
        host = (parsed.hostname or "").lower().rstrip(".")
        if host not in ALLOWED_UPDATE_HOSTS:
            return False
        if require_repo_path and host == "github.com":
            if not parsed.path.lower().startswith(f"/{GITHUB_REPO.lower()}/"):
                return False
        return True
    except Exception:
        return False


def compute_sha256(file_path: Path) -> str:
    h = hashlib.sha256()
    with open(file_path, "rb") as f:
        while True:
            chunk = f.read(1024 * 1024)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest().lower()


def verify_sha256(file_path: Path, expected_hex: str) -> bool:
    expected = expected_hex.strip().split()[0].lower()
    if not re.fullmatch(r"[0-9a-f]{64}", expected):
        return False
    return compute_sha256(file_path) == expected


def _build_ssl_context() -> ssl.SSLContext:
    """Tạo SSL context dùng bộ chứng chỉ certifi (tránh lỗi missing issuer trên PyInstaller Windows)."""
    try:
        import certifi

        cafile = certifi.where()
        if cafile and Path(cafile).is_file():
            return ssl.create_default_context(cafile=cafile)
    except Exception:
        pass
    return ssl.create_default_context()


def _curl_download_fallback(url: str, dest: Path) -> None:
    """Dự phòng bằng curl.exe có sẵn của Windows (dùng Windows Schannel native CA, vẫn bật SSL nghiêm ngặt)."""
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


def _urlopen_with_ssl(req: Request, timeout: int):
    return urlopen(req, timeout=timeout, context=_build_ssl_context())


def _curl_fetch_text(url: str) -> str:
    tmp_dir = Path(tempfile.gettempdir()) / "veloget_update"
    tmp_dir.mkdir(parents=True, exist_ok=True)
    tmp_file = tmp_dir / "latest_release.json"
    try:
        _curl_download_fallback(url, tmp_file)
        return tmp_file.read_text(encoding="utf-8")
    finally:
        tmp_file.unlink(missing_ok=True)


def check_for_app_update(current_version: str) -> Optional[AppUpdateInfo]:
    """Kiểm tra bản phát hành mới nhất trên GitHub Releases của Tony-Ngo85/VeloGet."""
    if not is_safe_update_url(LATEST_RELEASE_API):
        return None
    req = Request(
        LATEST_RELEASE_API,
        headers={
            "User-Agent": f"VeloGet/{current_version}",
            "Accept": "application/vnd.github+json",
        },
    )
    try:
        with _urlopen_with_ssl(req, timeout=15) as resp:
            raw_text = resp.read().decode("utf-8")
    except Exception as exc:
        if "CERTIFICATE_VERIFY_FAILED" in str(exc) or isinstance(exc, ssl.SSLError):
            raw_text = _curl_fetch_text(LATEST_RELEASE_API)
        else:
            raise
    data = json.loads(raw_text)

    tag = str(data.get("tag_name") or "").strip()
    if not tag or not is_newer_version(tag, current_version):
        return None

    installer_url = ""
    installer_name = ""
    sha_url = ""
    for asset in data.get("assets") or []:
        name = str(asset.get("name") or "")
        url = str(asset.get("browser_download_url") or "")
        low = name.lower()
        if low.startswith("veloget-setup-") and low.endswith(".exe"):
            if is_safe_update_url(url, require_repo_path=True):
                installer_url = url
                installer_name = name
        elif low.startswith("veloget-setup-") and low.endswith(".exe.sha256"):
            if is_safe_update_url(url, require_repo_path=True):
                sha_url = url

    if not installer_url:
        return None

    # Bắt buộc bản phát hành có file checksum .sha256 để đảm bảo an toàn khi tự cập nhật
    if not sha_url:
        return None

    return AppUpdateInfo(
        version=tag.lstrip("vV"),
        tag_name=tag,
        download_url=installer_url,
        asset_name=installer_name,
        sha256_url=sha_url,
        release_notes=str(data.get("body") or "").strip(),
    )


def download_and_verify_update(
    info: AppUpdateInfo,
    on_progress: Optional[Callable[[float, str], None]] = None,
) -> Path:
    """Tải bộ cài mới từ GitHub Releases về thư mục tạm và kiểm tra SHA256 (nếu có)."""
    if not is_safe_update_url(info.download_url, require_repo_path=True):
        raise ValueError("Link cập nhật không hợp lệ hoặc không thuộc repo chính thức.")

    temp_dir = Path(tempfile.gettempdir()) / "veloget_update"
    temp_dir.mkdir(parents=True, exist_ok=True)
    safe_name = re.sub(r"[^a-zA-Z0-9._-]", "_", info.asset_name or "VeloGet-Setup.exe")
    dest = temp_dir / safe_name

    req = Request(info.download_url, headers={"User-Agent": "VeloGet-Updater/1.2"})
    try:
        with _urlopen_with_ssl(req, timeout=120) as resp:
            final_url = resp.geturl()
            if not is_safe_update_url(final_url):
                raise ValueError(f"Redirect tới nguồn không được phép: {final_url}")

            total = int(resp.headers.get("Content-Length") or "0")
            downloaded = 0
            with open(dest, "wb") as out:
                while True:
                    chunk = resp.read(256 * 1024)
                    if not chunk:
                        break
                    out.write(chunk)
                    downloaded += len(chunk)
                    if on_progress and total > 0:
                        pct = min(99.0, downloaded / total * 100.0)
                        on_progress(
                            pct,
                            f"Đang tải v{info.version}: {downloaded / (1024*1024):.1f}/{total / (1024*1024):.1f} MB",
                        )
    except ssl.SSLError:
        if on_progress:
            on_progress(10.0, f"Đang tải v{info.version} qua Windows Schannel (SSL)...")
        _curl_download_fallback(info.download_url, dest)
    except Exception as exc:
        if "CERTIFICATE_VERIFY_FAILED" in str(exc):
            if on_progress:
                on_progress(10.0, f"Đang tải v{info.version} qua Windows Schannel (SSL)...")
            _curl_download_fallback(info.download_url, dest)
        else:
            raise

    if not info.sha256_url or not is_safe_update_url(info.sha256_url, require_repo_path=True):
        try:
            dest.unlink()
        except Exception:
            pass
        raise RuntimeError("Thiếu file mã kiểm tra SHA256 trên Release — đã hủy cài đặt để bảo vệ máy.")

    if on_progress:
        on_progress(99.0, "Đang kiểm tra mã bảo mật SHA256...")
    sha_req = Request(info.sha256_url, headers={"User-Agent": "VeloGet-Updater/1.2"})
    try:
        with _urlopen_with_ssl(sha_req, timeout=20) as resp:
            expected_text = resp.read().decode("utf-8").strip()
    except Exception as exc:
        if "CERTIFICATE_VERIFY_FAILED" in str(exc) or isinstance(exc, ssl.SSLError):
            sha_tmp = temp_dir / "checksum.sha256"
            _curl_download_fallback(info.sha256_url, sha_tmp)
            expected_text = sha_tmp.read_text(encoding="utf-8").strip()
            sha_tmp.unlink(missing_ok=True)
        else:
            raise
    if not verify_sha256(dest, expected_text):
        try:
            dest.unlink()
        except Exception:
            pass
        raise RuntimeError("Mã kiểm tra SHA256 không khớp — đã hủy cài đặt để bảo vệ máy.")

    if on_progress:
        on_progress(100.0, f"Đã tải xong v{info.version}, đang mở trình cập nhật...")
    return dest


def launch_installer(installer_path: Path) -> None:
    """Chạy bộ cài Inno Setup (shell=False) để cài đè giữ nguyên dữ liệu cũ."""
    cmd = [
        str(installer_path),
        "/SILENT",
        "/CLOSEAPPLICATIONS",
        "/RESTARTAPPLICATIONS",
    ]
    subprocess.Popen(cmd, shell=False)


def get_ytdlp_version() -> str:
    try:
        return str(yt_dlp.version.__version__)
    except Exception:
        return "unknown"


def update_ytdlp() -> Tuple[bool, str]:
    """Chạy pip install -U yt-dlp (shell=False) khi chạy từ mã nguồn."""
    if getattr(sys, "frozen", False):
        return (
            False,
            "Đang chạy bản .exe đóng gói. Bấm nút 'Cập nhật VeloGet' để tải bản mới nhất từ GitHub.",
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
