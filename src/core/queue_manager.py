"""Hàng đợi tải đa luồng cho VeloGet."""

from __future__ import annotations

import itertools
import re
import threading
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional

_ANSI_ESCAPE_RE = re.compile(r"\x1b\[[0-9;]*m")

from .config import AppConfig
from .downloader import DownloadCancelled, DownloadProgress, DownloadResult, download_media
from .history import HistoryStore


@dataclass
class QueueTask:
    task_id: int
    url: str
    title: str
    quality_key: str
    output_dir: str
    status: str = "Chờ tải"  # "Chờ tải" | "Đang tải" | "Hoàn tất" | "Đã hủy" | "Lỗi"
    percent: float = 0.0
    speed_text: str = ""
    eta_text: str = ""
    detail_text: str = ""
    file_path: str = ""
    cancel_event: threading.Event = field(default_factory=threading.Event, repr=False)


class DownloadQueueManager:
    def __init__(
        self,
        config: AppConfig,
        history: HistoryStore,
        on_update: Callable[[List[QueueTask]], None],
        on_complete: Optional[Callable[[DownloadResult], None]] = None,
    ) -> None:
        self._config = config
        self._history = history
        self._on_update = on_update
        self._on_complete = on_complete
        self._lock = threading.Lock()
        self._id_gen = itertools.count(1)
        self._tasks: List[QueueTask] = []
        self._active_workers: Dict[int, threading.Thread] = {}

    def add_task(
        self,
        *,
        url: str,
        title: str,
        quality_key: str,
        output_dir: Optional[str] = None,
    ) -> QueueTask:
        task = QueueTask(
            task_id=next(self._id_gen),
            url=url,
            title=title or url,
            quality_key=quality_key,
            output_dir=output_dir or self._config.download_dir,
        )
        with self._lock:
            self._tasks.insert(0, task)
        self._notify()
        self._schedule()
        return task

    def cancel_task(self, task_id: int) -> None:
        with self._lock:
            for task in self._tasks:
                if task.task_id == task_id and task.status in ("Chờ tải", "Đang tải"):
                    task.cancel_event.set()
                    if task.status == "Chờ tải":
                        task.status = "Đã hủy"
                        task.detail_text = "Đã hủy"
        self._notify()

    def clear_finished(self) -> None:
        with self._lock:
            self._tasks = [t for t in self._tasks if t.status in ("Chờ tải", "Đang tải")]
        self._notify()

    def cancel_all(self) -> None:
        with self._lock:
            for task in self._tasks:
                if task.status in ("Chờ tải", "Đang tải"):
                    task.cancel_event.set()
                    if task.status == "Chờ tải":
                        task.status = "Đã hủy"
        self._notify()

    def get_tasks_snapshot(self) -> List[QueueTask]:
        with self._lock:
            return list(self._tasks)

    def _schedule(self) -> None:
        max_workers = max(1, min(4, self._config.max_concurrent_downloads))
        to_start: List[QueueTask] = []
        with self._lock:
            running = len(self._active_workers)
            available = max_workers - running
            if available <= 0:
                return
            # Lấy các task chờ cũ nhất trước (cuối list)
            waiting = [t for t in reversed(self._tasks) if t.status == "Chờ tải" and not t.cancel_event.is_set()]
            for task in waiting[:available]:
                task.status = "Đang tải"
                task.detail_text = "Đang khởi tạo..."
                to_start.append(task)

        for task in to_start:
            worker = threading.Thread(target=self._run_task, args=(task,), daemon=True)
            with self._lock:
                self._active_workers[task.task_id] = worker
            worker.start()

        if to_start:
            self._notify()

    def _run_task(self, task: QueueTask) -> None:
        def on_progress(p: DownloadProgress) -> None:
            with self._lock:
                task.percent = p.percent
                task.speed_text = p.speed_text
                task.eta_text = p.eta_text
                task.detail_text = p.status_text
            self._notify()

        try:
            result = download_media(
                task.url,
                quality_key=task.quality_key,
                output_dir=task.output_dir,
                use_aria2c=self._config.use_aria2c,
                aria2c_connections=self._config.aria2c_connections,
                # Mỗi dòng trong Danh sách tải LUÔN chỉ tải đúng 1 video duy nhất.
                # Tải Playlist đã được tách sẵn từng dòng từ trước.
                allow_playlists=False,
                cancel_event=task.cancel_event,
                on_progress=on_progress,
            )
            with self._lock:
                task.title = result.title or task.title
                task.quality_key = result.quality or task.quality_key
                task.file_path = result.file_path
                task.percent = 100.0
                task.speed_text = ""
                task.eta_text = ""
                task.status = "Hoàn tất"
                engine_tag = "aria2c" if result.used_aria2c else "yt-dlp"
                task.detail_text = f"Xong ({engine_tag})"

            self._history.add(
                title=result.title,
                url=result.url,
                quality=result.quality,
                file_path=result.file_path,
                file_size_bytes=result.file_size_bytes,
                platform=result.platform,
                used_aria2c=result.used_aria2c,
            )
            if self._on_complete:
                self._on_complete(result)
        except DownloadCancelled:
            with self._lock:
                task.status = "Đã hủy"
                task.speed_text = ""
                task.eta_text = ""
                task.detail_text = "Đã hủy"
        except Exception as exc:
            clean_err = _ANSI_ESCAPE_RE.sub("", str(exc)).strip()
            with self._lock:
                task.status = "Lỗi"
                task.speed_text = ""
                task.eta_text = ""
                task.detail_text = clean_err[:140]
        finally:
            with self._lock:
                self._active_workers.pop(task.task_id, None)
            self._notify()
            self._schedule()

    def _notify(self) -> None:
        self._on_update(self.get_tasks_snapshot())
