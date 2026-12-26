"""Popup gọn kiểu IDM ở góc màn hình khi bắt được link video từ Clipboard."""

from __future__ import annotations

from typing import Callable
from urllib.parse import urlparse

import customtkinter as ctk

from core import APP_NAME
from core.downloader import QUALITY_KEY_TO_LABEL, QUALITY_LABEL_TO_KEY, QUALITY_PRESETS


def _short_url(url: str) -> str:
    try:
        p = urlparse(url)
        host = (p.hostname or "").replace("www.", "")
        path = (p.path or "") + (f"?{p.query}" if p.query else "")
        text = f"{host}{path}"
    except Exception:
        text = url
    return text if len(text) <= 58 else text[:55] + "..."


class ClipboardPopup(ctk.CTkToplevel):
    def __init__(
        self,
        master: ctk.CTk,
        url: str,
        default_quality_key: str,
        on_download: Callable[[str, str], None],
        on_dismiss: Callable[[str], None],
        heading_text: str = "Tải video từ Clipboard",
    ) -> None:
        super().__init__(master)
        self._url = url
        self._on_download = on_download
        self._on_dismiss = on_dismiss

        self.title(APP_NAME)
        self.resizable(False, False)
        self.attributes("-topmost", True)
        self.protocol("WM_DELETE_WINDOW", self._dismiss)

        card = ctk.CTkFrame(
            self,
            corner_radius=10,
            fg_color=("#FFFFFF", "#1E293B"),
            border_width=1,
            border_color=("#CBD5E1", "#334155"),
        )
        card.pack(fill="both", expand=True, padx=8, pady=8)

        inner = ctk.CTkFrame(card, fg_color="transparent")
        inner.pack(fill="both", expand=True, padx=14, pady=12)

        ctk.CTkLabel(
            inner,
            text=heading_text,
            font=ctk.CTkFont(size=13, weight="bold"),
            anchor="w",
        ).pack(fill="x", pady=(0, 2))

        ctk.CTkLabel(
            inner,
            text=_short_url(url),
            font=ctk.CTkFont(size=11),
            text_color=("#64748B", "#94A3B8"),
            anchor="w",
        ).pack(fill="x", pady=(0, 10))

        controls = ctk.CTkFrame(inner, fg_color="transparent")
        controls.pack(fill="x")

        labels = [label for label, _ in QUALITY_PRESETS]
        default_label = QUALITY_KEY_TO_LABEL.get(default_quality_key, labels[3])
        self._quality_var = ctk.StringVar(value=default_label)
        ctk.CTkOptionMenu(
            controls,
            values=labels,
            variable=self._quality_var,
            width=165,
            height=32,
            corner_radius=6,
            fg_color="#2563EB",
            button_color="#1D4ED8",
            button_hover_color="#1E40AF",
        ).pack(side="left")

        ctk.CTkButton(
            controls,
            text="Tải ngay",
            width=96,
            height=32,
            corner_radius=6,
            font=ctk.CTkFont(size=12, weight="bold"),
            fg_color="#2563EB",
            hover_color="#1D4ED8",
            command=self._download,
        ).pack(side="right")

        ctk.CTkButton(
            controls,
            text="Bỏ qua",
            width=76,
            height=32,
            corner_radius=6,
            fg_color=("#E2E8F0", "#334155"),
            hover_color=("#CBD5E1", "#475569"),
            text_color=("#1E293B", "#F1F5F9"),
            command=self._dismiss,
        ).pack(side="right", padx=(8, 6))

        # Tự tính kích thước theo DPI Windows (không bao giờ bị cắt mất nút)
        self.update_idletasks()
        w = max(410, self.winfo_reqwidth())
        h = max(136, self.winfo_reqheight())
        screen_w = self.winfo_screenwidth()
        screen_h = self.winfo_screenheight()
        pos_x = max(20, screen_w - w - 24)
        pos_y = max(20, screen_h - h - 72)
        self.geometry(f"{w}x{h}+{pos_x}+{pos_y}")

        self.after(20000, self._safe_timeout_close)
        self.lift()

    def _download(self) -> None:
        quality_key = QUALITY_LABEL_TO_KEY.get(self._quality_var.get(), "1080p")
        self._on_download(self._url, quality_key)
        self.destroy()

    def _dismiss(self) -> None:
        self._on_dismiss(self._url)
        self.destroy()

    def _safe_timeout_close(self) -> None:
        if self.winfo_exists():
            self._dismiss()
