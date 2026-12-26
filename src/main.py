"""Điểm khởi chạy chính cho VeloGet (Fast Video Downloader)."""

from __future__ import annotations

import ctypes
import sys
from pathlib import Path
from tkinter import messagebox

# Đảm bảo import được package core/ui dù chạy từ bất kỳ thư mục nào
SRC_DIR = Path(__file__).resolve().parent
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))


def _acquire_single_instance_mutex():
    """Ngăn mở trùng nhiều bản VeloGet chạy ngầm cùng lúc trên Windows."""
    if sys.platform != "win32":
        return object()
    kernel32 = ctypes.windll.kernel32
    handle = kernel32.CreateMutexW(None, False, "Local\\VeloGetSingleInstanceMutex")
    if not handle:
        return None
    ERROR_ALREADY_EXISTS = 183
    if kernel32.GetLastError() == ERROR_ALREADY_EXISTS:
        kernel32.CloseHandle(handle)
        return None
    return handle


def main() -> None:
    mutex = _acquire_single_instance_mutex()
    if mutex is None:
        messagebox.showinfo(
            "VeloGet",
            "VeloGet đang chạy sẵn rồi! Anh kiểm tra biểu tượng màu xanh ở góc phải thanh Taskbar nhé.",
        )
        return

    from ui.app_window import VeloGetApp

    app = VeloGetApp()
    app.mainloop()


if __name__ == "__main__":
    main()
