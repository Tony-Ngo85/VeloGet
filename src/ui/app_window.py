"""Cửa sổ chính của VeloGet (Fast Video Downloader) dùng customtkinter."""

from __future__ import annotations

import os
import subprocess
import threading
from pathlib import Path
from tkinter import filedialog, messagebox
from typing import Dict, List, Optional

import customtkinter as ctk

from core import APP_NAME, APP_TAGLINE, APP_VERSION
from core.autostart import is_autostart_enabled, set_autostart
from core.bootstrap import ensure_runtime_tools, get_missing_components
from core.clipboard_watch import ClipboardWatcher
from core.config import AppConfig, get_app_root
from core.downloader import (
    QUALITY_KEY_TO_LABEL,
    QUALITY_LABEL_TO_KEY,
    QUALITY_PRESETS,
    MediaInfo,
    fetch_media_info,
    fetch_playlist_entries,
    format_duration,
    is_playlist_url,
    strip_playlist_params,
)
from core.history import HistoryItem, HistoryStore
from core.local_bridge import LocalBridgeServer
from core.queue_manager import DownloadQueueManager, QueueTask
from core.security import ensure_safe_output_dir, sanitize_filename, validate_url
from core.tools import get_tool_status
from core.updater import (
    AppUpdateInfo,
    check_for_app_update,
    download_and_verify_update,
    get_ytdlp_version,
    launch_installer,
    update_ytdlp,
)
from ui.tray import SystemTray
from ui.update_dialog import UpdateDialog


def _format_size(size_bytes: int) -> str:
    if not size_bytes or size_bytes <= 0:
        return "—"
    val = float(size_bytes)
    for unit in ("B", "KB", "MB", "GB"):
        if val < 1024.0:
            return f"{val:.1f} {unit}"
        val /= 1024.0
    return f"{val:.1f} TB"


