# GEMINI.md — Smart Question Bank AI (`llm-exam-question-bank`)

## Phạm vi & Nguyên tắc
- Dự án quy mô **Bài tập lớn / Đồ án** (biểu mẫu UNETI): ưu tiên code sạch, chạy ổn định, dễ đọc, dễ giải trình khi bảo vệ.
- **KHÔNG** tự ý thêm ORM (SQLAlchemy), JWT/Auth, Redis, Celery, Docker hóa FastAPI, CI phức tạp hay framework frontend (React/Vue/Tailwind).
- Chỉ sửa đúng phần liên quan; **không** refactor lan man code cũ đang chạy ổn định khi không được yêu cầu.
- Không tự ý thay đổi các ngưỡng mặc định (`0.85`, `0.65`, `0.70`) hoặc giới hạn import (`15 MB`, `1.000 câu/lần`) trừ khi được yêu cầu rõ.
- File `GEMINI.md` này là luật ưu tiên cao nhất; khi kích hoạt các skill/agent bên ngoài, luôn lược bỏ mọi bước gây phình phạm vi đồ án (không tự tạo thư mục `docs/adr/`, không thêm CI/CD hay tầng trừu tượng thừa).

## Kiến trúc 3 tầng & Ranh giới phụ thuộc
- Luồng phụ thuộc một chiều (không import vòng tròn):
  `frontend/` (Vanilla HTML/CSS/JS) → `api/` (FastAPI + Pydantic) → `core/<module>/` (nghiệp vụ thuần) → `core/{clean,embed,db}.py` → PostgreSQL 17 + `pgvector`.
- **`api/`**: Chỉ validate input (`schemas.py`), điều phối gọi `core/`, map lỗi sang HTTP status và trả JSON/file. **Cấm viết SQL** trong `routes_*.py`; không thêm import `psycopg2` mới ở tầng route (lỗi kết nối DB xử lý tập trung tại `api/main.py`; chỉ giữ phạm vi bắt lỗi `psycopg2` hiện có ở `routes_m3.py` nếu không cần đụng tới).
- **`core/db.py`**: Điểm truy cập PostgreSQL duy nhất; mọi truy vấn bắt buộc dùng tham số hóa `%s`, không nối chuỗi dữ liệu người dùng.
- **`core/clean.py`, `core/sts_processing/sts_rules.py`, `core/exam_generation/{models,solver,variants}.py`**: Giữ thuần Python trên RAM, không chạm DB hay model AI.
- Các hàm điều phối lõi (`sts`, `str`, `question_gen`) dùng **Dependency Injection** qua dataclass `PhuThuoc*` và lazy-import `core.db` / `core.embed` bên trong `tao_phu_thuoc_that()`.

## CSDL & Mô hình AI
- Lược đồ gốc: `database/init_db.sql` (7 bảng: `mon_hoc`, `chuong`, `muc_do_bloom`, `cau_hoi`, `de_thi`, `chi_tiet_de_thi`, `lich_su_kiem_tra_trung`).
- Metadata câu hỏi (`loai_cau`, `clo`, `muc_do_van_dung`, `dap_an_dung`, `lua_chon`) lưu trong `cau_hoi.dap_an` (`JSONB`).
- Embedding cố định: `bkai-foundation-models/vietnamese-bi-encoder` (768 chiều, L2-normalized), luôn tách từ tiếng Việt bằng `pyvi` (`ViTokenizer.tokenize`) trước khi mã hóa, **không** lưu chuỗi đã tách từ vào DB.

## Quy ước Frontend & Thiết kế chủ ý
- Giao diện cố ý tối giản cho giảng viên: **KHÔNG** tự thêm lại nút tạo học phần trên UI (tạo qua Swagger `POST /api/mon-hoc`), **KHÔNG** thêm lại ô *"Tìm trên tất cả học phần"* trên UI M2, giữ thang điểm mặc định `10` và `seed` tự sinh ngầm trên Web.
- Mọi dữ liệu từ API hoặc người dùng khi render qua `innerHTML` trong `frontend/js/` bắt buộc đi qua hàm `esc()` trong `frontend/js/api.js`.
- Trước khi thay đổi mã HTTP hoặc cấu trúc JSON trả về ở `api/`, bắt buộc đối chiếu `frontend/js/` để không làm gãy giao diện.

## Quy ước code & Đồng bộ tài liệu
- Python 3.12+, bắt buộc `from __future__ import annotations` ở đầu file mới.
- Giữ thống nhất đặt tên tiếng Việt không dấu cho hàm nghiệp vụ, biến domain và khóa JSON API (`ma_mon_hoc`, `noi_dung`, `ket_luan`...). Không đặt tên file mới trùng builtin Python (tránh kiểu `str.py`).
- Khi viết code mới hoặc sửa vùng liên quan, tái sử dụng hằng số/helper có sẵn (không copy-paste thêm `ten_truong`/`ten_khoa`, `ma_hien_thi`, hàm sanitize tên file); không tự gom code cũ đang ổn ở các file không liên quan.
- Khi thay đổi endpoint, schema, bảng DB hoặc quy tắc import Excel/Word, cập nhật đồng bộ `README.md`, `docs/OVERVIEW.md`, `docs/EXCEL_WORD_GUIDE.md`.

## An toàn vận hành & Quy trình rà soát (Bắt buộc)
- **KHÔNG** chạy `docker compose down -v`, không `DROP`/`TRUNCATE` dữ liệu DB cục bộ, không sửa/in/commit `.env`, không ghi đè dữ liệu gốc `data/*.xlsx`.
- **KHÔNG** tự cài thêm thư viện (`pip install`) hoặc đổi phiên bản trong `requirements.txt`, không chạy `git push` hoặc `git reset --hard`, không tự chạy `uvicorn` (nạp model AI và giữ treo terminal).
- **Quy trình rà soát lỗi:** Liệt kê phát hiện trước — phân loại rõ `Lỗi thật` / `Rủi ro` / `Góp ý nhỏ` kèm tên file, số dòng và tác động thực tế — rồi **chờ xác nhận trước khi sửa mã nguồn**.
- Thực hiện sửa theo từng nhóm lỗi nhỏ độc lập, xong nhóm nào chạy kiểm thử xác nhận ngay nhóm đó.

## Kiểm thử & Chất lượng
- Mọi tính năng mới hoặc sửa lỗi logic trong `core/` phải kèm unit test offline trong `tests/` (không cần Docker hay tải model AI).
- Trên máy Windows này, luôn chạy test bằng Python trong môi trường ảo: `.venv\Scripts\python.exe -m pytest tests/ -q` (không gọi `python` hệ thống).
- Chỉ chạy `ruff` / `mypy` nếu đã cài sẵn bằng đúng lệnh chuẩn: `.venv\Scripts\ruff.exe check .` và `.venv\Scripts\mypy.exe --ignore-missing-imports --explicit-package-bases core api` (hoặc `pre-commit run --all-files`); nếu thiếu công cụ thì báo lại thay vì tự cài đặt.
- Trước khi chốt thay đổi, xác nhận toàn bộ bộ test offline đều xanh.