# Smart Question Bank AI (`llm-exam-question-bank`)

Hệ thống quản lý ngân hàng câu hỏi thi thông minh: phát hiện câu trùng lặp theo ngữ nghĩa, tìm kiếm câu hỏi liên quan và sinh đề thi tự động theo ma trận chuẩn biểu mẫu UNETI. Xây dựng bằng **FastAPI**, **PostgreSQL 17 + pgvector** và mô hình **BKAI Vietnamese Bi-Encoder** (`bkai-foundation-models/vietnamese-bi-encoder`).

## 3 module lõi

| Module | Chức năng chính | Giao diện sử dụng |
| --- | --- | --- |
| 1. Nhập liệu & kiểm tra trùng (STS) | Nhập từng câu 6 dạng (MCQ đơn / nhiều ý Type K / chùm, Tự luận đơn / nhiều ý / chùm), import `.xlsx`/`.docx` gom khối nguyên tử; quét trùng 2 tầng SHA-256 Hash → Cosine trên pgvector kèm hậu kiểm bẫy, hỗ trợ Real-time Auto-STS chạy ngầm và hiển thị độ tương đồng `%` | Web, API |
| 2. Tìm kiếm liên quan (STR) | Tra cứu ngữ nghĩa trong học phần đang chọn trên Web (API hỗ trợ lọc theo học phần hoặc toàn bộ); lọc cứng Chương/Loại câu; xếp hạng tinh theo độ tương đồng, Bloom và CLO | Web, API |
| 3. Sinh đề thi tự động | Chọn câu theo ma trận (Bloom, nhiều chương, CLO, loại câu; hỗ trợ khối nguyên tử cho câu nhiều ý/chùm), tránh trùng ý trong đề, loại trừ N đề gần nhất, đảo nhiều mã đề, xuất Word biểu mẫu UNETI (khung hộp ngữ liệu câu chùm, bảng đáp án trắc nghiệm dàn ngang 2–3 hàng) hoặc gói ZIP | Web, API |
| Kho lưu trữ *(Tab Web)* | Gồm 2 sub-tab: **Kho câu hỏi** (lọc theo Chương, Bloom, Loại câu, từ khóa/ký hiệu `ILIKE`, phân trang theo đơn vị gốc, Sửa nội dung/metadata tự động re-embed, Xóa mềm an toàn giữ nguyên đề cũ & đồng bộ tức thời sang các tab khác) và **Kho đề thi** (xem lại kèm giờ lưu chuẩn VN `dd/mm/yyyy HH:MM`, **Trộn xem trước** nhiều mã đề `101..120`, xuất Đề/Đáp án/ZIP `1..20` mã, xóa đề, nút 1 chạm **Dùng lại ma trận** sang Module 3) | Web |

## Yêu cầu môi trường

* Python 3.12 trở lên
* Docker Desktop (Windows, macOS) hoặc Docker Engine kèm Compose (Linux)
* Kết nối mạng ở lần chạy đầu để tải thư viện, image Docker và mô hình AI

## Cài đặt và chạy nhanh

### 1. Lấy mã nguồn

```bash
git clone https://github.com/anhkim333/llm-exam-question-bank.git
cd llm-exam-question-bank
```

### 2. Tạo `.env`, môi trường ảo và cài thư viện

Windows (CMD):

```cmd
copy .env.example .env
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

Windows (PowerShell):

```powershell
Copy-Item .env.example .env
python -m venv .venv
Set-ExecutionPolicy -Scope Process -ExecutionPolicy RemoteSigned
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

Linux, macOS:

