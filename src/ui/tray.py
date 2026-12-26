"""Quản lý biểu tượng khay hệ thống (System Tray) bằng pystray."""

from __future__ import annotations

import threading
from pathlib import Path
from typing import Callable, Optional

from PIL import Image, ImageDraw
import pystray

from core import APP_NAME


def _load_or_create_icon(icon_path: Optional[Path]) -> Image.Image:
    if icon_path and icon_path.is_file():
        try:
            return Image.open(icon_path).convert("RGBA")
        except Exception:
            pass
    img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    draw.rounded_rectangle([4, 4, 60, 60], radius=14, fill=(37, 99, 235, 255))
    draw.polygon([(32, 46), (18, 28), (27, 28), (27, 16), (37, 16), (37, 28), (46, 28)], fill=(255, 255, 255, 255))
    return img


class SystemTray:
    def __init__(
        self,
        *,
        icon_path: Optional[Path],
        on_show: Callable[[], None],
        on_toggle_clipboard: Callable[[], None],
        is_clipboard_enabled: Callable[[], bool],
        on_quit: Callable[[], None],
    ) -> None:
        self._icon_path = icon_path
        self._on_show = on_show
        self._on_toggle_clipboard = on_toggle_clipboard
        self._is_clipboard_enabled = is_clipboard_enabled
        self._on_quit = on_quit
        self._icon: Optional[pystray.Icon] = None
        self._thread: Optional[threading.Thread] = None

    def start(self) -> None:
        if self._icon is not None:
            return
        image = _load_or_create_icon(self._icon_path)
        menu = pystray.Menu(
            pystray.MenuItem(f"Mở {APP_NAME}", lambda icon, item: self._on_show(), default=True),
            pystray.MenuItem(
                "Tự bắt link Clipboard",
                lambda icon, item: self._on_toggle_clipboard(),
                checked=lambda item: self._is_clipboard_enabled(),
            ),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Thoát hoàn toàn", lambda icon, item: self._on_quit()),
        )
        self._icon = pystray.Icon(APP_NAME, image, f"{APP_NAME} — Fast Video Downloader", menu)
        self._thread = threading.Thread(target=self._icon.run, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        icon = self._icon
        self._icon = None
        if icon is not None:
            try:
                icon.stop()
            except Exception:
                pass
