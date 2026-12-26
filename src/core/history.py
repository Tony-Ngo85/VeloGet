"""Lưu/đọc lịch sử tải (chỉ lưu các video hợp lệ đã tải thành công)."""

from __future__ import annotations

import json
import threading
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path
from typing import List

from .config import get_data_dir

MAX_HISTORY_ITEMS = 200


@dataclass
class HistoryItem:
    title: str
    url: str
    quality: str
    file_path: str
    file_size_bytes: int
    downloaded_at: str
    platform: str = ""
    used_aria2c: bool = False


class HistoryStore:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._path: Path = get_data_dir() / "history.json"

    def load(self) -> List[HistoryItem]:
        with self._lock:
            if not self._path.exists():
                return []
            try:
                raw = json.loads(self._path.read_text(encoding="utf-8"))
                if not isinstance(raw, list):
                    return []
                allowed = HistoryItem.__dataclass_fields__.keys()
                items: List[HistoryItem] = []
                for entry in raw:
                    if isinstance(entry, dict):
                        filtered = {k: v for k, v in entry.items() if k in allowed}
                        if "title" in filtered and "url" in filtered and "file_path" in filtered:
                            filtered.setdefault("quality", "")
                            filtered.setdefault("file_size_bytes", 0)
                            filtered.setdefault("downloaded_at", "")
                            items.append(HistoryItem(**filtered))
                return items
            except Exception:
                return []

    def add(
        self,
        *,
        title: str,
        url: str,
        quality: str,
        file_path: str,
        file_size_bytes: int,
        platform: str = "",
        used_aria2c: bool = False,
    ) -> HistoryItem:
        item = HistoryItem(
            title=title,
            url=url,
            quality=quality,
            file_path=file_path,
            file_size_bytes=max(0, int(file_size_bytes)),
            downloaded_at=datetime.now().strftime("%Y-%m-%d %H:%M"),
            platform=platform,
            used_aria2c=used_aria2c,
        )
        items = self.load()
        items.insert(0, item)
        items = items[:MAX_HISTORY_ITEMS]
        self._save(items)
        return item

    def clear(self) -> None:
        self._save([])

    def _save(self, items: List[HistoryItem]) -> None:
        with self._lock:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            self._path.write_text(
                json.dumps([asdict(x) for x in items], indent=2, ensure_ascii=False),
                encoding="utf-8",
            )
