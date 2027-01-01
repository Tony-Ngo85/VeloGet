"""Lõi tải media dùng yt-dlp Python API + aria2c (kèm fallback gốc) + ffmpeg."""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, List, Optional, Tuple
from urllib.parse import parse_qs, urlencode, urlparse, urlunparse

import yt_dlp

from .security import ensure_safe_output_dir, is_path_within, sanitize_filename, validate_url
from .tools import find_aria2c, find_deno, find_ffmpeg, find_node

QUALITY_PRESETS = [
    ("Tốt nhất (Best)", "best"),
    ("4K (2160p)", "4k"),
    ("2K (1440p)", "1440p"),
    ("Full HD (1080p)", "1080p"),
    ("HD (720p)", "720p"),
    ("SD (480p)", "480p"),
    ("Âm thanh gốc (M4A • Siêu nhanh)", "m4a"),
    ("Chỉ âm thanh (MP3)", "mp3"),
]

QUALITY_LABEL_TO_KEY = {label: key for label, key in QUALITY_PRESETS}
QUALITY_KEY_TO_LABEL = {key: label for label, key in QUALITY_PRESETS}


class DownloadCancelled(Exception):
    """Ngoại lệ khi người dùng hủy tác vụ tải."""


@dataclass
class MediaInfo:
    url: str
    title: str
    uploader: str = ""
    duration_seconds: int = 0
    platform: str = ""
    thumbnail_url: str = ""
    available_heights: List[int] = field(default_factory=list)


@dataclass
class DownloadProgress:
    percent: float = 0.0
    speed_text: str = ""
    eta_text: str = ""
    status_text: str = ""


@dataclass
class DownloadResult:
    title: str
    url: str
    file_path: str
    file_size_bytes: int
    quality: str
    platform: str
    used_aria2c: bool


def _format_bytes_speed(speed: Optional[float]) -> str:
    if not speed or speed <= 0:
        return ""
    units = ["B/s", "KB/s", "MB/s", "GB/s"]
    val = float(speed)
    for unit in units:
        if val < 1024.0:
            return f"{val:.1f} {unit}"
        val /= 1024.0
    return f"{val:.1f} TB/s"


def _format_eta(seconds: Optional[float]) -> str:
    if seconds is None or seconds < 0:
        return ""
    s = int(seconds)
    m, s = divmod(s, 60)
    h, m = divmod(m, 60)
    if h:
        return f"{h:d}:{m:02d}:{s:02d}"
    return f"{m:02d}:{s:02d}"


def format_duration(seconds: int) -> str:
    if not seconds or seconds <= 0:
        return "--:--"
    m, s = divmod(int(seconds), 60)
    h, m = divmod(m, 60)
    if h:
        return f"{h:d}:{m:02d}:{s:02d}"
    return f"{m:02d}:{s:02d}"


def _build_format_sort(quality_key: str) -> List[str]:
    """Sắp xếp format yt-dlp: LUÔN ưu tiên ĐÚNG độ phân giải cao nhất TRƯỚC, rồi mới tới codec."""
    key = (quality_key or "1080p").lower()
    if key in ("m4a", "mp3"):
        return ["abr", "asr"]
    if key == "best":
        return ["res", "vcodec:vp9.2", "vcodec:vp9", "vcodec:h264", "fps", "vbr", "abr"]
    height_map = {
        "4k": 2160,
        "2160p": 2160,
        "1440p": 1440,
        "1080p": 1080,
        "720p": 720,
        "480p": 480,
    }
    height = height_map.get(key, 1080)
    if height >= 1440:
        # Trên 2K/4K (YouTube không có H.264), ưu tiên độ phân giải trước -> VP9 cực nét
        return [f"res:{height}", "vcodec:vp9.2", "vcodec:vp9", "vcodec:h264", "fps", "vbr", "abr"]
    return [f"res:{height}", "vcodec:h264", "vcodec:vp9", "fps", "vbr", "abr"]


