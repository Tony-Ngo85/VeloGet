# Project: Fast Video Downloader (Windows)

File này tự động nạp ngữ cảnh cho mọi cuộc trò chuyện trong project `E:\Code\VideoDownloader`.

## 1. Mục tiêu dự án
- Xây dựng ứng dụng tải video desktop trên Windows cho **Facebook, TikTok, YouTube** (và các nền tảng công khai khác mà `yt-dlp` hỗ trợ) — **nhẹ hơn và nhanh hơn IDM**, không móc DLL vào Explorer/trình duyệt.
- Đóng gói thành bản **`.exe` Portable (`--onedir`)** nén `.zip` chạy ngay trên Windows không cần cài Python, đồng thời quản lý mã nguồn và phát hành trên **GitHub (`Tony-Ngo85`)**.

## 2. Kiến trúc & Công nghệ đã thống nhất
- **Ngôn ngữ & Giao diện:** Python `3.11` + `customtkinter` (giao diện nhẹ, hiện đại, sáng/tối) + `pystray`/`pillow` (thu gọn khay hệ thống).
- **Lõi tải & xử lý media:**
  - `yt-dlp` (tải đa luồng `concurrent-fragments`, lấy metadata/độ phân giải, hỗ trợ nút **tự cập nhật `yt-dlp` ngay trong app** không cần build lại `.exe`).
  - `ffmpeg` (`bin/ffmpeg.exe` đi kèm) để ghép video 1080p/4K với audio riêng và chuyển đổi MP3.
  - (Tùy chọn) `aria2c` để tăng tốc tải file lớn nhiều kết nối.
- **Đóng gói:** `PyInstaller` (`--onedir` để khởi động nhanh, ít bị Defender báo nhầm, dễ cập nhật `yt-dlp`).
- **Tính năng kiểu IDM (làm theo từng giai đoạn):**
  1. **MVP:** Dán link → phân tích độ phân giải (4K/1080p/720p/MP3) → tải & ghép `ffmpeg` + thanh tiến độ `%`, tốc độ, ETA.
  2. **Trải nghiệm nâng cao:** Hàng đợi tải nhiều link song song, tự bắt link từ **Clipboard** (popup nhỏ hỏi tải ngay), chọn thư mục lưu, lịch sử tải, nút cập nhật `yt-dlp`.
  3. **Đóng gói & GitHub:** Build bản `.exe` Portable, đẩy repo lên GitHub (`Tony-Ngo85`), phát hành qua GitHub Releases.

## 3. Cấu trúc thư mục
```text
VideoDownloader/
├── AGENTS.md                 # Ngữ cảnh tự động của project
├── README.md                 # Hướng dẫn sử dụng & đóng gói
├── SETUP_CHECKLIST.md        # Danh sách công cụ đã có / còn thiếu để duyệt cài
├── requirements.txt          # Thư viện Python cần thiết
├── .gitignore
├── bin/                      # Đặt ffmpeg.exe (và aria2c.exe nếu dùng)
├── assets/                   # Icon app (icon.ico)
├── src/
│   ├── main.py               # Điểm khởi chạy app
│   ├── core/                 # Engine yt-dlp, hàng đợi, clipboard watcher, updater
│   └── ui/                   # Giao diện customtkinter
└── .github/workflows/        # (Tùy chọn) GitHub Actions build release tự động
```

## 4. Quy tắc làm việc
- **Duyệt trước khi cài/push:** Không tự ý cài gói hệ thống hoặc đẩy code lên GitHub (`git push` / tạo repo public) khi anh Cường chưa duyệt.
- **Sử dụng hợp pháp:** Chỉ hỗ trợ tải video công khai hoặc nội dung cá nhân được phép lưu trữ; không vượt DRM hay cơ chế bảo vệ bản quyền.
- **An toàn & nhẹ máy:** Không can thiệp registry hệ thống sâu, không tiêm DLL vào Explorer/trình duyệt.
- **Ngôn ngữ giao tiếp:** Trả lời anh Cường bằng tiếng Việt tự nhiên, rõ ràng, súc tích.