class VeloGetApp(ctk.CTk):
    def __init__(self) -> None:
        super().__init__()
        self.config_data = AppConfig.load()
        ctk.set_appearance_mode(self.config_data.theme_mode)
        ctk.set_default_color_theme("blue")

        self.title(f"{APP_NAME} — {APP_TAGLINE}")
        self.geometry("860x580")
        self.minsize(760, 480)

        icon_path = get_app_root() / "assets" / "icon.ico"
        self._icon_path: Optional[Path] = icon_path if icon_path.is_file() else None
        self._icon_photo = None
        if self._icon_path:
            try:
                self.iconbitmap(str(self._icon_path))
            except Exception:
                pass
            try:
                from PIL import Image, ImageTk

                img = Image.open(self._icon_path).convert("RGBA").resize((64, 64), Image.Resampling.LANCZOS)
                self._icon_photo = ImageTk.PhotoImage(img)
                self.wm_iconphoto(True, self._icon_photo)
            except Exception:
                pass

        self.history_store = HistoryStore()
        self.tool_status = get_tool_status()
        self._last_info: Optional[MediaInfo] = None
        self._queue_widgets: Dict[int, dict] = {}
        self._available_update: Optional[AppUpdateInfo] = None
        self._prompted_update_versions: set[str] = set()
        self._update_dialog: Optional[UpdateDialog] = None

        self.queue_manager = DownloadQueueManager(
            config=self.config_data,
            history=self.history_store,
            on_update=lambda tasks: self.after(0, lambda t=tasks: self._render_queue(t)),
            on_complete=lambda res: self.after(0, self._refresh_history),
        )

        self.clipboard_watcher = ClipboardWatcher(
            read_clipboard=self.clipboard_get,
            on_video_url=self._on_clipboard_video_url,
            is_enabled=lambda: self.config_data.clipboard_watch_enabled,
        )

        self.tray = SystemTray(
            icon_path=self._icon_path,
            on_show=lambda: self.after(0, self._restore_window),
            on_toggle_clipboard=lambda: self.after(0, self._toggle_clipboard_from_tray),
            is_clipboard_enabled=lambda: self.config_data.clipboard_watch_enabled,
            on_quit=lambda: self.after(0, self._quit_app),
        )
        self.tray.start()

        self.bridge = LocalBridgeServer(
            on_url=lambda url, quality=None, is_playlist=False: self.after(
                0, lambda u=url, q=quality, pl=is_playlist: self._on_extension_video_url(u, q, pl)
            )
        )
        self.bridge.start()

        self.protocol("WM_DELETE_WINDOW", self._on_close_button)

        self._build_ui()
        self._refresh_history()
        self._update_status_badges()

        # Ghi nhận clipboard hiện tại rồi mới bắt đầu theo dõi
        self.clipboard_watcher.prime_current()
        self._schedule_clipboard_poll()
        self.after(700, self._check_bootstrap_tools)
        self.after(1000, self._schedule_periodic_update_check)

    # ------------------------------------------------------------------ UI Build
    def _build_ui(self) -> None:
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)

        # Header gọn, sắc nét
        header = ctk.CTkFrame(self, corner_radius=0, fg_color=("#FFFFFF", "#0F172A"), height=54)
        header.grid(row=0, column=0, sticky="ew")
        header.grid_columnconfigure(1, weight=1)

        title_frame = ctk.CTkFrame(header, fg_color="transparent")
        title_frame.grid(row=0, column=0, padx=16, pady=10, sticky="w")
        ctk.CTkLabel(
            title_frame,
            text=APP_NAME,
            font=ctk.CTkFont(size=20, weight="bold"),
            text_color=("#0F172A", "#F8FAFC"),
        ).pack(side="left")
        ctk.CTkLabel(
            title_frame,
            text=f"  v{APP_VERSION}",
            font=ctk.CTkFont(size=11),
            text_color=("#64748B", "#94A3B8"),
        ).pack(side="left", pady=(3, 0))

        self._badges_frame = ctk.CTkFrame(header, fg_color="transparent")
        self._badges_frame.grid(row=0, column=2, padx=16, pady=10, sticky="e")

        # Main Tabs (gọn, sát lề)
        self.tabview = ctk.CTkTabview(
            self,
            corner_radius=10,
            segmented_button_selected_color="#2563EB",
            segmented_button_selected_hover_color="#1D4ED8",
        )
        self.tabview.grid(row=1, column=0, padx=12, pady=(4, 10), sticky="nsew")

        self.tab_download = self.tabview.add("Tải xuống")
        self.tab_history = self.tabview.add("Lịch sử")
        self.tab_settings = self.tabview.add("Cài đặt")

        self._build_download_tab()
        self._build_history_tab()
        self._build_settings_tab()

    def _build_download_tab(self) -> None:
        tab = self.tab_download
        tab.grid_columnconfigure(0, weight=1)
        tab.grid_rowconfigure(3, weight=1)

        # Thanh nhập link gọn 1 hàng kiểu IDM
        input_card = ctk.CTkFrame(tab, corner_radius=10, fg_color=("#FFFFFF", "#1E293B"))
        input_card.grid(row=0, column=0, padx=6, pady=(4, 6), sticky="ew")
        input_card.grid_columnconfigure(0, weight=1)

        self.url_entry = ctk.CTkEntry(
            input_card,
            height=36,
            corner_radius=7,
            placeholder_text="Dán link YouTube, TikTok, Facebook, Instagram, X...",
            border_color=("#CBD5E1", "#334155"),
        )
        self.url_entry.grid(row=0, column=0, padx=(10, 6), pady=10, sticky="ew")
        self.url_entry.bind("<Return>", lambda _e: self._on_download_clicked())

        ctk.CTkButton(
            input_card,
            text="Dán",
            width=54,
            height=36,
            corner_radius=7,
            fg_color=("#E2E8F0", "#334155"),
            hover_color=("#CBD5E1", "#475569"),
            text_color=("#0F172A", "#F8FAFC"),
            command=self._paste_from_clipboard,
        ).grid(row=0, column=1, padx=(0, 6), pady=10)

        self.analyze_btn = ctk.CTkButton(
            input_card,
            text="Phân tích",
            width=82,
            height=36,
            corner_radius=7,
            fg_color=("#E2E8F0", "#334155"),
            hover_color=("#CBD5E1", "#475569"),
            text_color=("#0F172A", "#F8FAFC"),
            command=self._on_analyze_clicked,
        )
        self.analyze_btn.grid(row=0, column=2, padx=(0, 6), pady=10)

        quality_labels = [label for label, _ in QUALITY_PRESETS]
        default_label = QUALITY_KEY_TO_LABEL.get(self.config_data.default_format, quality_labels[3])
        self.quality_var = ctk.StringVar(value=default_label)
        self.quality_menu = ctk.CTkOptionMenu(
            input_card,
            values=quality_labels,
            variable=self.quality_var,
            width=148,
            height=36,
            corner_radius=7,
            fg_color=("#F1F5F9", "#0F172A"),
            text_color=("#0F172A", "#F8FAFC"),
            button_color=("#CBD5E1", "#334155"),
            button_hover_color=("#94A3B8", "#475569"),
        )
        self.quality_menu.grid(row=0, column=3, padx=(0, 6), pady=10)

        self.download_btn = ctk.CTkButton(
            input_card,
            text="Tải ngay",
            width=96,
            height=36,
            corner_radius=7,
            font=ctk.CTkFont(size=12, weight="bold"),
            fg_color="#2563EB",
            hover_color="#1D4ED8",
            command=self._on_download_clicked,
        )
        self.download_btn.grid(row=0, column=4, padx=(0, 10), pady=10)

        # Preview card — ẩn mặc định cho gọn, chỉ hiện sau khi bấm Phân tích
        self.preview_card = ctk.CTkFrame(tab, corner_radius=8, fg_color=("#EFF6FF", "#1E293B"))
        self.preview_card.grid_columnconfigure(0, weight=1)
        self.preview_title = ctk.CTkLabel(
            self.preview_card,
            text="",
            font=ctk.CTkFont(size=12, weight="bold"),
            anchor="w",
            wraplength=760,
        )
        self.preview_title.grid(row=0, column=0, padx=12, pady=(7, 1), sticky="ew")
        self.preview_meta = ctk.CTkLabel(
            self.preview_card,
            text="",
            font=ctk.CTkFont(size=11),
            text_color=("#475569", "#94A3B8"),
            anchor="w",
        )
        self.preview_meta.grid(row=1, column=0, padx=12, pady=(0, 7), sticky="ew")

        # Queue toolbar
        qbar = ctk.CTkFrame(tab, fg_color="transparent")
        qbar.grid(row=2, column=0, padx=8, pady=(2, 4), sticky="ew")
        qbar.grid_columnconfigure(1, weight=1)
        ctk.CTkLabel(qbar, text="Danh sách tải", font=ctk.CTkFont(size=13, weight="bold"), anchor="w").grid(
            row=0, column=0, padx=(0, 10), sticky="w"
        )
        self.status_hint = ctk.CTkLabel(
            qbar,
            text="Sẵn sàng",
            font=ctk.CTkFont(size=11),
            text_color=("#64748B", "#94A3B8"),
            anchor="w",
        )
        self.status_hint.grid(row=0, column=1, sticky="w")
        ctk.CTkButton(
            qbar,
            text="Mở thư mục",
            width=100,
            height=27,
            corner_radius=6,
            fg_color=("#E2E8F0", "#334155"),
            hover_color=("#CBD5E1", "#475569"),
            text_color=("#0F172A", "#F8FAFC"),
            command=self._open_download_dir,
        ).grid(row=0, column=2, padx=(0, 6))
        ctk.CTkButton(
            qbar,
            text="Dọn mục xong",
            width=106,
            height=27,
            corner_radius=6,
            fg_color=("#E2E8F0", "#334155"),
            hover_color=("#CBD5E1", "#475569"),
            text_color=("#0F172A", "#F8FAFC"),
            command=self.queue_manager.clear_finished,
        ).grid(row=0, column=3)

        # Scrollable queue list
        self.queue_scroll = ctk.CTkScrollableFrame(tab, corner_radius=10, fg_color=("#F1F5F9", "#0F172A"))
        self.queue_scroll.grid(row=3, column=0, padx=6, pady=(0, 4), sticky="nsew")
        self.queue_scroll.grid_columnconfigure(0, weight=1)
        self.queue_empty_label = ctk.CTkLabel(
            self.queue_scroll,
            text="Chưa có tác vụ nào — dán link hoặc bấm nút nổi trên video để tải.",
            font=ctk.CTkFont(size=12),
            text_color=("#64748B", "#94A3B8"),
        )
        self.queue_empty_label.grid(row=0, column=0, pady=36)

    def _build_history_tab(self) -> None:
        tab = self.tab_history
        tab.grid_columnconfigure(0, weight=1)
        tab.grid_rowconfigure(1, weight=1)

        top = ctk.CTkFrame(tab, fg_color="transparent")
        top.grid(row=0, column=0, padx=10, pady=(6, 4), sticky="ew")
        top.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(top, text="Lịch sử video đã tải", font=ctk.CTkFont(size=13, weight="bold")).grid(
            row=0, column=0, sticky="w"
        )
        ctk.CTkButton(
            top,
            text="Xóa lịch sử",
            width=105,
            height=28,
            fg_color=("gray78", "gray28"),
            hover_color=("gray68", "gray36"),
            text_color=("gray10", "gray95"),
            command=self._clear_history,
        ).grid(row=0, column=1)

        self.history_scroll = ctk.CTkScrollableFrame(tab, corner_radius=10)
        self.history_scroll.grid(row=1, column=0, padx=8, pady=(0, 6), sticky="nsew")
        self.history_scroll.grid_columnconfigure(0, weight=1)

    def _build_settings_tab(self) -> None:
        tab = self.tab_settings
        tab.grid_columnconfigure(0, weight=1)

        scroll = ctk.CTkScrollableFrame(tab, corner_radius=10)
        scroll.grid(row=0, column=0, padx=8, pady=6, sticky="nsew")
        tab.grid_rowconfigure(0, weight=1)
        scroll.grid_columnconfigure(1, weight=1)

        # Thư mục tải
        ctk.CTkLabel(scroll, text="Thư mục lưu mặc định", font=ctk.CTkFont(weight="bold")).grid(
            row=0, column=0, padx=12, pady=(12, 6), sticky="w"
        )
        dir_frame = ctk.CTkFrame(scroll, fg_color="transparent")
        dir_frame.grid(row=1, column=0, columnspan=2, padx=12, pady=(0, 12), sticky="ew")
        dir_frame.grid_columnconfigure(0, weight=1)
        self.dir_var = ctk.StringVar(value=self.config_data.download_dir)
        ctk.CTkEntry(dir_frame, textvariable=self.dir_var, state="readonly").grid(
            row=0, column=0, padx=(0, 8), sticky="ew"
        )
        ctk.CTkButton(dir_frame, text="Chọn thư mục", width=115, command=self._choose_download_dir).grid(
            row=0, column=1
        )

        # Clipboard switch
        self.clipboard_switch_var = ctk.BooleanVar(value=self.config_data.clipboard_watch_enabled)
        ctk.CTkSwitch(
            scroll,
            text="Tự bắt link video từ Clipboard (chỉ domain an toàn, không tự tải ngầm)",
            variable=self.clipboard_switch_var,
            command=self._save_settings,
        ).grid(row=2, column=0, columnspan=2, padx=12, pady=8, sticky="w")

        # aria2c switch
        self.aria2c_switch_var = ctk.BooleanVar(value=self.config_data.use_aria2c)
        ctk.CTkSwitch(
            scroll,
            text="Tăng tốc tải đa kết nối bằng aria2c (tự fallback về yt-dlp gốc nếu lỗi)",
            variable=self.aria2c_switch_var,
            command=self._save_settings,
        ).grid(row=3, column=0, columnspan=2, padx=12, pady=8, sticky="w")

        # Minimize to tray
        self.tray_switch_var = ctk.BooleanVar(value=self.config_data.minimize_to_tray)
        ctk.CTkSwitch(
            scroll,
            text="Thu gọn xuống khay hệ thống khi bấm nút đóng (X)",
            variable=self.tray_switch_var,
            command=self._save_settings,
        ).grid(row=4, column=0, columnspan=2, padx=12, pady=8, sticky="w")

        # Allow playlists
        self.playlist_switch_var = ctk.BooleanVar(value=self.config_data.allow_playlists)
        ctk.CTkSwitch(
            scroll,
            text="Cho phép tải cả danh sách phát YouTube (Playlist — tự gom vào thư mục con)",
            variable=self.playlist_switch_var,
            command=self._save_settings,
        ).grid(row=5, column=0, columnspan=2, padx=12, pady=8, sticky="w")

        # Start with Windows
        self.autostart_switch_var = ctk.BooleanVar(value=is_autostart_enabled())
        ctk.CTkSwitch(
            scroll,
            text="Tự khởi động VeloGet cùng Windows (shortcut thư mục Startup, không đụng registry)",
            variable=self.autostart_switch_var,
            command=self._on_autostart_toggled,
        ).grid(row=6, column=0, columnspan=2, padx=12, pady=8, sticky="w")

        # Số kết nối aria2c & song song
        ctk.CTkLabel(scroll, text="Số kết nối aria2c mỗi file:").grid(row=7, column=0, padx=12, pady=8, sticky="w")
        self.conns_var = ctk.StringVar(value=str(self.config_data.aria2c_connections))
        ctk.CTkOptionMenu(
            scroll,
            values=["2", "4", "8", "12", "16"],
            variable=self.conns_var,
            width=120,
            command=lambda _v: self._save_settings(),
        ).grid(row=7, column=1, padx=12, pady=8, sticky="w")

        ctk.CTkLabel(scroll, text="Số video tải song song:").grid(row=8, column=0, padx=12, pady=8, sticky="w")
        self.parallel_var = ctk.StringVar(value=str(self.config_data.max_concurrent_downloads))
        ctk.CTkOptionMenu(
            scroll,
            values=["1", "2", "3", "4"],
            variable=self.parallel_var,
            width=120,
            command=lambda _v: self._save_settings(),
        ).grid(row=8, column=1, padx=12, pady=8, sticky="w")

        ctk.CTkLabel(scroll, text="Giao diện (Theme):").grid(row=9, column=0, padx=12, pady=8, sticky="w")
        self.theme_var = ctk.StringVar(value=self.config_data.theme_mode)
        ctk.CTkOptionMenu(
            scroll,
            values=["System", "Light", "Dark"],
            variable=self.theme_var,
            width=120,
            command=self._on_theme_changed,
        ).grid(row=9, column=1, padx=12, pady=8, sticky="w")

        # Extension helper box
        ext_box = ctk.CTkFrame(scroll, corner_radius=8)
        ext_box.grid(row=10, column=0, columnspan=2, padx=12, pady=(14, 6), sticky="ew")
        ext_box.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(
            ext_box,
            text="Nút nổi trình duyệt (Extension): Firefox (1 click) • Chrome • Edge • Cốc Cốc",
            font=ctk.CTkFont(size=12, weight="bold"),
            anchor="w",
        ).grid(row=0, column=0, columnspan=2, padx=12, pady=(10, 2), sticky="ew")
        ctk.CTkLabel(
            ext_box,
            text=(
                "• Firefox: đã ký chính chủ Mozilla — bấm nút bên dưới, Firefox tự hỏi 'Thêm tiện ích' (vĩnh viễn, không mất khi tắt máy).\n"
                "• Chrome / Edge / Cốc Cốc: mở trang extensions → Developer mode → Load unpacked → chọn thư mục extension/."
            ),
            justify="left",
            font=ctk.CTkFont(size=11),
            text_color=("#475569", "#94A3B8"),
            anchor="w",
        ).grid(row=1, column=0, columnspan=2, padx=12, pady=(0, 8), sticky="ew")
        ext_btns = ctk.CTkFrame(ext_box, fg_color="transparent")
        ext_btns.grid(row=2, column=0, columnspan=2, padx=12, pady=(0, 10), sticky="w")
        ctk.CTkButton(
            ext_btns,
            text="Cài cho Firefox (1 click)",
            width=185,
            height=30,
            corner_radius=6,
            font=ctk.CTkFont(size=12, weight="bold"),
            fg_color="#2563EB",
            hover_color="#1D4ED8",
            command=self._install_firefox_addon,
        ).pack(side="left", padx=(0, 8))
        ctk.CTkButton(
            ext_btns,
            text="Mở gói Chrome / Edge / Cốc Cốc",
            width=210,
            height=30,
            corner_radius=6,
            fg_color=("#E2E8F0", "#334155"),
            hover_color=("#CBD5E1", "#475569"),
            text_color=("#0F172A", "#F8FAFC"),
            command=lambda: self._open_extension_folder("extension"),
        ).pack(side="left")

        # Tools & Updater
        info_box = ctk.CTkFrame(scroll, corner_radius=8)
        info_box.grid(row=11, column=0, columnspan=2, padx=12, pady=(10, 10), sticky="ew")
        info_box.grid_columnconfigure(0, weight=1)

        ff_text = self.tool_status.get("ffmpeg") or "Chưa có (bấm Tải công cụ nền)"
        ar_text = self.tool_status.get("aria2c") or "Chưa tìm thấy (dùng luồng gốc yt-dlp)"
        js_text = self.tool_status.get("deno") or self.tool_status.get("node") or "Chưa có (bấm Tải công cụ nền)"
        self.tools_info_label = ctk.CTkLabel(
            info_box,
            text=(
                f"yt-dlp: v{get_ytdlp_version()}\n"
                f"ffmpeg: {ff_text}\n"
                f"JS runtime: {js_text}\n"
                f"aria2c: {ar_text}"
            ),
            justify="left",
            font=ctk.CTkFont(size=11),
            anchor="w",
        )
        self.tools_info_label.grid(row=0, column=0, padx=12, pady=(10, 6), sticky="w")

        tools_btn_box = ctk.CTkFrame(info_box, fg_color="transparent")
        tools_btn_box.grid(row=0, column=1, padx=12, pady=10, sticky="e")

        self.app_update_btn = ctk.CTkButton(
            tools_btn_box,
            text="Kiểm tra cập nhật",
            width=155,
            fg_color=("#2563EB", "#2563EB"),
            hover_color=("#1D4ED8", "#1D4ED8"),
            command=self._on_app_update_clicked,
        )
        self.app_update_btn.pack(pady=(0, 6))

        self.bootstrap_btn = ctk.CTkButton(
            tools_btn_box,
            text="Tải công cụ nền",
            width=155,
            fg_color=("#E2E8F0", "#334155"),
            hover_color=("#CBD5E1", "#475569"),
            text_color=("#0F172A", "#F8FAFC"),
            command=self._start_bootstrap_download,
        )
        self.bootstrap_btn.pack(pady=(0, 6))

        self.update_btn = ctk.CTkButton(
            tools_btn_box,
            text="Cập nhật yt-dlp",
            width=155,
            fg_color=("#E2E8F0", "#334155"),
            hover_color=("#CBD5E1", "#475569"),
            text_color=("#0F172A", "#F8FAFC"),
            command=self._on_update_ytdlp,
        )
        self.update_btn.pack()

        self.update_status_label = ctk.CTkLabel(
            info_box,
            text="",
            font=ctk.CTkFont(size=11),
            text_color=("gray35", "gray72"),
            anchor="w",
        )
        self.update_status_label.grid(row=1, column=0, columnspan=2, padx=12, pady=(0, 10), sticky="ew")

    # ------------------------------------------------------------------ Actions
    def _paste_from_clipboard(self) -> None:
        try:
            text = self.clipboard_get().strip()
        except Exception:
            self.status_hint.configure(text="Clipboard trống hoặc không đọc được.")
            return
        self.url_entry.delete(0, "end")
        self.url_entry.insert(0, text)
        self.status_hint.configure(text="Đã dán link.")

    def _on_analyze_clicked(self) -> None:
        raw_url = self.url_entry.get()
        ok, clean_url, reason = validate_url(raw_url, require_allowed_domain=False)
        if not ok:
            messagebox.showwarning(APP_NAME, reason)
            return

        self.analyze_btn.configure(state="disabled", text="Đang đọc...")
        self.status_hint.configure(text="Đang phân tích metadata...")

        def worker() -> None:
            try:
                info = fetch_media_info(clean_url, allow_playlists=self.config_data.allow_playlists)
                self.after(0, lambda i=info: self._on_analyze_success(i))
            except Exception as exc:
                self.after(0, lambda e=str(exc): self._on_analyze_error(e))

        threading.Thread(target=worker, daemon=True).start()

    def _on_analyze_success(self, info: MediaInfo) -> None:
        self._last_info = info
        self.analyze_btn.configure(state="normal", text="Phân tích")
        self.status_hint.configure(text="Phân tích xong — sẵn sàng tải.")
        heights_txt = ", ".join(f"{h}p" for h in info.available_heights[:6]) if info.available_heights else "Tự động"
        self.preview_card.grid(row=1, column=0, padx=6, pady=(0, 6), sticky="ew")
        self.preview_title.configure(text=info.title)
        self.preview_meta.configure(
            text=f"Nguồn: {info.platform or 'Web'}  •  Kênh: {info.uploader or '—'}  •  "
            f"Thời lượng: {format_duration(info.duration_seconds)}  •  Độ phân giải: {heights_txt}"
        )

    def _on_analyze_error(self, err: str) -> None:
        self.analyze_btn.configure(state="normal", text="Phân tích")
        self.status_hint.configure(text="Không phân tích được link.")
        messagebox.showerror(APP_NAME, f"Không thể phân tích link:\n{err[:300]}")

    def _on_download_clicked(self) -> None:
        raw_url = self.url_entry.get()
        ok, clean_url, reason = validate_url(raw_url, require_allowed_domain=False)
        if not ok:
            messagebox.showwarning(APP_NAME, reason)
            return

        quality_key = QUALITY_LABEL_TO_KEY.get(self.quality_var.get(), "1080p")
        self.clipboard_watcher.ignore_url(clean_url)
        self.url_entry.delete(0, "end")

        if self.config_data.allow_playlists and is_playlist_url(clean_url):
            self._enqueue_playlist(clean_url, quality_key)
            self._last_info = None
            return

        title = self._last_info.title if (self._last_info and self._last_info.url == clean_url) else clean_url
        single_url = strip_playlist_params(clean_url)
        self.queue_manager.add_task(url=single_url, title=title, quality_key=quality_key)
        self.status_hint.configure(text="Đã thêm vào danh sách tải.")
        self._last_info = None

    def _enqueue_playlist(self, url: str, quality_key: str) -> None:
        self.status_hint.configure(text="Đang đọc danh sách phát (Playlist)...")

        def worker() -> None:
            try:
                pl_title, entries = fetch_playlist_entries(url, max_items=200)
                self.after(
                    0,
                    lambda t=pl_title, e=entries, q=quality_key: self._confirm_and_queue_playlist(t, e, q),
                )
            except Exception as exc:
                self.after(0, lambda err=str(exc): self._on_playlist_error(err))

        threading.Thread(target=worker, daemon=True).start()

    def _confirm_and_queue_playlist(self, pl_title: str, entries: List[dict], quality_key: str) -> None:
        subdir = ensure_safe_output_dir(Path(self.config_data.download_dir) / sanitize_filename(pl_title))
        ok = messagebox.askyesno(
            APP_NAME,
            f"Tìm thấy {len(entries)} video trong Playlist:\n"
            f"«{pl_title}»\n\n"
            f"Chất lượng: {quality_key.upper()}\n"
            f"Lưu vào thư mục:\n{subdir}\n\n"
            "Bạn có muốn thêm tất cả vào danh sách tải ngay không?",
        )
        if not ok:
            self.status_hint.configure(text="Đã hủy tải Playlist.")
            return

        for entry in entries:
            self.queue_manager.add_task(
                url=entry["url"],
                title=entry["title"],
                quality_key=quality_key,
                output_dir=str(subdir),
            )
        self.tabview.set("Tải xuống")
        self.status_hint.configure(text=f"Đã thêm {len(entries)} mục [{quality_key.upper()}] từ Playlist.")

    def _on_playlist_error(self, err: str) -> None:
        self.status_hint.configure(text="Không đọc được Playlist.")
        messagebox.showerror(APP_NAME, f"Không thể đọc danh sách phát:\n{err[:300]}")

    def _render_queue(self, tasks: List[QueueTask]) -> None:
        if not tasks:
            for bundle in self._queue_widgets.values():
                bundle["frame"].destroy()
            self._queue_widgets.clear()
            self.queue_empty_label.grid(row=0, column=0, pady=28)
            return

        self.queue_empty_label.grid_forget()
        present_ids = {t.task_id for t in tasks}
        for tid in list(self._queue_widgets.keys()):
            if tid not in present_ids:
                self._queue_widgets[tid]["frame"].destroy()
                del self._queue_widgets[tid]

        for row_idx, task in enumerate(tasks):
            if task.task_id not in self._queue_widgets:
                frame = ctk.CTkFrame(
                    self.queue_scroll,
                    corner_radius=8,
                    fg_color=("#FFFFFF", "#1E293B"),
                    border_width=1,
                    border_color=("#E2E8F0", "#334155"),
                )
                frame.grid_columnconfigure(0, weight=1)

                title_lbl = ctk.CTkLabel(frame, text="", font=ctk.CTkFont(size=12, weight="bold"), anchor="w")
                title_lbl.grid(row=0, column=0, padx=12, pady=(7, 2), sticky="ew")

                cancel_btn = ctk.CTkButton(
                    frame,
                    text="Hủy",
                    width=56,
                    height=24,
                    corner_radius=6,
                    fg_color=("#E2E8F0", "#334155"),
                    hover_color=("#CBD5E1", "#475569"),
                    text_color=("#0F172A", "#F8FAFC"),
                    command=lambda tid=task.task_id: self.queue_manager.cancel_task(tid),
                )
                cancel_btn.grid(row=0, column=1, rowspan=2, padx=(6, 12), pady=6)

                progress = ctk.CTkProgressBar(frame, height=7, progress_color="#2563EB")
                progress.grid(row=1, column=0, padx=12, pady=(2, 2), sticky="ew")

                meta_lbl = ctk.CTkLabel(
                    frame, text="", font=ctk.CTkFont(size=11), text_color=("#64748B", "#94A3B8"), anchor="w"
                )
                meta_lbl.grid(row=2, column=0, columnspan=2, padx=12, pady=(0, 7), sticky="ew")

                self._queue_widgets[task.task_id] = {
                    "frame": frame,
                    "title": title_lbl,
                    "progress": progress,
                    "meta": meta_lbl,
                    "cancel": cancel_btn,
                }

            w = self._queue_widgets[task.task_id]
            w["frame"].grid(row=row_idx, column=0, padx=2, pady=3, sticky="ew")
            title_display = task.title if len(task.title) <= 82 else task.title[:79] + "..."
            w["title"].configure(text=f"[{task.quality_key.upper()}]  {title_display}")
            w["progress"].set(max(0.0, min(1.0, task.percent / 100.0)))

            if task.status == "Hoàn tất":
                w["progress"].configure(progress_color="#16A34A")
            elif task.status == "Lỗi":
                w["progress"].configure(progress_color="#DC2626")
            else:
                w["progress"].configure(progress_color="#2563EB")

            parts = [task.status, f"{task.percent:.0f}%"]
            if task.speed_text:
                parts.append(task.speed_text)
            if task.eta_text:
                parts.append(f"ETA {task.eta_text}")
            if task.detail_text:
                parts.append(task.detail_text)
            w["meta"].configure(text="  •  ".join(parts))

            if task.status == "Hoàn tất" and task.file_path:
                w["cancel"].configure(
                    text="Mở file",
                    state="normal",
                    fg_color="#16A34A",
                    hover_color="#15803D",
                    text_color="#FFFFFF",
                    command=lambda fp=task.file_path: self._reveal_file(fp),
                )
            else:
                can_cancel = task.status in ("Chờ tải", "Đang tải")
                w["cancel"].configure(
                    text="Hủy",
                    state="normal" if can_cancel else "disabled",
                    fg_color=("#E2E8F0", "#334155"),
                    hover_color=("#CBD5E1", "#475569"),
                    text_color=("#0F172A", "#F8FAFC"),
                    command=lambda tid=task.task_id: self.queue_manager.cancel_task(tid),
                )

    def _refresh_history(self) -> None:
        for child in self.history_scroll.winfo_children():
            child.destroy()
        items: List[HistoryItem] = self.history_store.load()
        if not items:
            ctk.CTkLabel(
                self.history_scroll,
                text="Chưa có video nào trong lịch sử.",
                font=ctk.CTkFont(size=12),
                text_color=("gray45", "gray60"),
            ).grid(row=0, column=0, pady=28)
            return

        for idx, item in enumerate(items):
            row = ctk.CTkFrame(self.history_scroll, corner_radius=8)
            row.grid(row=idx, column=0, padx=4, pady=4, sticky="ew")
            row.grid_columnconfigure(0, weight=1)

            title_text = item.title if len(item.title) <= 80 else item.title[:77] + "..."
            ctk.CTkLabel(row, text=title_text, font=ctk.CTkFont(size=12, weight="bold"), anchor="w").grid(
                row=0, column=0, padx=12, pady=(8, 2), sticky="ew"
            )
            engine = "aria2c" if item.used_aria2c else "yt-dlp"
            meta = (
                f"{item.downloaded_at}  •  {item.quality.upper()}  •  {_format_size(item.file_size_bytes)}"
                f"  •  {item.platform or 'Web'}  •  {engine}"
            )
            ctk.CTkLabel(row, text=meta, font=ctk.CTkFont(size=11), text_color=("gray40", "gray70"), anchor="w").grid(
                row=1, column=0, padx=12, pady=(0, 8), sticky="ew"
            )
            ctk.CTkButton(
                row,
                text="Mở vị trí",
                width=90,
                height=28,
                fg_color=("gray78", "gray28"),
                hover_color=("gray68", "gray36"),
                text_color=("gray10", "gray95"),
                command=lambda fp=item.file_path: self._reveal_file(fp),
            ).grid(row=0, column=1, rowspan=2, padx=(6, 12))

    def _clear_history(self) -> None:
        self.history_store.clear()
        self._refresh_history()

    def _open_download_dir(self) -> None:
        try:
            Path(self.config_data.download_dir).mkdir(parents=True, exist_ok=True)
            os.startfile(self.config_data.download_dir)  # type: ignore[attr-defined]
        except Exception as exc:
            messagebox.showerror(APP_NAME, f"Không mở được thư mục: {exc}")

    def _reveal_file(self, file_path: str) -> None:
        p = Path(file_path)
        try:
            if p.exists():
                subprocess.Popen(["explorer", "/select,", str(p)])
            else:
                self._open_download_dir()
        except Exception:
            self._open_download_dir()

    def _choose_download_dir(self) -> None:
        selected = filedialog.askdirectory(initialdir=self.config_data.download_dir)
        if selected:
            self.dir_var.set(selected)
            self._save_settings()

    def _on_autostart_toggled(self) -> None:
        desired = bool(self.autostart_switch_var.get())
        ok, msg = set_autostart(desired)
        if not ok:
            self.autostart_switch_var.set(is_autostart_enabled())
            messagebox.showwarning(APP_NAME, msg)
        self._save_settings()

    def _install_firefox_addon(self) -> None:
        """Mở file .xpi đã ký Mozilla trực tiếp bằng Firefox để hiện hộp thoại Add 1 click."""
        import shutil

        xpi_path = get_app_root() / "extension_firefox" / "veloget-firefox.xpi"
        if not xpi_path.is_file():
            self._open_extension_folder("extension_firefox")
            return

        candidates = [
            shutil.which("firefox.exe"),
            r"C:\Program Files\Mozilla Firefox\firefox.exe",
            r"C:\Program Files (x86)\Mozilla Firefox\firefox.exe",
            str(Path(os.environ.get("LOCALAPPDATA", "")) / "Mozilla Firefox" / "firefox.exe"),
        ]
        firefox_exe = next((p for p in candidates if p and Path(p).is_file()), None)
        if firefox_exe:
            try:
                subprocess.Popen([firefox_exe, str(xpi_path)], shell=False)
                self.status_hint.configure(text="Đã mở hộp thoại cài đặt trên Firefox — bấm 'Thêm / Add' để hoàn tất.")
                return
            except Exception as exc:
                messagebox.showerror(APP_NAME, f"Không mở được Firefox: {exc}")
                return

        # Nếu không tìm thấy Firefox, mở Explorer chọn đúng file .xpi
        self._reveal_file(str(xpi_path))
        messagebox.showinfo(
            APP_NAME,
            "Không tìm thấy Firefox tự động. Hãy kéo thả file 'veloget-firefox.xpi' vừa mở vào cửa sổ Firefox để cài 1 click!",
        )

    def _open_extension_folder(self, folder_name: str) -> None:
        target = get_app_root() / folder_name
        try:
            if target.is_dir():
                os.startfile(str(target))  # type: ignore[attr-defined]
            else:
                messagebox.showwarning(APP_NAME, f"Không tìm thấy thư mục: {target}")
        except Exception as exc:
            messagebox.showerror(APP_NAME, f"Không mở được thư mục: {exc}")

    def _on_theme_changed(self, value: str) -> None:
        ctk.set_appearance_mode(value)
        self._save_settings()

    def _save_settings(self) -> None:
        self.config_data.download_dir = self.dir_var.get()
        self.config_data.clipboard_watch_enabled = bool(self.clipboard_switch_var.get())
        self.config_data.use_aria2c = bool(self.aria2c_switch_var.get())
        self.config_data.minimize_to_tray = bool(self.tray_switch_var.get())
        self.config_data.allow_playlists = bool(self.playlist_switch_var.get())
        self.config_data.start_with_windows = bool(self.autostart_switch_var.get())
        self.config_data.aria2c_connections = int(self.conns_var.get())
        self.config_data.max_concurrent_downloads = int(self.parallel_var.get())
        self.config_data.theme_mode = self.theme_var.get()
        self.config_data.save()
        self._update_status_badges()

    def _update_status_badges(self) -> None:
        for child in self._badges_frame.winfo_children():
            child.destroy()

        badges = [
            ("ffmpeg", bool(self.tool_status.get("ffmpeg"))),
            ("aria2c", bool(self.tool_status.get("aria2c") and self.config_data.use_aria2c)),
            ("Clipboard", bool(self.config_data.clipboard_watch_enabled)),
            ("Extension", bool(self.bridge.running)),
        ]
        for label, active in badges:
            bg = ("#DCFCE7", "#14532D") if active else ("#E2E8F0", "#334155")
            fg = ("#166534", "#BBF7D0") if active else ("#475569", "#CBD5E1")
            ctk.CTkLabel(
                self._badges_frame,
                text=f" {label} {'✓' if active else '•'} ",
                font=ctk.CTkFont(size=10, weight="bold"),
                fg_color=bg,
                text_color=fg,
                corner_radius=6,
                height=22,
            ).pack(side="left", padx=3)

        if self._available_update is not None:
            ctk.CTkButton(
                self._badges_frame,
                text=f"Có bản mới v{self._available_update.version}",
                font=ctk.CTkFont(size=10, weight="bold"),
                fg_color="#EA580C",
                hover_color="#C2410C",
                text_color="#FFFFFF",
                corner_radius=6,
                height=22,
                width=118,
                command=self._on_app_update_clicked,
            ).pack(side="left", padx=(6, 0))

    def _check_bootstrap_tools(self) -> None:
        missing = get_missing_components()
        if not missing:
            return
        names = ", ".join(missing)
        self.status_hint.configure(text=f"Thiếu công cụ nền: {names} — hãy tải 1 lần để dùng đầy đủ.")
        answer = messagebox.askyesno(
            APP_NAME,
            f"Phát hiện máy chưa có công cụ nền: {names}.\n\n"
            "VeloGet có thể tự tải 1 lần duy nhất từ GitHub chính thức (bản gọn nhẹ) "
            "để ghép video 4K/1080p, xuất MP3 và tải YouTube không lỗi 403.\n\n"
            "Bạn có muốn tải ngay bây giờ không?",
        )
        if answer:
            self._start_bootstrap_download()

    def _start_bootstrap_download(self) -> None:
        self.bootstrap_btn.configure(state="disabled", text="Đang tải...")
        self.status_hint.configure(text="Đang chuẩn bị tải công cụ nền...")

        def on_prog(pct: float, msg: str) -> None:
            self.after(0, lambda m=msg: self._on_bootstrap_progress(m))

        def worker() -> None:
            ok, msg = ensure_runtime_tools(on_progress=on_prog)
            self.after(0, lambda o=ok, m=msg: self._on_bootstrap_done(o, m))

        threading.Thread(target=worker, daemon=True).start()

    def _on_bootstrap_progress(self, msg: str) -> None:
        self.status_hint.configure(text=msg)
        self.update_status_label.configure(text=msg)

    def _on_bootstrap_done(self, ok: bool, msg: str) -> None:
        self.bootstrap_btn.configure(state="normal", text="Tải công cụ nền")
        self.tool_status = get_tool_status()
        self._update_status_badges()
        ff_text = self.tool_status.get("ffmpeg") or "Chưa có (bấm Tải công cụ nền)"
        ar_text = self.tool_status.get("aria2c") or "Chưa tìm thấy (dùng luồng gốc yt-dlp)"
        js_text = self.tool_status.get("deno") or self.tool_status.get("node") or "Chưa có (bấm Tải công cụ nền)"
        self.tools_info_label.configure(
            text=(
                f"yt-dlp: v{get_ytdlp_version()}\n"
                f"ffmpeg: {ff_text}\n"
                f"JS runtime: {js_text}\n"
                f"aria2c: {ar_text}"
            )
        )
        self.status_hint.configure(text=msg)
        self.update_status_label.configure(text=msg)
        if ok:
            messagebox.showinfo(APP_NAME, msg)
        else:
            messagebox.showerror(APP_NAME, msg)

    def _schedule_periodic_update_check(self) -> None:
        self._check_app_update(silent=True)
        # Tự kiểm tra lại mỗi 15 phút (request JSON ~1 KB rất nhẹ)
        self.after(15 * 60 * 1000, self._schedule_periodic_update_check)

    def _check_app_update(self, *, silent: bool) -> None:
        if not silent:
            self.app_update_btn.configure(state="disabled", text="Đang kiểm tra...")
            self.update_status_label.configure(text="Đang kiểm tra bản mới trên GitHub...")

        def worker() -> None:
            try:
                info = check_for_app_update(APP_VERSION)
                self.after(0, lambda i=info, s=silent: self._on_app_update_checked(i, s))
            except Exception as exc:
                self.after(0, lambda e=str(exc), s=silent: self._on_app_update_check_failed(e, s))

        threading.Thread(target=worker, daemon=True).start()

    def _on_app_update_checked(self, info: Optional[AppUpdateInfo], silent: bool) -> None:
        self._available_update = info
        self._update_status_badges()
        if info is not None:
            self.app_update_btn.configure(
                state="normal",
                text=f"Cập nhật lên v{info.version}",
                fg_color="#EA580C",
                hover_color="#C2410C",
            )
            self.update_status_label.configure(
                text=f"Đã có bản mới VeloGet v{info.version} trên GitHub — bấm nút để tự tải & cài đè."
            )
            # Tự bật hộp thoại thông báo 1 lần duy nhất cho mỗi phiên bản mới
            if info.version not in self._prompted_update_versions:
                self._prompted_update_versions.add(info.version)
                self._prompt_and_install_update(info)
            elif not silent:
                self._start_update_download(info)
        else:
            self.app_update_btn.configure(
                state="normal",
                text="Kiểm tra cập nhật",
                fg_color="#2563EB",
                hover_color="#1D4ED8",
            )
            if not silent:
                self.update_status_label.configure(text=f"Bạn đang dùng bản mới nhất (v{APP_VERSION}).")
                messagebox.showinfo(APP_NAME, f"Bạn đang dùng bản mới nhất (v{APP_VERSION}).")

    def _on_app_update_check_failed(self, err: str, silent: bool) -> None:
        self.app_update_btn.configure(state="normal", text="Kiểm tra cập nhật")
        if silent:
            # Nếu lúc mới mở app bị chập chờn mạng/SSL -> thử lại 1 lần sau 30 giây
            if not getattr(self, "_update_retried", False):
                self._update_retried = True
                self.after(30000, lambda: self._check_app_update(silent=True))
            return
        self.update_status_label.configure(text=f"Không kiểm tra được cập nhật: {err[:120]}")
        messagebox.showwarning(APP_NAME, f"Không kiểm tra được cập nhật:\n{err[:240]}")

    def _on_app_update_clicked(self) -> None:
        if self._available_update is not None:
            # Người dùng đã bấm trực tiếp nút/pill cam -> tải & cập nhật ngay, không hỏi lặp lại
            self._start_update_download(self._available_update)
        else:
            self._check_app_update(silent=False)

    def _prompt_and_install_update(self, info: AppUpdateInfo) -> None:
        if self._update_dialog and self._update_dialog.winfo_exists():
            self._update_dialog.lift()
            return
        self._update_dialog = UpdateDialog(
            master=self,
            info=info,
            on_update=self._start_update_download,
            on_later=lambda: None,
        )

    def _start_update_download(self, info: AppUpdateInfo) -> None:
        self.app_update_btn.configure(state="disabled", text="Đang tải bản mới...")
        self.tabview.set("Cài đặt")

        def on_prog(_pct: float, msg: str) -> None:
            self.after(0, lambda m=msg: self._on_bootstrap_progress(m))

        def worker() -> None:
            try:
                installer_path = download_and_verify_update(info, on_progress=on_prog)
                self.after(0, lambda p=installer_path: self._finish_app_update(p))
            except Exception as exc:
                self.after(0, lambda e=str(exc): self._on_app_update_download_failed(e))

        threading.Thread(target=worker, daemon=True).start()

    def _finish_app_update(self, installer_path: Path) -> None:
        try:
            launch_installer(installer_path)
            self._quit_app()
        except Exception as exc:
            self._on_app_update_download_failed(str(exc))

    def _on_app_update_download_failed(self, err: str) -> None:
        self.app_update_btn.configure(state="normal", text="Thử cập nhật lại")
        self.update_status_label.configure(text=f"Lỗi cập nhật: {err[:140]}")
        messagebox.showerror(APP_NAME, f"Không thể cập nhật VeloGet:\n{err[:300]}")

    def _on_update_ytdlp(self) -> None:
        self.update_btn.configure(state="disabled", text="Đang cập nhật...")
        self.update_status_label.configure(text="Đang kiểm tra và cập nhật yt-dlp...")

        def worker() -> None:
            ok, msg = update_ytdlp()
            self.after(0, lambda o=ok, m=msg: self._on_update_done(o, m))

        threading.Thread(target=worker, daemon=True).start()

    def _on_update_done(self, ok: bool, msg: str) -> None:
        self.update_btn.configure(state="normal", text="Cập nhật yt-dlp")
        self.update_status_label.configure(text=msg)
        if ok:
            messagebox.showinfo(APP_NAME, msg)

    # ------------------------------------------------------------------ Clipboard & Tray
    def _schedule_clipboard_poll(self) -> None:
        self.clipboard_watcher.poll()
        self.after(1000, self._schedule_clipboard_poll)

    def _on_clipboard_video_url(self, url: str) -> None:
        # Không mở popup nhỏ — điền thẳng vào cửa sổ chính
        self._restore_window()
        self.tabview.set("Tải xuống")
        self.url_entry.delete(0, "end")
        self.url_entry.insert(0, url)
        self.status_hint.configure(text="Đã bắt link từ Clipboard — chọn chất lượng rồi bấm Tải ngay.")

    def _on_extension_video_url(
        self,
        url: str,
        quality_key: Optional[str] = None,
        is_playlist: bool = False,
    ) -> None:
        # Luôn chạy thẳng trên cửa sổ chính to, không bao giờ mở popup nhỏ
        self._restore_window()
        self.tabview.set("Tải xuống")
        self.clipboard_watcher.ignore_url(url)
        if quality_key and is_playlist:
            self._enqueue_playlist(url, quality_key)
            return
        if quality_key:
            single_url = strip_playlist_params(url)
            self.clipboard_watcher.ignore_url(single_url)
            self.queue_manager.add_task(url=single_url, title=single_url, quality_key=quality_key)
            self.status_hint.configure(text=f"Đang tải [{quality_key.upper()}] từ trình duyệt.")
            return
        self.url_entry.delete(0, "end")
        self.url_entry.insert(0, url)
        self.status_hint.configure(text="Đã nhận link từ trình duyệt — chọn chất lượng rồi bấm Tải ngay.")

    def _toggle_clipboard_from_tray(self) -> None:
        new_state = not self.config_data.clipboard_watch_enabled
        self.clipboard_switch_var.set(new_state)
        self._save_settings()

    def _on_close_button(self) -> None:
        if self.config_data.minimize_to_tray:
            self.withdraw()
        else:
            self._quit_app()

    def _restore_window(self) -> None:
        self.deiconify()
        self.lift()
        self.focus_force()

    def _quit_app(self) -> None:
        self.queue_manager.cancel_all()
        self.bridge.stop()
        self.tray.stop()
        self.destroy()