def _build_format_selector(quality_key: str) -> str:
    """Chọn đúng độ phân giải yêu cầu, tránh bug avc1 1080p chặn mất 4K/2K VP9 trên YouTube.

    Tải trực tiếp luồng gốc (không encode lại) nên giữ nguyên tốc độ tối đa.
    """
    key = (quality_key or "1080p").lower()
    if key == "m4a":
        return "bestaudio[ext=m4a]/bestaudio/best"
    if key == "mp3":
        return "bestaudio/best"
    if key == "best":
        # KHÔNG đặt vcodec^=avc1 lên đầu vì YouTube chỉ có avc1 đến 1080p -> sẽ mất 4K/2K!
        return (
            "bestvideo[vcodec^=vp09]+bestaudio[ext=m4a]/"
            "bestvideo[vcodec^=vp9]+bestaudio[ext=m4a]/"
            "bestvideo+bestaudio[ext=m4a]/"
            "bestvideo+bestaudio/best"
        )
    height_map = {
        "4k": 2160,
        "2160p": 2160,
        "1440p": 1440,
        "1080p": 1080,
        "720p": 720,
        "480p": 480,
    }
    height = height_map.get(key, 1080)
    if height >= 1440:
        return (
            f"bestvideo[height<={height}][vcodec^=vp09]+bestaudio[ext=m4a]/"
            f"bestvideo[height<={height}][vcodec^=vp9]+bestaudio[ext=m4a]/"
            f"bestvideo[height<={height}]+bestaudio[ext=m4a]/"
            f"bestvideo[height<={height}]+bestaudio/"
            f"best[height<={height}]/best"
        )
    return (
        f"bestvideo[height<={height}][vcodec^=avc1]+bestaudio[ext=m4a]/"
        f"bestvideo[height<={height}][vcodec^=avc1]+bestaudio/"
        f"bestvideo[height<={height}][vcodec^=vp09]+bestaudio[ext=m4a]/"
        f"bestvideo[height<={height}][vcodec^=vp9]+bestaudio[ext=m4a]/"
        f"bestvideo[height<={height}]+bestaudio/"
        f"best[height<={height}]/best"
    )


def _describe_actual_quality(info: dict, quality_key: str) -> str:
    key = (quality_key or "").lower()
    if key in ("mp3", "m4a"):
        return key.upper()
    height = info.get("height")
    vcodec = str(info.get("vcodec") or "").lower()
    codec_label = ""
    if vcodec.startswith("avc"):
        codec_label = "H.264"
    elif vcodec.startswith("vp9") or vcodec.startswith("vp09"):
        codec_label = "VP9"
    elif vcodec.startswith("av01"):
        codec_label = "AV1"
    if height:
        return f"{height}p • {codec_label}" if codec_label else f"{height}p"
    return key.upper() or "VIDEO"


def strip_playlist_params(url: str) -> str:
    """Cắt bỏ tham số playlist (list, index, start_radio) khi tải 1 video YouTube lẻ."""
    try:
        parsed = urlparse(url)
        host = (parsed.hostname or "").lower().rstrip(".")
        if not (host == "youtu.be" or host == "youtube.com" or host.endswith(".youtube.com")):
            return url
        if not parsed.query:
            return url
        qs = parse_qs(parsed.query, keep_blank_values=True)
        removed = False
        for key in ("list", "index", "start_radio", "playnext"):
            if key in qs:
                qs.pop(key, None)
                removed = True
        if not removed:
            return url
        new_query = urlencode(qs, doseq=True)
        return urlunparse(parsed._replace(query=new_query))
    except Exception:
        return url


def _extract_youtube_video_id(url: str) -> Optional[str]:
    try:
        parsed = urlparse(url)
        host = (parsed.hostname or "").lower().rstrip(".")
        if host == "youtu.be":
            vid = (parsed.path or "").strip("/").split("/")[0]
            return vid if vid else None
        if host == "youtube.com" or host.endswith(".youtube.com"):
            qs = parse_qs(parsed.query or "")
            v = qs.get("v")
            if v and v[0]:
                return v[0]
            parts = [p for p in (parsed.path or "").split("/") if p]
            if len(parts) >= 2 and parts[0] in ("shorts", "live", "embed"):
                return parts[1]
    except Exception:
        pass
    return None


