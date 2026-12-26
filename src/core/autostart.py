"""Quản lý tự khởi động cùng Windows bằng shortcut trong thư mục Startup của user.

An toàn, không cần quyền Admin, không chỉnh registry hệ thống sâu.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

from .config import get_app_root


def get_startup_shortcut_path() -> Path:
    appdata = os.environ.get("APPDATA") or str(Path.home() / "AppData" / "Roaming")
    return Path(appdata) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup" / "VeloGet.lnk"


def is_autostart_enabled() -> bool:
    if sys.platform != "win32":
        return False
    return get_startup_shortcut_path().is_file()


def set_autostart(enabled: bool) -> tuple[bool, str]:
    if sys.platform != "win32":
        return False, "Chỉ hỗ trợ trên Windows."

    lnk = get_startup_shortcut_path()
    if not enabled:
        try:
            if lnk.exists():
                lnk.unlink()
            return True, "Đã tắt tự khởi động cùng Windows."
        except Exception as exc:
            return False, f"Không tắt được tự khởi động: {exc}"

    root = get_app_root()
    if getattr(sys, "frozen", False):
        target = str(Path(sys.executable).resolve())
        args = ""
    else:
        pythonw = Path(sys.executable).with_name("pythonw.exe")
        target = str(pythonw if pythonw.is_file() else Path(sys.executable))
        args = f'"{root / "src" / "main.py"}"'

    icon_path = root / "assets" / "icon.ico"
    ps_script = (
        "$ws = New-Object -ComObject WScript.Shell; "
        f"$sc = $ws.CreateShortcut('{str(lnk).replace(chr(39), chr(39)*2)}'); "
        f"$sc.TargetPath = '{target.replace(chr(39), chr(39)*2)}'; "
        f"$sc.Arguments = '{args.replace(chr(39), chr(39)*2)}'; "
        f"$sc.WorkingDirectory = '{str(root).replace(chr(39), chr(39)*2)}'; "
        + (f"$sc.IconLocation = '{str(icon_path).replace(chr(39), chr(39)*2)}'; " if icon_path.is_file() else "")
        + "$sc.Save()"
    )
    try:
        res = subprocess.run(
            ["powershell", "-NoProfile", "-WindowStyle", "Hidden", "-Command", ps_script],
            capture_output=True,
            text=True,
            shell=False,
            timeout=15,
            creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0,
        )
        if res.returncode == 0 and lnk.is_file():
            return True, "Đã bật tự khởi động cùng Windows."
        return False, f"Không tạo được shortcut Startup: {(res.stderr or res.stdout).strip()[:200]}"
    except Exception as exc:
        return False, f"Lỗi bật tự khởi động: {exc}"
