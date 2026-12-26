# Danh Sách Công Cụ Dự Án VideoDownloader (Chờ Anh Duyệt)

Kết quả rà thực tế trên máy anh ngày **26/12/2026**:

## 1. Đã có sẵn trên máy (KHÔNG cần cài thêm)

| Công cụ | Trạng thái | Ghi chú |
|---|---|---|
| **Python `3.11.9` + `pip`** | ✅ Đã cài | Ngôn ngữ chính viết app |
| **PyInstaller** | ✅ Đã cài | Đóng gói thành `.exe` Portable (`--onedir`) |
| **Pillow (`PIL`)** | ✅ Đã cài | Xử lý ảnh bìa video & icon |
| **`aria2c.exe`** | ✅ Đã cài | Tăng tốc tải đa kết nối (`C:\WINDOWS\system32\aria2c.exe`) |
| **Git `2.54.0` + `gh` `2.103.3`** | ✅ Đã cài | Đã kết nối tài khoản GitHub **`Tony-Ngo85`** |
| **Node.js `v24.17.0` + `npm`** | ✅ Đã cài | Dự phòng nếu sau này muốn làm extension trình duyệt |
| **`winget`** | ✅ Đã cài | Cài `ffmpeg` nhanh bằng 1 lệnh |

## 2. Đã cài bổ sung (anh Cường đã duyệt ngày 26/12/2026)

| # | Công cụ | Phiên bản / Đường dẫn | Trạng thái |
|---|---|---|---|
| 1 | **`yt-dlp`** | `2026.12.12` | ✅ Đã cài (`pip install -U yt-dlp`) |
| 2 | **`ffmpeg` + `ffprobe`** | `9.1` (`Gyan.FFmpeg` qua `winget`) | ✅ Đã cài *(mở terminal mới sẽ nhận PATH `ffmpeg`)* |
| 3 | **`customtkinter`** | `6.0.0` | ✅ Đã cài (`pip install customtkinter`) |
| 4 | **`pystray`** | `0.19.5` | ✅ Đã cài (`pip install pystray`) |

### Tùy chọn chưa cài (không bắt buộc)
| # | Công cụ | Ghi chú |
|---|---|---|
| 5 | **`pyperclip`** | Không cần cài vì Tkinter có sẵn đọc clipboard |

## 3. Quyết định đã chốt
1. **Công cụ:** Đã cài đầy đủ `yt-dlp`, `ffmpeg`, `customtkinter`, `pystray`.
2. **GitHub:** Đề xuất bắt đầu bằng **Private**, khi bản `.exe` ổn định có thể chuyển sang **Public** *(chờ anh xác nhận tên repo / có khởi tạo ngay không)*.
3. **Tính năng bản đầu:** Bật sẵn **tự bắt link từ Clipboard** và **dùng `aria2c` tăng tốc tải đa kết nối** (có fallback về `yt-dlp` gốc khi cần).