def _cleanup_partial_files(out_dir: Path, video_id: Optional[str]) -> None:
    """Dọn sạch các file tạm tải dở (.part, .ytdl, .aria2, .temp) của đúng video vừa hủy."""
    if not video_id or not out_dir.is_dir():
        return
    marker = f"[{video_id}]"
    temp_suffixes = (".part", ".ytdl", ".aria2", ".temp")
    try:
        for entry in out_dir.iterdir():
            if not entry.is_file():
                continue
            if not is_path_within(out_dir, entry):
                continue
            name = entry.name
            if marker not in name:
                continue
            if name.endswith(temp_suffixes) or ".part-" in name:
                try:
                    entry.unlink()
                except Exception:
                    pass
    except Exception:
        pass


def is_playlist_url(url: str) -> bool:
    """Trả True chỉ với Playlist hữu hạn thật; bỏ qua YouTube Mix/Radio vô hạn (list=RD...)."""
    try:
        parsed = urlparse(url)
        if "/playlist" in (parsed.path or "").lower():
            return True
        qs = parse_qs(parsed.query or "")
        list_vals = qs.get("list") or []
        if not list_vals:
            return False
        list_id = str(list_vals[0]).strip()
        # YouTube Mix / Auto-Radio luôn có list=RD... hoặc start_radio=1
        if list_id.upper().startswith("RD") or qs.get("start_radio"):
            return False
        return True
    except Exception:
        return False


def fetch_playlist_entries(raw_url: str, *, max_items: int = 200) -> Tuple[str, List[dict]]:
    """Lấy nhanh danh sách video trong Playlist (extract_flat) không tải file."""
    ok, url, reason = validate_url(raw_url, require_allowed_domain=False)
    if not ok:
        raise ValueError(reason)

    opts = _base_ydl_opts(allow_playlists=True)
    opts["skip_download"] = True
    opts["extract_flat"] = "in_playlist"
    opts["playlistend"] = max(1, min(500, int(max_items)))

    with yt_dlp.YoutubeDL(opts) as ydl:
        info = ydl.extract_info(url, download=False)

    if not info:
        raise RuntimeError("Không đọc được danh sách phát này.")

    playlist_title = sanitize_filename(str(info.get("title") or "Playlist").strip())
    raw_entries = info.get("entries") or []
    entries: List[dict] = []
    for idx, entry in enumerate(raw_entries, start=1):
        if not entry:
            continue
        entry_url = entry.get("url") or entry.get("webpage_url") or ""
        if entry_url and not entry_url.startswith("http"):
            vid_id = entry.get("id") or entry_url
            entry_url = f"https://www.youtube.com/watch?v={vid_id}"
        if not entry_url:
            continue
        title = str(entry.get("title") or f"Tap {idx:02d}").strip()
        entries.append({"url": entry_url, "title": f"{idx:02d}. {title}"})

    if not entries:
        raise RuntimeError("Danh sách phát trống hoặc không truy cập được.")
    return playlist_title, entries
def _is_youtube_url(url: str) -> bool:
    host = (urlparse(url).hostname or "").lower().rstrip(".")
    return (
        host == "youtu.be"
        or host == "youtube.com"
        or host.endswith(".youtube.com")
    )


