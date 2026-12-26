"""Quản lý cấu hình Portable (data/config.json) cho VeloGet."""

from __future__ import annotations

import json
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path


def get_app_root() -> Path:
    """Trả về thư mục gốc của ứng dụng (hỗ trợ cả chạy script và PyInstaller --onedir)."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parents[2]


def get_data_dir() -> Path:
    data_dir = get_app_root() / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    return data_dir


def get_default_download_dir() -> str:
    downloads = Path.home() / "Downloads" / "VeloGet"
    downloads.mkdir(parents=True, exist_ok=True)
    return str(downloads)


@dataclass
class AppConfig:
    download_dir: str = field(default_factory=get_default_download_dir)
    clipboard_watch_enabled: bool = True
    use_aria2c: bool = True
    aria2c_connections: int = 8
    max_concurrent_downloads: int = 2
    default_format: str = "1080p"
    theme_mode: str = "System"  # "System" | "Light" | "Dark"
    minimize_to_tray: bool = True
    allow_playlists: bool = False  # Mặc định False để chống spam tải hàng loạt
    start_with_windows: bool = False

    @classmethod
    def config_path(cls) -> Path:
        return get_data_dir() / "config.json"

    @classmethod
    def load(cls) -> "AppConfig":
        path = cls.config_path()
        if not path.exists():
            cfg = cls()
            cfg.save()
            return cfg
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(raw, dict):
                return cls()
            allowed = cls.__dataclass_fields__.keys()
            filtered = {k: v for k, v in raw.items() if k in allowed}
            cfg = cls(**filtered)
            cfg.max_concurrent_downloads = max(1, min(4, int(cfg.max_concurrent_downloads)))
            cfg.aria2c_connections = max(1, min(16, int(cfg.aria2c_connections)))
            if cfg.theme_mode not in ("System", "Light", "Dark"):
                cfg.theme_mode = "System"
            if not cfg.download_dir or not Path(cfg.download_dir).exists():
                cfg.download_dir = get_default_download_dir()
            return cfg
        except Exception:
            return cls()

    def save(self) -> None:
        path = self.config_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps(asdict(self), indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
