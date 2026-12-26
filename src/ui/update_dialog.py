"""Hộp thoại thông báo bản cập nhật mới luôn nổi trên cùng (topmost)."""

from __future__ import annotations

from typing import Callable

import customtkinter as ctk

from core import APP_NAME, APP_VERSION
from core.updater import AppUpdateInfo


class UpdateDialog(ctk.CTkToplevel):
    def __init__(
        self,
        master: ctk.CTk,
        info: AppUpdateInfo,
        on_update: Callable[[AppUpdateInfo], None],
        on_later: Callable[[], None],
    ) -> None:
        super().__init__(master)
        self._info = info
        self._on_update = on_update
        self._on_later = on_later

        self.title(f"{APP_NAME} — Có bản cập nhật mới")
        self.resizable(False, False)
        self.attributes("-topmost", True)
        self.protocol("WM_DELETE_WINDOW", self._later)

        card = ctk.CTkFrame(
            self,
            corner_radius=12,
            fg_color=("#FFFFFF", "#1E293B"),
            border_width=1,
            border_color=("#CBD5E1", "#334155"),
        )
        card.pack(fill="both", expand=True, padx=10, pady=10)

        inner = ctk.CTkFrame(card, fg_color="transparent")
        inner.pack(fill="both", expand=True, padx=18, pady=16)

        ctk.CTkLabel(
            inner,
            text=f"Có bản mới {APP_NAME} v{info.version}",
            font=ctk.CTkFont(size=16, weight="bold"),
            anchor="w",
        ).pack(fill="x", pady=(0, 4))

        ctk.CTkLabel(
            inner,
            text=f"Phiên bản hiện tại: v{APP_VERSION}  →  Mới nhất: v{info.version}",
            font=ctk.CTkFont(size=12),
            text_color=("#EA580C", "#FB923C"),
            anchor="w",
        ).pack(fill="x", pady=(0, 10))

        notes = (info.release_notes or "").strip()
        if len(notes) > 220:
            notes = notes[:217] + "..."
        desc = notes or "Tự động tải từ GitHub chính thức, kiểm tra mã bảo mật SHA256, cài đè giữ nguyên dữ liệu cũ và tự mở lại app."
        ctk.CTkLabel(
            inner,
            text=desc,
            font=ctk.CTkFont(size=11),
            text_color=("#475569", "#CBD5E1"),
            justify="left",
            wraplength=370,
            anchor="w",
        ).pack(fill="x", pady=(0, 14))

        btns = ctk.CTkFrame(inner, fg_color="transparent")
        btns.pack(fill="x")

        ctk.CTkButton(
            btns,
            text="Cập nhật ngay",
            width=136,
            height=34,
            corner_radius=7,
            font=ctk.CTkFont(size=12, weight="bold"),
            fg_color="#EA580C",
            hover_color="#C2410C",
            command=self._update,
        ).pack(side="right")

        ctk.CTkButton(
            btns,
            text="Để sau",
            width=92,
            height=34,
            corner_radius=7,
            fg_color=("#E2E8F0", "#334155"),
            hover_color=("#CBD5E1", "#475569"),
            text_color=("#0F172A", "#F8FAFC"),
            command=self._later,
        ).pack(side="right", padx=(0, 8))

        self.update_idletasks()
        w = max(410, self.winfo_reqwidth())
        h = max(168, self.winfo_reqheight())
        screen_w = self.winfo_screenwidth()
        screen_h = self.winfo_screenheight()
        pos_x = max(20, (screen_w - w) // 2)
        pos_y = max(20, (screen_h - h) // 2)
        self.geometry(f"{w}x{h}+{pos_x}+{pos_y}")
        self.lift()
        self.focus_force()

    def _update(self) -> None:
        self._on_update(self._info)
        self.destroy()

    def _later(self) -> None:
        self._on_later()
        self.destroy()