def _base_ydl_opts(*, allow_playlists: bool = False) -> dict:
    """Tùy chọn nền an toàn + tối ưu tốc độ cho yt-dlp (tắt exec, giữ SSL)."""
    opts: dict = {
        "quiet": True,
        "no_warnings": True,
        "no_color": True,
        "noplaylist": not allow_playlists,
        "nocheckcertificate": False,
        "ignoreerrors": False,
        "restrictfilenames": False,
        "windowsfilenames": True,
        # Tăng tốc tải phân đoạn & tránh bị bóp băng thông chunk nhỏ
        "concurrent_fragment_downloads": 8,
        "http_chunk_size": 10 * 1024 * 1024,  # 10 MB/chunk
        "buffersize": 1024 * 1024,            # 1 MB buffer
        "retries": 3,
        "fragment_retries": 3,
        "socket_timeout": 15,
    }
    # Dùng deno hoặc node (ưu tiên deno nếu đặt sẵn trong bin/) + EJS solver để vượt
    # n-challenge của YouTube, khắc phục lỗi HTTP 403 Forbidden trên mọi máy Windows.
    deno_path = find_deno()
    node_path = find_node()
    if deno_path:
        opts["js_runtimes"] = {"deno": {"path": deno_path}}
        opts["remote_components"] = ["ejs:github"]
    elif node_path:
        opts["js_runtimes"] = {"node": {"path": node_path}}
        opts["remote_components"] = ["ejs:github"]
    return opts


def fetch_media_info(raw_url: str, *, allow_playlists: bool = False) -> MediaInfo:
    """Phân tích thông tin video (không tải file)."""
    ok, url, reason = validate_url(raw_url, require_allowed_domain=False)
    if not ok:
        raise ValueError(reason)

    opts = _base_ydl_opts(allow_playlists=allow_playlists)
    opts["skip_download"] = True

    with yt_dlp.YoutubeDL(opts) as ydl:
        info = ydl.extract_info(url, download=False)

    if not info:
        raise RuntimeError("Không lấy được thông tin từ đường link này.")

    # Nếu là playlist nhưng chỉ muốn lấy mục đầu
    if "entries" in info and info["entries"]:
        first = next((e for e in info["entries"] if e), None)
        if first:
            info = first

    heights = sorted(
        {
            int(f["height"])
            for f in (info.get("formats") or [])
            if f.get("height") and f.get("vcodec") not in (None, "none")
        },
        reverse=True,
    )

    return MediaInfo(
        url=url,
        title=str(info.get("title") or "Video").strip(),
        uploader=str(info.get("uploader") or info.get("channel") or "").strip(),
        duration_seconds=int(info.get("duration") or 0),
        platform=str(info.get("extractor_key") or info.get("extractor") or "").strip(),
        thumbnail_url=str(info.get("thumbnail") or "").strip(),
        available_heights=heights,
    )


def _locate_output_file(out_dir: Path, prepared_path: Optional[Path], quality_key: str) -> Path:
    if prepared_path:
        if prepared_path.is_file() and is_path_within(out_dir, prepared_path):
            return prepared_path
        if quality_key == "mp3":
            mp3_cand = prepared_path.with_suffix(".mp3")
            if mp3_cand.is_file() and is_path_within(out_dir, mp3_cand):
                return mp3_cand
        if quality_key == "m4a":
            m4a_cand = prepared_path.with_suffix(".m4a")
            if m4a_cand.is_file() and is_path_within(out_dir, m4a_cand):
                return m4a_cand
        mp4_cand = prepared_path.with_suffix(".mp4")
        if mp4_cand.is_file() and is_path_within(out_dir, mp4_cand):
            return mp4_cand
        mkv_cand = prepared_path.with_suffix(".mkv")
        if mkv_cand.is_file() and is_path_within(out_dir, mkv_cand):
            return mkv_cand

    # Fallback: tìm file mới nhất trong out_dir
    files = [p for p in out_dir.iterdir() if p.is_file() and not p.name.endswith((".part", ".ytdl", ".aria2"))]
    if files:
        files.sort(key=lambda p: p.stat().st_mtime, reverse=True)
        return files[0]
    raise FileNotFoundError("Không tìm thấy file sau khi tải.")


