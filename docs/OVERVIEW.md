# Kiến trúc Hệ thống & Tầng Lõi

[Về trang chính](../README.md) · [Hướng dẫn import Excel / Word](EXCEL_WORD_GUIDE.md)

## Mục lục

1. [Ba tầng](#1-ba-tầng)
2. [Các luồng xử lý](#2-các-luồng-xử-lý)
3. [Tầng lõi `core/`](#3-tầng-lõi-core)
4. [Cơ sở dữ liệu](#4-cơ-sở-dữ-liệu)
5. [REST API](#5-rest-api)
6. [Kiểm thử offline](#6-kiểm-thử-offline)
7. [Giới hạn hiện tại](#7-giới-hạn-hiện-tại)
8. [Định hướng mở rộng](#8-định-hướng-mở-rộng)

## 1. Ba tầng

```mermaid
flowchart LR
    FE["frontend/<br/>HTML · CSS · JS"] -->|HTTP / JSON| API["api/<br/>FastAPI (19 API)"]
    API --> CORE["core/<br/>Nghiệp vụ & AI"]
    CORE -->|SQL| DB[("PostgreSQL 17<br/>+ pgvector")]
```

| Tầng | Thư mục | Trách nhiệm |
| --- | --- | --- |
| Giao diện | [`frontend/`](../frontend/) | Giao diện tối giản, cỡ chữ 15px, tách gọn 6 module JS (`js/api.js`, `js/m1.js`, `js/m2.js`, `js/m3.js`, `js/archive_questions.js`, `js/archive_exams.js`) phục vụ 3 module AI (có Real-time Auto-STS chạy ngầm, bảng ký tự `∑`, hiển thị tương đồng `%`) và tab **Kho lưu trữ** (`Kho câu hỏi` hỗ trợ Sửa có re-embed, Xóa mềm an toàn & phát sự kiện đồng bộ chéo 4 tab + `Kho đề thi` hiển thị giờ lưu VN `dd/mm/yyyy HH:MM`, hỗ trợ **Trộn xem trước** mã đề, xuất file & `Dùng lại ma trận`); gọi API tại `http://127.0.0.1:8000` |
| Xử lý | [`api/`](../api/), [`core/`](../core/) | `api/` kiểm tra hợp đồng dữ liệu (Pydantic) và trả HTTP/file; `core/` chứa toàn bộ thuật toán nghiệp vụ |
| Dữ liệu | [`database/`](../database/) | PostgreSQL 17 + `pgvector`: lược đồ 7 bảng, 5 chỉ mục, 4 mức Bloom và 2 học phần cơ sở (`DSA`, `CSDL`) khởi tạo |

Lý do tách `api/` khỏi `core/`: toàn bộ thuật toán lõi chạy và kiểm thử trực tiếp được mà không cần khởi động máy chủ HTTP hay PostgreSQL.

## 2. Các luồng xử lý

### 2.1. Kiểm tra trùng lặp (STS)

```mermaid
flowchart LR
    A[Câu hỏi mới] --> B["clean_question<br/>+ SHA-256"]
    B --> C{Trùng hash?}
    C -->|Có| D{Lệch đáp án<br/>MCQ?}
    D -->|Có| D1["NGHI_TRUNG<br/>(HASH_RULE)"]
    D -->|Không| D2["TRUNG<br/>(HASH)"]
    C -->|Không| E["Vector 768d<br/>+ Top-k cosine"]
    E --> G{Cosine}
    G -->|">= 0.85"| K{Dính luật<br/>hậu kiểm?}
    G -->|"0.65..0.85"| I[NGHI_TRUNG]
    G -->|"< 0.65"| J[MOI]
    K -->|Có| L[Hạ NGHI_TRUNG]
    K -->|Không| M[Giữ TRUNG]
```

Hai ngưỡng `0.85` và `0.65` là giá trị mặc định trong `sts.py`. Với ý con của câu hỏi nhiều ý (`ma_cau_cha IS NOT NULL`), hệ thống ghép ngữ cảnh 1 dòng đặt câu con lên trước `[Nội dung Con] | [Nội dung Cha]` lúc tính mã băm và mã hóa vector (để không bị cắt câu con khi đề dẫn dài, đồng thời vẫn lưu nguyên văn có bảo toàn `\n` ở CSDL). Khi kiểm tra trùng, hệ thống bỏ qua anh em cùng `ma_cau_cha_bo_qua`, chấm lại trên riêng phần nội dung Con nếu trùng nguyên văn đề dẫn Cha, và áp hậu kiểm `canh_bao_ngu_canh_cha` để phân biệt 2 câu con giống lời hỏi nhưng khác đề dẫn Cha.

Trên giao diện Web M1, ngoài nút kiểm tra thủ công (`ghi_log=true`, `top_k=5`), hệ thống tích hợp **Real-time Auto-STS** chạy ngầm (`ghi_log=false`, `top_k=5`, debounce `1,2` giây khi nhập từ `20` ký tự có chữ/số trở lên hoặc quét ngay khi rời ô `blur`/`focusout`, tự quét lại khi đổi phương án đúng MCQ, tự hủy request cũ qua `AbortController` và gắn badge trạng thái trực tiếp trên từng thẻ ý con). Ở luồng xem trước file import (`POST /api/cau-hoi/import/xem-truoc`), hệ thống đồng thời lọc trùng chéo nội bộ trong file (`HASH_NOI_BO`, mã `FILE-#<stt>`, miễn trừ ý con cùng `MaNhom`) và gom lô `embed_many` trước khi quét STS (`top_k=3`, `ghi_log=false`). Cosine không phải xác suất trùng; giao diện M1 và M2 hiển thị thống nhất theo thang phần trăm `XX.X%` (`>= 85.0%` Trùng, `65.0% – 85.0%` Nghi trùng, `< 65.0%` Mới) kèm tooltip `Cosine 0.xxxx` khi rê chuột.

Ví dụ yêu cầu gửi tới `POST /api/cau-hoi/kiem-tra-trung` (mặc định `top_k=10`, `ghi_log=true`):

```json
{
  "ma_mon_hoc": "DSA",
  "noi_dung": "Nguyên lý hoạt động của ngăn xếp (Stack) là gì?",
  "top_k": 5,
  "ghi_log": false,
  "dap_an_dung_noi_dung": "LIFO"
}
```

Kết quả gồm `ket_luan`, `trung_hash`, `thuat_toan`, `diem_cao_nhat`, `ung_vien` (kèm danh sách `ly_do_bay`), `noi_dung_da_lam_sach` và `ma_lich_su`.

### 2.2. Tìm kiếm liên quan (STR)

Hệ thống lấy ít nhất `max(100, 5 × top_k)` ứng viên gần nhất theo cosine (áp lọc cứng Học phần, Chương, Loại câu), sau đó xếp hạng tinh:

```text
Score = 0.70 × Sim_STS + 0.15 × Match_Bloom + 0.15 × Match_CLO
```

`Match_Bloom` và `Match_CLO` nhận `1` nếu khớp, `0` nếu không khớp. Khi người dùng bỏ qua tiêu chí nào, trọng số của tiêu chí đó được rút khỏi mẫu số để giữ thang điểm `[0, 1]`:

| Tiêu chí đã chọn | Công thức thực tế |
| --- | --- |
| Không chọn Bloom, CLO | `Sim` |
| Chỉ chọn Bloom | `(0.70 × Sim + 0.15 × Match_Bloom) / 0.85` |
| Chỉ chọn CLO | `(0.70 × Sim + 0.15 × Match_CLO) / 0.85` |
| Chọn cả hai | `0.70 × Sim + 0.15 × Match_Bloom + 0.15 × Match_CLO` |

Nhãn mức độ liên quan: `>= 0.75` là `RAT_LIEN_QUAN`, `>= 0.50` là `LIEN_QUAN`, còn lại là `IT_LIEN_QUAN`. Trên giao diện Web M2 (`top_k=15`), mỗi kết quả hiển thị đồng thời **Tổng hợp `%`** (kèm tooltip điểm STR 4 chữ số thập phân) và **Tương đồng `%`** (kèm tooltip Cosine), tự động đính khung trích dẫn **`Đề dẫn Cha`** cho các ý con (không lọt dòng đề dẫn Cha vào danh sách), và luôn lọc theo học phần đang chọn (đã bỏ ô *"Tìm trên tất cả học phần"* để tránh nhiễu liên môn; API vẫn giữ `ma_mon_hoc` tùy chọn). Nếu truy vấn chỉ gồm ký hiệu đặc biệt không có chữ/số, M2 nhắc chuyển sang lọc từ khóa chính xác `ILIKE` tại **Kho câu hỏi** (tab **Kho lưu trữ**).

```json
{
  "noi_dung": "thuật toán sắp xếp độ phức tạp O(n log n)",
  "ma_mon_hoc": "DSA",
  "top_k": 10,
  "bloom": 2,
  "clo": "CLO2"
}
```

### 2.3. Sinh đề thi tự động

```mermaid
sequenceDiagram
    participant U as Giảng viên
    participant A as API
    participant S as core/exam_generation
    participant D as PostgreSQL
    U->>A: POST /api/de-thi/sinh-thu (ma trận)
    A->>S: sinh_de_tu_dong
    S->>D: Lấy câu ứng viên (kèm số lần dùng, loại trừ N đề gần nhất)
    S->>S: Kiểm tra khả thi sớm (pre-check)
    S->>D: Lấy các cặp vượt ngưỡng tương đồng
    S->>S: Chọn câu (Backtracking + MRV)
    S->>S: Chia điểm tròn 10.00, đảo mã đề
    S-->>U: Đề xem trước (chưa lưu)
    U->>A: POST /api/de-thi (chốt lưu) hoặc POST /api/de-thi/xuat-truoc
    A->>D: Lưu de_thi & chi_tiet_de_thi / Xuất .docx UNETI
```

* **Backtracking** (quay lui): chọn thử từng câu, gặp ngõ cụt thì lùi lại chọn phương án khác.
* **MRV** (ràng buộc hẹp nhất trước): ưu tiên lấp nhóm còn ít ứng viên nhất để phát hiện ngõ cụt sớm.
* Thứ tự ưu tiên chọn câu: `so_lan_da_dung` thấp nhất → ít xung đột cosine nhất → ngẫu nhiên theo `seed`.
* **Ngân sách kép & phân biệt lỗi:** giới hạn tối đa `50.000` bước duyệt **hoặc** `5,0` giây (`SO_BUOC_DUYET_TOI_DA` / `THOI_GIAN_GIAI_TOI_DA_GIAY`) để tránh treo tiến trình, phân biệt rõ thông báo **Hết thời gian / ngân sách (`Timeout`)** với **Vô nghiệm thật sự** (không tồn tại tổ hợp thỏa đồng thời ma trận và đồ thị xung đột).
* Ngưỡng tránh trùng ý trong cùng một đề mặc định là `0.70` (độc lập với hai ngưỡng `0.65` / `0.85` của STS).
* **Câu hỏi nhiều ý (`GROUP_ESSAY` / `GROUP_MCQ`) & loại trừ nguyên khối:** Câu đơn và cụm Cha–Con được gom thành các khối nguyên tử (`ExamUnit`). Khi bật `loai_tru_n_de_gan_nhat > 0`, nếu bất kỳ ý con nào xuất hiện trong `N` đề gần nhất (hoặc nhóm bị khuyết ý do xóa mềm) thì toàn khối được loại khỏi bể ứng viên. Ma trận đề đếm theo đơn vị ý con; xung đột cosine được nâng lên cấp khối; chia điểm theo trọng số (hoặc chia đều) luôn đảm bảo tổng điểm toàn đề chính xác `10.00`; khi đảo mã đề chỉ đảo vị trí giữa các khối (giữ nguyên thứ tự ý con trong nhóm và vẫn đảo A/B/C/D của từng câu `GROUP_MCQ`).
* Trên giao diện Web, thang điểm cố định mặc định là `10` và `seed` do hệ thống tự sinh ngầm để tối giản thao tác cho giảng viên; API vẫn hỗ trợ truyền tùy chỉnh `tong_diem` và `seed`.

Ví dụ ma trận 20 câu:

```json
{
  "ma_mon_hoc": "DSA",
  "tieu_de": "Đề thi kết thúc học phần",
  "tong_so_cau": 20,
  "thoi_gian_lam_bai": 60,
  "phan_bo_bloom": { "1": 8, "2": 6, "3": 4, "4": 2 },
  "nguong_tuong_dong_toi_da": 0.7,
  "so_ma_de": 2,
  "seed": 2026
}
```

Lưu ý: khóa của `rang_buoc_chuong` là `ma_chuong` trong CSDL (lấy từ `GET /api/danh-muc`), mỗi ràng buộc có dạng `[tối thiểu, tối đa]`.

## 3. Tầng lõi `core/`

### 3.1. Ba file nền

#### [`clean.py`](../core/clean.py) — làm sạch và chuẩn hóa

| Hàm | Nhiệm vụ |
| --- | --- |
| `clean_question` | Chuẩn hóa Unicode NFC, đổi dấu Word, bảo toàn xuống dòng `\n` trong nội dung lưu nhưng gộp 1 dòng khi băm, gỡ tiền tố `Câu 1:`; trả `clean_text` và `content_hash` |
| `tao_ma_bam`, `tao_ma_bam_nhom`, `ghep_ngu_canh_cau_con` | Sinh SHA-256 cho câu đơn (ghép đáp án đúng với MCQ), khối nhóm Cha–Con và chuỗi ngữ cảnh `[Con] \| [Cha]` |
| `o_thanh_chuoi` | Đổi ô Excel sang chuỗi, chuẩn hóa `1.0` thành `1` |
| `bo_dau_thuong`, `chuan_hoa_khoa_cot` | Bỏ dấu tiếng Việt, chuyển thường để khớp tên cột linh hoạt |
| `chuan_hoa_loai_cau`, `chuan_hoa_kieu_hien_thi` | Chuẩn hóa về `MCQ`, `ESSAY`, `GROUP_MCQ`, `GROUP_ESSAY` (`TULUAN_CHUM`) và kiểu hiển thị `""` / `"chum"` |
| `chuan_hoa_chuong`, `chuan_hoa_thu_tu_y`, `chuan_hoa_trong_so` | Chuẩn hóa số/tên chương, thứ tự ý con (`1, 2...` / `a, b...`) và trọng số điểm dương |
| `chuan_hoa_bloom`, `chuan_hoa_clo`, `chuan_hoa_dap_an_mcq` | Chuẩn hóa về `1..4`, `CLO<n>`, `A..D` |

#### [`embed.py`](../core/embed.py) — mã hóa vector

| Hàm | Nhiệm vụ |
| --- | --- |
| `load_model` | Nạp mô hình `bkai-foundation-models/vietnamese-bi-encoder` một lần (singleton) |
| `segment_text` | Tách từ tiếng Việt bằng `pyvi` (`ViTokenizer.tokenize`) đúng chuẩn huấn luyện của mô hình |
| `embed_many`, `embed_one` | Sinh vector `float32` 768 chiều đã chuẩn hóa L2 (`normalize_embeddings=True`) |

Văn bản đã tách từ chỉ dùng khi mã hóa, không lưu vào CSDL. Cột `ten_model` đảm bảo không so lẫn vector của các mô hình khác nhau.

`core/embed.py` đóng vai trò lớp bọc mã hóa vector, giúp thay mô hình embedding tập trung tại một điểm; lưu ý đồng bộ số chiều vector (`768`) ở CSDL nếu đổi sang mô hình khác chiều.

#### [`db.py`](../core/db.py) — truy cập dữ liệu

| Nhóm | Hàm |
| --- | --- |
| Kết nối | `get_connection` |
| Nhập liệu & Kho câu hỏi | `subject_exists`, `question_exists`, `find_by_hash`, `find_by_hash_excluding_ids`, `insert_question`, `insert_question_group`, `find_or_create_chapter`, `chapter_belongs_to_subject`, `list_questions`, `get_question_unit_for_edit`, `update_question_unit`, `soft_delete_question` |
| Truy hồi AI | `search_top_k`, `search_str_candidates`, `insert_duplicate_log` |
| Đề thi | `get_exam_candidates`, `get_conflict_pairs`, `get_max_pair_similarity`, `save_exam`, `list_exams`, `get_exam_detail`, `delete_exam` |
| Danh mục | `get_overview`, `get_catalog`, `create_subject` |

Toàn bộ truy vấn dùng tham số hóa `%s` (chống SQL injection) và tính khoảng cách cosine trực tiếp trên PostgreSQL bằng toán tử `<=>` của pgvector.

### 3.2. `ingestion/` — đọc file và lưu ngân hàng

| File | Hàm | Nhiệm vụ |
| --- | --- | --- |
| [`reader.py`](../core/ingestion/reader.py) | `doc_file_client`, `doc_excel_upload`, `doc_word_upload` | Đọc `.xlsx`, `.docx` thành danh sách câu và danh sách lỗi định dạng |
| [`import_data.py`](../core/ingestion/import_data.py) | `chuan_hoa_du_lieu_cau_hoi`, `luu_mot_cau`, `luu_nhieu_cau`, `cap_nhat_cau_hoi` | Chuẩn hóa bản ghi, lọc trùng mã băm theo học phần và nội bộ file, lưu nhóm Cha–Con nguyên tử, tự tạo chương, mã hóa lô vector, lưu DB và cập nhật câu đơn/nhóm kèm tự động re-hash & re-embed |

### 3.3. `sts_processing/` — kiểm tra trùng lặp

| File | Thành phần | Nhiệm vụ |
| --- | --- | --- |
| [`sts.py`](../core/sts_processing/sts.py) | `kiem_tra_trung`, `phan_loai`, `kiem_tra_nguong`, `ap_hau_kiem`, `danh_gia_ung_vien`, `tao_phu_thuoc_that`; lớp `UngVien`, `KetQuaKiemTra`, `PhuThuoc` | Điều phối kiểm tra 2 tầng (Hash → Cosine Top-k) và áp hậu kiểm |
| [`sts_rules.py`](../core/sts_processing/sts_rules.py) | `kiem_tra_bay`, `canh_bao_dap_an_mcq`, `canh_bao_ngu_canh_cha` | Bộ luật hậu kiểm bắt các cặp câu dễ dương tính giả ở Bi-Encoder |

Năm nhóm luật hậu kiểm trong `sts_rules.py`:

| Luật | Ví dụ cặp bị hạ xuống `NGHI_TRUNG` |
| --- | --- |
| Lệch phủ định (loại trừ cụm `"không gian"`) | `"đúng về Stack"` và `"không đúng về Stack"` |
| Cặp thuật ngữ đối lập | `BFS`/`DFS`, `LIFO`/`FIFO`, `tăng dần`/`giảm dần`, `tiền`/`trung`/`hậu thứ tự` |
| Sai khác số liệu | `"mảng 5 phần tử"` và `"mảng 10 phần tử"` |
| Khác nội dung đáp án đúng MCQ | `O(1)` và `O(n)` |
| Khác đề dẫn Cha (`canh_bao_ngu_canh_cha`) | Hai câu con giống lời hỏi (`"Tính độ phức tạp"`) nhưng thuộc hai đề dẫn Cha khác nhau |

### 3.4. `str_processing/` — tìm kiếm liên quan

[`str.py`](../core/str_processing/str.py) gồm `tim_kiem_lien_quan`, `tinh_diem_lien_quan`, `tao_phu_thuoc_that` và các lớp `CauHoiLienQuan`, `KetQuaTimKiem`, `PhuThuocSTR`.

### 3.5. `exam_generation/` — sinh đề và xuất Word

| File | Thành phần | Nhiệm vụ |
| --- | --- | --- |
| [`models.py`](../core/exam_generation/models.py) | `MaTranDeThi`, `CauHoiTrongDe`, `ExamUnit`, `MaDeThi`, `KetQuaSinhDe`, `PhuThuocSinhDe`; `gom_thanh_khoi`, `kiem_tra_ma_tran`, `trich_dap_an`, `trich_clo`, `trich_loai_cau`, `tao_ma_hien_thi` | Cấu trúc dữ liệu, gom khối nguyên tử và kiểm tra hợp lệ ma trận |
| [`solver.py`](../core/exam_generation/solver.py) | `khoi_hop_le_tinh`, `kiem_tra_kha_thi`, `xay_do_thi_xung_dot`, `giai_chon_cau` | Pre-check khả thi, dựng đồ thị xung đột và giải Backtracking + MRV (ngân sách `50.000` bước / `5,0` giây, trả cờ `het_ngan_sach`) |
| [`variants.py`](../core/exam_generation/variants.py) | `phan_bo_diem`, `phan_bo_diem_theo_trong_so`, `chuyen_sang_cau_trong_de`, `co_the_dao_lua_chon`, `sinh_cac_ma_de`, `tong_hop_thong_ke` | Chia điểm đều hoặc theo trọng số tròn `10.00`, bảo vệ câu có *"Tất cả các phương án trên"*, đảo mã đề xác định theo `SHA-256(seed:ma_de)` |
| [`question_gen.py`](../core/exam_generation/question_gen.py) | `sinh_de_tu_dong`, `tao_phu_thuoc_that` | Nối toàn bộ luồng sinh đề và phân tách thông báo Timeout vs Vô nghiệm |
| [`exam_export.py`](../core/exam_generation/exam_export.py) | `xuat_de_thi_docx`, `xuat_dap_an_docx`, `xuat_bo_de_zip` | Xuất file `.docx` (đề phát sinh viên tách riêng đáp án & hướng dẫn chấm) theo biểu mẫu hành chính **UNETI** (khung tiêu đề 2 cột: Trường ĐH Kinh tế - Kỹ thuật Công nghiệp / Khoa CNTT bên trái, loại đề – học phần – thời gian – trường động `NUMPAGES` bên phải; khung hộp ngữ liệu đóng viền cho câu chùm; gom khối đồng bộ `GROUP_MCQ` giữa đề và đáp án; **bảng đáp án trắc nghiệm dàn ngang** tối đa 10 câu/bảng tự động 2 hàng khi đồng điểm hoặc 3 hàng khi khác trọng số; khung ký duyệt đề) và đóng gói `.zip` trong RAM |

## 4. Cơ sở dữ liệu

Định nghĩa tại [`database/init_db.sql`](../database/init_db.sql): PostgreSQL 17, 7 bảng, 5 chỉ mục, sử dụng extension `vector`.

```mermaid
flowchart LR
    MH[mon_hoc] -->|1-N| CH[chuong]
    MH -->|1-N| DT[de_thi]
    CH -->|1-N| Q[cau_hoi]
    BL[muc_do_bloom] -->|1-N| Q
    DT -->|1-N| CT[chi_tiet_de_thi]
    Q -->|1-N| CT
    Q -->|1-N| LS[lich_su_kiem_tra_trung]
```

| Bảng | Các cột chính |
| --- | --- |
| `mon_hoc` | `ma_mon_hoc` (PK), `ten_mon_hoc`, `mo_ta` |
| `chuong` | `ma_chuong` (PK, tự tăng), `ma_mon_hoc` (FK), `ten_chuong`, `thu_tu` |
| `muc_do_bloom` | `ma_muc_do` (PK), `ten_muc_do`, `mo_ta` |
| `cau_hoi` | `ma_cau_hoi` (PK, tự tăng), `ma_chuong` (FK), `ma_muc_do` (FK), `ma_cau_cha` (FK tự tham chiếu `ON DELETE CASCADE`, `NULL` với câu đơn/Cha), `thu_tu_y` (`SMALLINT`), `noi_dung`, `dap_an` (`JSONB`), `ma_bam` (`CHAR(64)`), `vector_noi_dung` (`vector(768)`), `ten_model`, `ngay_tao` (`TIMESTAMPTZ`), `trang_thai` (`BOOLEAN DEFAULT TRUE`, xóa mềm giữ nguyên đề cũ) |
| `de_thi` | `ma_de_thi` (PK), `ma_mon_hoc` (FK), `tieu_de`, `thoi_gian_lam_bai`, `tong_so_cau`, `ngay_tao` (`TIMESTAMPTZ`, UI hiển thị múi giờ `Asia/Ho_Chi_Minh`) |
| `chi_tiet_de_thi` | `ma_de_thi` (FK, `ON DELETE CASCADE`), `ma_cau_hoi` (FK), `thu_tu`, `diem` (`NUMERIC(5,2)`); PK `(ma_de_thi, ma_cau_hoi)` |
| `lich_su_kiem_tra_trung` | `ma_lich_su` (PK), `ma_cau_hoi_goc` (FK, có thể trống), `noi_dung_kiem_tra`, `ma_cau_hoi_trung` (FK), `diem_tuong_dong`, `thuat_toan_su_dung`, `ngay_kiem_tra` (`TIMESTAMPTZ`) |

| Chỉ mục | Cột | Mục đích |
| --- | --- | --- |
| `idx_chi_tiet_de_thi_cau_hoi` | `chi_tiet_de_thi(ma_cau_hoi)` | Đếm tần suất đã sử dụng của câu hỏi |
| `idx_de_thi_mon_ngay` | `de_thi(ma_mon_hoc, ngay_tao DESC)` | Truy vấn nhanh N đề gần nhất |
| `uq_cau_hoi_ma_bam` | `cau_hoi(ma_chuong, ma_bam) WHERE trang_thai = TRUE` | Chặn trùng mã băm trong cùng một chương |
| `idx_cau_hoi_vector` | HNSW trên `vector_noi_dung (vector_cosine_ops)` | Tìm láng giềng gần nhất theo cosine |
| `idx_cau_hoi_cha` | `cau_hoi(ma_cau_cha) WHERE ma_cau_cha IS NOT NULL` | Truy vấn nhanh các ý con thuộc cùng câu hỏi nhiều ý |

Metadata câu hỏi (`loai_cau`, `clo`, `muc_do_van_dung`, `dap_an_dung`, cùng các khóa tùy chọn: `lua_chon` chỉ lưu với `MCQ`, `trong_so` chỉ lưu khi có trọng số dương `(0, 1000]`, và `kieu_hien_thi: "chum"` chỉ lưu trên dòng đề dẫn Cha `GROUP_ESSAY` chùm) được lưu thống nhất trong cột `cau_hoi.dap_an` (`JSONB`):

```json
{
  "loai_cau": "MCQ",
  "clo": "CLO1",
  "muc_do_van_dung": "",
  "dap_an_dung": "B",
  "lua_chon": { "A": "FIFO", "B": "LIFO", "C": "Ngẫu nhiên", "D": "Ưu tiên" }
}
```

## 5. REST API

Tổng cộng **19 endpoints** (chi tiết schema xem tại Swagger `/docs` hoặc [`api/schemas.py`](../api/schemas.py)):

| # | Phương thức | Đường dẫn | Chức năng | Tham số chính | Mã thành công |
| --- | --- | --- | --- | --- | --- |
| 1 | GET | `/api/health` | Trạng thái server & tên mô hình | | 200 |
| 2 | GET | `/api/tong-quan` | Tổng số câu hỏi, số học phần | | 200 |
| 3 | GET | `/api/danh-muc` | Danh sách học phần, chương, Bloom | `ma_mon_hoc` | 200 |
| 4 | POST | `/api/mon-hoc` | Thêm học phần mới | `ma_mon_hoc`, `ten_mon_hoc`, `mo_ta` | 201 |
| 5 | GET | `/api/cau-hoi` | Duyệt kho câu hỏi theo trang đơn vị gốc (kèm `so_de_dang_dung`) | `ma_mon_hoc`, `chuong`, `bloom`, `loai_cau`, `tu_khoa`, `trang`, `kich_thuoc_trang` | 200 |
| 6 | POST | `/api/cau-hoi/kiem-tra-trung` | Kiểm tra trùng lặp STS | `noi_dung`, `ma_mon_hoc`, `noi_dung_cha`, `ma_cau_hoi_bo_qua`, `ma_cau_cha_bo_qua`, `top_k` (`1..20`, =10), `ghi_log` (=true), `dap_an_dung_noi_dung` | 200 |
| 7 | POST | `/api/cau-hoi` | Lưu một câu hỏi (đơn hoặc nhóm Cha–Con trong 1 transaction) | `ma_mon_hoc`, `noi_dung`, `chuong`, `bloom`, `clo`, `muc_do_van_dung`, `loai_cau`, `kieu_hien_thi`, `trong_so`, `lua_chon`, `dap_an`, `cac_y_con` | 201 *(kèm `TRUNG_HASH` nếu đã tồn tại)* |
| 8 | PUT | `/api/cau-hoi/{ma_cau_hoi}` | Sửa an toàn câu đơn / khối nhóm (giữ loại câu & số ý con, tự re-hash & re-embed) | `noi_dung`, `ma_chuong`, `bloom`, `clo`, `trong_so`, `lua_chon`, `dap_an`, `cac_y_con` | 200 |
| 9 | DELETE | `/api/cau-hoi/{ma_cau_hoi}` | Xóa mềm câu đơn hoặc cả khối nhóm Cha–Con (giữ nguyên đề đã lưu) | | 200 |
| 10 | POST | `/api/cau-hoi/import/xem-truoc` | Đọc file & quét trùng STS | multipart: `file`, `ma_mon_hoc`, `kiem_tra_sts` | 200 |
| 11 | POST | `/api/cau-hoi/import/luu` | Lưu danh sách câu đã duyệt | `ma_mon_hoc`, `danh_sach`, `chuong_mac_dinh`, `bloom_mac_dinh`, `clo_mac_dinh` | 200 |
| 12 | POST | `/api/tim-kiem` | Tìm kiếm liên quan STR | `noi_dung`, `ma_mon_hoc`, `top_k` (`1..50`, =10), `ma_chuong`, `bloom`, `clo`, `loai_cau`, `ma_cau_hoi_bo_qua` | 200 |
| 13 | POST | `/api/de-thi/sinh-thu` | Sinh đề xem trước (không lưu) | ma trận đề ở mục 2.3 | 200 |
| 14 | POST | `/api/de-thi` | Chốt lưu đề thi | `ma_de_thi` (tùy chọn), `tieu_de`, `ma_mon_hoc`, `thoi_gian_lam_bai`, `chi_tiet` | 201 |
| 15 | GET | `/api/de-thi` | Danh sách đề đã lưu | `ma_mon_hoc`, `limit` | 200 |
| 16 | GET | `/api/de-thi/{ma_de_thi}` | Xem chi tiết đề đã lưu | | 200 |
| 17 | DELETE | `/api/de-thi/{ma_de_thi}` | Xóa đề đã lưu | | 200 |
| 18 | GET | `/api/de-thi/{ma_de_thi}/xuat` | Xuất `.docx` / `.zip` từ đề đã lưu | `loai` (`de`/`dap_an`/`zip`), `so_ma_de`, `ma_de`, `ten_truong`, `ten_khoa` | 200 |
| 19 | POST | `/api/de-thi/xuat-truoc` | Xuất `.docx` / `.zip` từ đề xem trước | `loai` (`de`/`dap_an`/`zip`), `tieu_de`, `ma_mon_hoc`, `ten_mon_hoc`, `thoi_gian_lam_bai`, `ma_de`, `ten_truong`, `ten_khoa`, `cac_cau` *(bắt buộc với `de`/`dap_an`)*, `cac_ma_de` *(với `zip`)* | 200 |

Phân bố file: endpoint 1 ở [`main.py`](../api/main.py), 2–11 ở [`routes_m1.py`](../api/routes_m1.py), 12 ở [`routes_m2.py`](../api/routes_m2.py), 13–19 ở [`routes_m3.py`](../api/routes_m3.py).

Mã lỗi HTTP thường gặp: `400` (trùng mã học phần, ký tự NUL ở query/path/form hoặc sai quy tắc nghiệp vụ), `404` (không tìm thấy câu hỏi cần sửa/xóa hoặc không tìm thấy đề thi đã lưu), `409` (trùng mã đề), `413` (file > 15 MB), `422` (sai kiểu dữ liệu, vượt biên hoặc > 1.000 bản ghi/lần), `503` (mất kết nối PostgreSQL).

Kiểm định biên an toàn ([`schemas.py`](../api/schemas.py), [`routes_m1.py`](../api/routes_m1.py), [`routes_m3.py`](../api/routes_m3.py)): chặn ký tự NUL (`\x00`) trên mọi chuỗi body/query/path/tên file; siết biên số nguyên khớp kiểu cột PostgreSQL (`thu_tu_y` `1..32.767`, `ma_chuong`/`trang` `1..2.147.483.647`, `ma_cau_hoi` `<= BIGINT`, `bloom` `1..4`, `trong_so` `(0, 1000]`, `tong_so_cau` `1..200`, `so_ma_de` `1..20`); giới hạn `noi_dung <= 5.000` ký tự (`<= 2.000` cho tìm kiếm), file import `<= 15 MB` và `<= 1.000` bản ghi/lần.

## 6. Kiểm thử offline

Các hàm điều phối nhận phụ thuộc qua tham số `phu_thuoc` (Dependency Injection), giúp thay thế DB và mô hình AI bằng hàm giả khi chạy unit test:

| File | Phạm vi kiểm tra |
| --- | --- |
| [`test_m1_sts.py`](../tests/test_m1_sts.py) | Làm sạch, luật bắt bẫy, nhánh `HASH_RULE`, tách hash MCQ, ngữ cảnh Cha–Con, đọc Excel (gồm `MaNhom`/`ThuTuY`/`KieuHienThi`/`TrongSo`) & Word (đoạn văn + bảng 6 dạng) |
| [`test_m1_db_api.py`](../tests/test_m1_db_api.py) | Truy vấn DB (lọc dòng Cha, `LEFT JOIN` Cha–Con), CRUD sửa/xóa mềm câu hỏi (`PUT`/`DELETE` kèm re-hash & re-embed), lưu nhóm Cha–Con nguyên tử, API M1, CORS `expose_headers` và lỗi hệ thống |
| [`test_m2_str.py`](../tests/test_m2_str.py) | Công thức trọng số động, xếp hạng, tham số sai, kiểm tra không trùng route API |
| [`test_m3_generation.py`](../tests/test_m3_generation.py) | Kiểm tra ma trận, pre-check, gom khối `ExamUnit`, chọn câu tránh xung đột cấp khối, chia điểm trọng số tròn 10.00, đảo mã đề, bảng đáp án ngang 2–3 hàng, đồng bộ gom khối `GROUP_MCQ` và xuất `.docx`/`.zip` |

Tổng số ca kiểm thử `pytest` offline thực thi hiện tại là **133 passed** (chạy trên Windows bằng `.venv\Scripts\python.exe -m pytest tests/ -q`, kèm kiểm tra tĩnh `.venv\Scripts\ruff.exe check .` và `.venv\Scripts\mypy.exe --ignore-missing-imports --explicit-package-bases core api`). File [`.pre-commit-config.yaml`](../.pre-commit-config.yaml) cấu hình chạy tự động cả 3 bước.

Ngoài bộ unit test offline, [`scripts/smoke_e2e.py`](../scripts/smoke_e2e.py) cung cấp kịch bản kiểm thử tích hợp đầu–cuối **9 bước** chạy trên PostgreSQL 17 + FastAPI + Bi-Encoder thật (dùng học phần tạm `ZZSMOKE`, tự dọn sạch và đối chiếu snapshot giữ nguyên 100% dữ liệu sau khi chạy).

## 7. Giới hạn hiện tại

* Chưa có hệ thống đăng nhập/phân quyền và CORS đang mở `*`, phù hợp chạy trong mạng nội bộ / máy cá nhân.
* Thao tác tạo học phần mới thực hiện qua API (`POST /api/mon-hoc` trên Swagger) nhằm giữ giao diện web tối giản, dễ sử dụng cho giảng viên.
* Các ngưỡng mặc định (`0.85`, `0.65`, `0.70`) là cấu hình khởi tạo và có thể hiệu chỉnh thêm bằng bộ 14 cặp kiểm thử `CapTrung_TestSTS` trong file mẫu.
* Chỉ mục duy nhất `uq_cau_hoi_ma_bam` ở tầng CSDL chặn trùng mã băm trong cùng một chương; kiểm tra trùng mã băm toàn học phần được xử lý ở tầng ứng dụng.
* Mô hình `bkai-foundation-models/vietnamese-bi-encoder` hiện dùng làm mô hình khởi tạo/thử nghiệm cho tiếng Việt; khi cần nâng cấp hoặc đổi mô hình embedding khác, chỉ cần cập nhật tại `core/embed.py` (và đồng bộ kích thước vector trong CSDL nếu đổi số chiều).

## 8. Định hướng mở rộng

Các tính năng sau **chưa triển khai** trong phiên bản hiện tại:

* So sánh độ tương đồng đa phương thức cho câu hỏi có hình vẽ/sơ đồ (kết hợp embedding văn bản và embedding ảnh).
* Bộ đọc file Word (`.docx`) **dạng đoạn văn tự do** cho câu hỏi nhóm `GROUP_ESSAY` / `GROUP_MCQ` (hiện Word **dạng Bảng / Table**, Excel, tầng CSDL, giao diện Web 6 dạng, Solver và xuất `.docx` UNETI đã hỗ trợ đầy đủ cả 6 dạng; Word dạng đoạn văn giới hạn ở câu đơn và MCQ Type K).
* Phân quyền vai trò (Giảng viên ra đề, Trưởng bộ môn duyệt đề, Quản trị viên).
