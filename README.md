# VeloGet — Fast Video Downloader (Windows)

Ứng dụng tải video & âm thanh gọn nhẹ cho **YouTube, Facebook, TikTok, Instagram, X/Twitter** (và các nền tảng công khai hỗ trợ bởi `yt-dlp`), chạy hoàn toàn sạch trên Windows — **không tiêm DLL, không hiện cửa sổ `cmd` đen, không popup nhỏ che màn hình**.

## Tính năng nổi bật
- **Đa định dạng:** `Best (MAX)`, `4K (2160p)`, `2K (1440p)`, `Full HD (1080p)`, `HD (720p)`, `SD (480p)`, **`M4A` (âm thanh gốc siêu nhanh ~1s)**, và **`MP3`** (tối ưu đa nhân CPU).
- **Tải cả Playlist YouTube:** bật trong tab **Cài đặt**, tự tách từng tập thành dòng riêng & gom vào thư mục con theo tên Playlist.
- **Nút nổi `Tải về ▾` ngay góc video** giống IDM/Cốc Cốc:
  - **Chrome / Edge / Cốc Cốc:** nạp thư mục `extension/`.
  - **Firefox:** nạp file `extension_firefox/manifest.json` qua `about:debugging#/runtime/this-firefox`.
- **Tăng tốc thông minh:** dùng `yt-dlp` đa luồng (8 fragments, chunk 10 MB + giải mã EJS bằng Node.js cho YouTube) và `aria2c` cho các nguồn hỗ trợ range tốt.
- **Tự khởi động cùng Windows:** bật/tắt bằng 1 công tắc trong tab **Cài đặt** (shortcut thư mục Startup, không chỉnh registry sâu).
- **An toàn & bảo mật:**
  - Chỉ nhận `http://`/`https://` từ allowlist domain video, chặn SSRF (`localhost`, IP nội bộ, `file://`, UNC).
  - Cầu nối Extension chỉ bind `127.0.0.1:38472`, chống CSRF (chỉ nhận Origin extension + header `X-VeloGet-Client`).
  - Xử lý Clipboard trên RAM, không ghi log dữ liệu nhạy cảm.
  - Khóa 1 tiến trình duy nhất (Single-Instance Mutex).

## Cách sử dụng bản Portable (`.zip`)
1. Giải nén `VeloGet-Portable-v1.0.0.zip`.
2. Nhấp đúp **`VeloGet.exe`** để chạy ngay (đã kèm sẵn `ffmpeg.exe`, `ffprobe.exe`, `aria2c.exe`).
3. Vào tab **Cài đặt** → bấm mở thư mục Extension nếu muốn bật nút nổi **`Tải về ▾`** trên trình duyệt.

## Chạy từ mã nguồn & Đóng gói
```powershell
# Chạy thử
.\run.bat

# Chạy unit test bảo mật
python -m unittest discover -s tests -v

# Đóng gói bản Portable (.exe + .zip)
.\build.bat
```