def _run_download_once(
    *,
    url: str,
    quality_key: str,
    out_dir: Path,
    use_aria2c: bool,
    aria2c_path: Optional[str],
    aria2c_connections: int,
    ffmpeg_path: Optional[str],
    allow_playlists: bool,
    cancel_event: threading.Event,
    on_progress: Optional[Callable[[DownloadProgress], None]],
) -> DownloadResult:
    opts = _base_ydl_opts(allow_playlists=allow_playlists)
    opts["format"] = _build_format_selector(quality_key)
    opts["format_sort"] = _build_format_sort(quality_key)
    opts["outtmpl"] = str(out_dir / "%(title).100B [%(id)s].%(ext)s")

    if ffmpeg_path:
        opts["ffmpeg_location"] = str(Path(ffmpeg_path).parent)

    if quality_key == "mp3":
        opts["postprocessors"] = [
            {
                "key": "FFmpegExtractAudio",
                "preferredcodec": "mp3",
                "preferredquality": "192",
            }
        ]
        # Cho phép ffmpeg dùng đa nhân CPU để tăng tốc chuyển đổi MP3
        opts["postprocessor_args"] = {"ExtractAudio": ["-threads", "0"]}
    elif quality_key == "m4a":
        # Remux trực tiếp không encode lại -> gần như tức thì (1 giây!)
        opts["postprocessors"] = [
            {
                "key": "FFmpegExtractAudio",
                "preferredcodec": "m4a",
            }
        ]
    else:
        opts["merge_output_format"] = "mp4"

    actually_using_aria2c = bool(use_aria2c and aria2c_path)
    if actually_using_aria2c and aria2c_path:
        conns = max(1, min(16, int(aria2c_connections)))
        opts["external_downloader"] = aria2c_path
        # Chỉ dùng các cờ tăng tốc an toàn; KHÔNG bật RPC, KHÔNG tắt SSL.
        opts["external_downloader_args"] = {
            "default": [
                f"-x{conns}",
                f"-s{conns}",
                "-k1M",
                "--file-allocation=none",
                "--max-tries=3",
                "--retry-wait=2",
                "--enable-rpc=false",
            ]
        }

    final_filename: dict[str, Optional[str]] = {"path": None}
    last_emit = {"ts": 0.0}

    def progress_hook(d: dict) -> None:
        if cancel_event.is_set():
            raise DownloadCancelled("Đã hủy theo yêu cầu người dùng.")
        status = d.get("status")
        if status == "downloading":
            now = time.monotonic()
            # Throttle UI updates (~10 Hz) để không làm nghẽn Tkinter khi tải nhanh
            if now - last_emit["ts"] < 0.1:
                return
            last_emit["ts"] = now
            total = d.get("total_bytes") or d.get("total_bytes_estimate") or 0
            downloaded = d.get("downloaded_bytes") or 0
            pct = (downloaded / total * 100.0) if total else 0.0
            if on_progress:
                on_progress(
                    DownloadProgress(
                        percent=max(0.0, min(100.0, pct)),
                        speed_text=_format_bytes_speed(d.get("speed")),
                        eta_text=_format_eta(d.get("eta")),
                        status_text="Đang tải (aria2c)" if actually_using_aria2c else "Đang tải (đa luồng)",
                    )
                )
        elif status == "finished":
            last_emit["ts"] = 0.0
            final_filename["path"] = d.get("filename")
            if on_progress:
                if quality_key == "mp3":
                    msg = "Đang nén sang MP3 bằng ffmpeg (file dài mất 30–120s)..."
                elif quality_key == "m4a":
                    msg = "Đang đóng gói M4A (siêu nhanh)..."
                else:
                    msg = "Đang ghép hình + tiếng bằng ffmpeg..."
                on_progress(
                    DownloadProgress(
                        percent=99.0,
                        speed_text="",
                        eta_text="",
                        status_text=msg,
                    )
                )

    opts["progress_hooks"] = [progress_hook]

    with yt_dlp.YoutubeDL(opts) as ydl:
        info = ydl.extract_info(url, download=True)
        if not info:
            raise RuntimeError("yt-dlp không trả về kết quả tải.")
        if "entries" in info and info["entries"]:
            info = next((e for e in info["entries"] if e), info)
        prepared = None
        if final_filename["path"]:
            prepared = Path(final_filename["path"])
        else:
            try:
                prepared = Path(ydl.prepare_filename(info))
            except Exception:
                prepared = None

    output_file = _locate_output_file(out_dir, prepared, quality_key)
    safe_title = sanitize_filename(str(info.get("title") or output_file.stem))
    size_bytes = output_file.stat().st_size if output_file.exists() else 0
    actual_quality = _describe_actual_quality(info, quality_key)

    return DownloadResult(
        title=safe_title,
        url=url,
        file_path=str(output_file),
        file_size_bytes=size_bytes,
        quality=actual_quality,
        platform=str(info.get("extractor_key") or info.get("extractor") or "").strip(),
        used_aria2c=actually_using_aria2c,
    )