```bash
cp .env.example .env
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Mở `.env` và đặt `DB_PASSWORD` theo máy cục bộ (không đưa `.env` lên Git).

### 3. Khởi chạy cơ sở dữ liệu

```bash
docker compose up -d
docker compose ps
```

Chờ đến khi trạng thái container `sqb_postgres` chuyển sang `healthy`.

### 4. Khởi chạy REST API

```bash
uvicorn api.main:app --reload --port 8000
```

Lần đầu máy tải mô hình AI nên khởi động chậm hơn. Khi hiện dòng `Application startup complete`, mở:

* Swagger UI (19 endpoints): http://127.0.0.1:8000/docs
* Kiểm tra trạng thái: http://127.0.0.1:8000/api/health

### 5. Mở giao diện Web

Mở cửa sổ terminal thứ hai tại thư mục dự án:

```bash
python -m http.server 5500 --directory frontend
```

Mở trình duyệt tại http://127.0.0.1:5500 *(hoặc dùng nút **Go Live** trong VS Code với file `frontend/index.html`)*.

## Nạp dữ liệu mẫu ban đầu

CSDL khởi tạo mới từ [`database/init_db.sql`](database/init_db.sql) đã nạp sẵn **4 mức Bloom** cùng **2 học phần cơ sở** là `DSA` (*Cấu trúc dữ liệu và Giải thuật*) và `CSDL` (*Cơ sở dữ liệu*), chưa có câu hỏi.

1. *(Chỉ làm bước này khi muốn tạo thêm học phần mới; không gọi lại với `DSA` hoặc `CSDL` vì sẽ trả lỗi `400` do trùng mã)* — tạo học phần qua Swagger (`http://127.0.0.1:8000/docs` → `POST /api/mon-hoc`):
   ```json
   {
     "ma_mon_hoc": "LTDT",
     "ten_mon_hoc": "Lý thuyết đồ thị",
     "mo_ta": ""
   }
   ```
2. Mở giao diện Web, chọn học phần `DSA` ở thanh trên cùng.
3. Vào **1. Nhập câu hỏi** → tab **Nhập từ Excel / Word**, chọn file [`data/kho_cau_hoi.xlsx`](data/kho_cau_hoi.xlsx).
4. Bấm **Đọc & kiểm tra trùng**, rà soát bảng xem trước rồi bấm **Lưu các câu đã chọn** *(khi DB trống, các câu hợp lệ ban đầu đều nhận nhãn **Mới**, đồng thời hệ thống đã lọc trùng chéo nội bộ ngay trong file xem trước)*.

File mẫu gồm **94 câu** (69 trắc nghiệm, 25 tự luận) thuộc 7 chương.

## Kiểm thử & Chất lượng

Bộ unit test offline dùng Dependency Injection nên không cần bật Docker hay nạp mô hình AI (hiện có **133 passed**):

```powershell
.venv\Scripts\python.exe -m pytest tests/ -q
.venv\Scripts\ruff.exe check .
.venv\Scripts\mypy.exe --ignore-missing-imports --explicit-package-bases core api
```

Hoặc chạy tự động cả 3 bước qua `pre-commit`:

```bash
pip install pre-commit
pre-commit install
pre-commit run --all-files
```

**Kiểm thử tích hợp E2E (tùy chọn, cần PostgreSQL Docker đang chạy):** kịch bản [`scripts/smoke_e2e.py`](scripts/smoke_e2e.py) kiểm chứng 9 bước đầu–cuối (nhập 6 dạng câu hỏi, STS, STR, sinh đề, xuất Word/ZIP, CRUD sửa/xóa mềm) trên học phần tạm `ZZSMOKE`, tự dọn sạch và đối chiếu snapshot giữ nguyên 100% dữ liệu hiện có:

```powershell
.venv\Scripts\python.exe scripts\smoke_e2e.py
```

## Xử lý lỗi thường gặp

| Dấu hiệu | Cách xử lý |
| --- | --- |
| `Thiếu biến môi trường DB_PASSWORD` | Tạo file `.env` ở thư mục gốc và chạy lệnh từ thư mục gốc |
| API trả mã `503` | PostgreSQL chưa chạy; kiểm tra `docker compose ps` |
| Cổng `5432` đã bị chiếm | Đổi `DB_PORT` trong `.env` (ví dụ `5433`), rồi chạy lại `docker compose up -d` |
| Đổi `DB_NAME`, `DB_USER` hoặc `DB_PASSWORD` trong `.env` nhưng không kết nối được | Các biến này chỉ áp dụng khi tạo volume PostgreSQL lần đầu; chạy lệnh tạo lại bên dưới |
| Web báo `Chưa kết nối API` | Kiểm tra `uvicorn` đang chạy ở cổng `8000` |

Tạo lại CSDL sạch từ đầu (**xóa toàn bộ dữ liệu cũ**):

```bash
docker compose down -v
docker compose up -d
```

## Tài liệu chi tiết

* [Kiến trúc hệ thống, CSDL và REST API](docs/OVERVIEW.md)
* [Hướng dẫn chuẩn bị file Excel và Word để Import](docs/EXCEL_WORD_GUIDE.md)
