# DocScan Pro 96 — Hướng Dẫn Build File `.exe` & Cài Đặt

**Tác giả:** Phạm Tiến Đạt - Tiểu đoàn 1 - Lữ đoàn 96  
**Kiến trúc:** Python + PyWebView + PyMuPDF + pdf2docx + OpenCV + Tesseract OCR Offline + python-docx

---

## Cách 1: Tự động tạo file `.exe` & `Setup.exe` bằng GitHub Actions (Khuyên dùng — Tích hợp sẵn OCR Tiếng Việt 100% Offline)

1. Tạo một repository mới trên GitHub (để Private hoặc Public đều được).
2. Giải nén gói `DocScanPro96_Source_Va_BuildEXE.zip` và tải toàn bộ thư mục/tệp lên nhánh `main` (bao gồm thư mục `.github/workflows/build.yml`).
3. Vào tab **Actions** trên GitHub để theo dõi tiến trình tự động (~3–5 phút).
4. Khi chạy xong, vào mục **Releases** ở cột bên phải để tải trực tiếp 2 tệp:
   - **`DocScanPro96_Portable.exe`**: Chạy ngay không cần cài đặt (đã tích hợp sẵn Tesseract OCR Tiếng Việt).
   - **`DocScanPro96_Setup.exe`**: Bộ cài đặt hoàn chỉnh tạo biểu tượng ngoài Desktop và Start Menu.

## Cách 2: Tự build trực tiếp trên máy tính Windows

1. Cài đặt **Python 3.10 hoặc 3.11** (tích chọn *Add Python to PATH*).
2. Giải nén gói mã nguồn vào một thư mục bất kỳ (ví dụ `D:\DocScanPro96`).
3. (Tùy chọn để tích hợp sẵn OCR ảnh/PDF scan offline) Cài [Tesseract OCR cho Windows](https://github.com/UB-Mannheim/tesseract/wiki) kèm gói ngôn ngữ **Vietnamese**, hoặc chép thư mục `tesseract\` (chứa `tesseract.exe` và `tessdata\vie.traineddata`) vào cạnh tệp `build_exe.bat`.
4. Nháy đúp chuột vào **`build_exe.bat`** → Chờ hoàn tất → Nhận tệp **`dist\DocScanPro96.exe`**.

## Tính năng chính
- **Tự động thông minh:** Tự phân biệt PDF có lớp chữ gốc (dựng lại bố cục, bảng biểu, tọa độ chuẩn qua `pdf2docx`) và PDF scan / Ảnh chụp (tiền xử lý OpenCV + OCR Tiếng Việt + dựng bảng & cỡ chữ theo tỷ lệ).
- **Đa dạng khổ giấy & lề:** Tự động theo bản gốc, A4, A5, A3, B5, Letter, Legal hoặc tùy chỉnh mm; căn lề chuẩn Nghị định 30/2020/NĐ-CP và chuẩn Văn bản Đơn vị (25–20–35–15 mm).
- **Tự động sửa lỗi font tiếng Việt cũ:** Chuyển đổi TCVN3 (`.VnTime`, `.VnArial`) và VNI-Windows sang Unicode chuẩn `Times New Roman`.
- **Chế độ Giữ Ảnh Chuẩn Tỷ Lệ 100%:** Làm sạch nền, cân thẳng trang nghiêng và đóng gói ảnh nguyên dấu đỏ/chữ ký/sơ đồ vào file Word theo đúng khổ giấy chọn.