def download_media(
    raw_url: str,
    *,
    quality_key: str,
    output_dir: str | Path,
    use_aria2c: bool = True,
    aria2c_connections: int = 8,
    allow_playlists: bool = False,
    cancel_event: Optional[threading.Event] = None,
    on_progress: Optional[Callable[[DownloadProgress], None]] = None,
) -> DownloadResult:
    """Tải video/MP3 an toàn. Nếu aria2c lỗi sẽ tự fallback về luồng gốc yt-dlp."""
    ok, url, reason = validate_url(raw_url, require_allowed_domain=False)
    if not ok:
        raise ValueError(reason)

    if not allow_playlists:
        url = strip_playlist_params(url)

    video_id = _extract_youtube_video_id(url)
    out_dir = ensure_safe_output_dir(output_dir)
    event = cancel_event or threading.Event()
    ffmpeg_path = find_ffmpeg()

    # YouTube dùng luồng gốc yt-dlp (10 MB chunk + 8 fragment đồng thời) nhanh hơn
    # và báo %, tốc độ, ETA theo thời gian thực (aria2c không báo hook cho yt-dlp
    # và dễ bị YouTube chậm/từ chối phải retry lại từ đầu).
    should_use_aria2c = bool(use_aria2c and not _is_youtube_url(url))
    aria2c_path = find_aria2c() if should_use_aria2c else None

    if on_progress:
        on_progress(
            DownloadProgress(
                percent=0.0,
                speed_text="",
                eta_text="",
                status_text="Đang kết nối & chọn luồng tốt nhất...",
            )
        )

    if should_use_aria2c and aria2c_path:
        try:
            return _run_download_once(
                url=url,
                quality_key=quality_key,
                out_dir=out_dir,
                use_aria2c=True,
                aria2c_path=aria2c_path,
                aria2c_connections=aria2c_connections,
                ffmpeg_path=ffmpeg_path,
                allow_playlists=allow_playlists,
                cancel_event=event,
                on_progress=on_progress,
            )
        except DownloadCancelled:
            _cleanup_partial_files(out_dir, video_id)
            raise
        except Exception:
            if event.is_set():
                _cleanup_partial_files(out_dir, video_id)
                raise DownloadCancelled("Đã hủy theo yêu cầu người dùng.")
            if on_progress:
                on_progress(
                    DownloadProgress(
                        percent=0.0,
                        speed_text="",
                        eta_text="",
                        status_text="aria2c không tương thích, đang chuyển sang tải gốc...",
                    )
                )

    try:
        return _run_download_once(
            url=url,
            quality_key=quality_key,
            out_dir=out_dir,
            use_aria2c=False,
            aria2c_path=None,
            aria2c_connections=aria2c_connections,
            ffmpeg_path=ffmpeg_path,
            allow_playlists=allow_playlists,
            cancel_event=event,
            on_progress=on_progress,
        )
    except DownloadCancelled:
        _cleanup_partial_files(out_dir, video_id)
        raise
