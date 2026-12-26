# Cài đặt Extension VeloGet cho Chrome / Edge (mất 10 giây)

1. Mở trình duyệt và truy cập:
   - **Chrome:** `chrome://extensions`
   - **Edge:** `edge://extensions`
2. Bật công tắc **Developer mode** (Chế độ dành cho nhà phát triển) ở góc trên phải.
3. Bấm **Load unpacked** (Tải tiện ích đã giải nén).
4. Chọn thư mục:
   ```text
   <thư mục cài VeloGet>\extension
   ```
   *(Hoặc mở nhanh từ tab **Cài đặt** → **Mở gói Chrome / Edge / Cốc Cốc** trong VeloGet.)*
5. Mở **VeloGet** (`run.bat` hoặc `python src\main.py`).
6. Mở bất kỳ video nào trên **YouTube / Facebook / TikTok / Instagram / X** → sẽ thấy nút nổi **`VeloGet • Tải video`** ở góc trên khung video giống IDM!

> Bảo mật: Extension chỉ giao tiếp nội bộ qua `127.0.0.1:38472`, không tiêm DLL, không đọc dữ liệu trang không liên quan.
