# Hướng dẫn Chuẩn bị File Excel và Word để Import

[Về trang chính](../README.md) · [Kiến trúc hệ thống](OVERVIEW.md)

Quy chuẩn dưới đây đối chiếu trực tiếp với [`core/ingestion/reader.py`](../core/ingestion/reader.py) và [`core/clean.py`](../core/clean.py). File dữ liệu mẫu: [`data/kho_cau_hoi.xlsx`](../data/kho_cau_hoi.xlsx).

## 1. Quy trình và giới hạn

```mermaid
flowchart LR
    A["Chọn học phần"] --> B["Chọn file .xlsx / .docx"]
    B --> C["Xem trước:<br/>đọc file & quét trùng STS"]
    C --> D["Chọn câu cần nạp"]
    D --> E["Lưu:<br/>chuẩn hóa, lọc hash, sinh vector"]
```

Học phần phải tồn tại trong CSDL trước khi import (tạo qua `POST /api/mon-hoc` trên Swagger nếu chưa có). Học phần được chọn trên thanh công cụ của giao diện, không đọc từ nội dung file.

| Giới hạn | Giá trị |
| --- | --- |
| Định dạng hỗ trợ | `.xlsx`, `.docx` (không nhận `.xlsm`, `.doc` cũ) |
| Dung lượng tối đa | 15 MB / file |
| Số câu tối đa mỗi lần | 1.000 câu |

## 2. Quy chuẩn file Excel (`.xlsx`)

Bộ đọc tự quét **15 dòng đầu của mọi sheet** và chọn đúng **một** sheet có cột nội dung khớp nhiều cột hợp lệ nhất (tự bỏ qua các sheet phụ như `DanhMucChuong`, `CapTrung_TestSTS`).

### 2.1. Tên cột được nhận diện

Không phân biệt chữ hoa/thường, dấu tiếng Việt, khoảng trắng hay dấu gạch dưới (`Nội dung`, `noi_dung`, `NoiDung` đều như nhau):

| Trường | Bắt buộc | Các tên cột hợp lệ |
| --- | :---: | --- |
| Nội dung câu hỏi | **Có** | `noidung`, `noidungcauhoi`, `cauhoi`, `debai`, `question`, `content` |
| Chương / Chủ đề | Có *(hoặc điền mặc định)* | `chuong`, `sochuong`, `tenchuong`, `chude`, `chapter`, `topic` |
| Mức độ Bloom | Có *(hoặc điền mặc định)* | `bloom`, `mucdobloom`, `mucdo`, `capdo`, `level` |
| Chuẩn đầu ra (CLO) | Không | `clo`, `chuandaura`, `cdr` |
| Mức độ vận dụng | Không | `mucdovandung`, `dokho`, `difficulty` |
| Loại câu | Không | `loaicau`, `loai`, `loaicauhoi`, `dangcau`, `type` (`MCQ`, `ESSAY`, `GROUP_ESSAY`, `GROUP_MCQ`, `TULUAN_CHUM`) |
| Kiểu hiển thị nhóm | Không | `kieuhienthi`, `hienthi`, `kieunhom`, `displaymode` (`nhieu_y` mặc định a/b/c, hoặc `chum` cho Tự luận chùm) |
| Mã nhóm (câu nhiều ý) | Không | `manhom`, `macaucha`, `nhom`, `nhomcau`, `group`, `groupid`, `parentid` |
| Thứ tự ý con | Với ý con | `thutuy`, `y`, `ycon`, `suborder`, `part`, `sttcon` (`1, 2, 3` hoặc `a, b, c`) |
| Trọng số điểm | Không | `trongso`, `diem`, `heso`, `weight`, `score` (số dương, bỏ trống = chia đều) |
| Phương án A | **Với MCQ** | `a`, `phuongana`, `luachona`, `optiona` |
| Phương án B | **Với MCQ** | `b`, `phuonganb`, `luachonb`, `optionb` |
| Phương án C | **Với MCQ** | `c`, `phuonganc`, `luachonc`, `optionc` |
| Phương án D | **Với MCQ** | `d`, `phuongand`, `luachond`, `optiond` |
| Đáp án / HD chấm | **Với MCQ** | `dapan`, `dapandung`, `answer`, `key` |

Các cột phụ khác (`STT`, `MaCauHoi`, `MaNguon`, `MaMonHoc`) được bỏ qua tự động.

### 2.2. Ví dụ 2 dòng chuẩn (MCQ & ESSAY)

| Chuong | Bloom | CLO | LoaiCau | NoiDung | A | B | C | D | DapAn |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 3 | 1 | CLO1 | MCQ | Stack hoạt động theo nguyên tắc nào? | FIFO | LIFO | Ngẫu nhiên | Ưu tiên | B |
| 6 | 3 | CLO3 | ESSAY | Trình bày thuật toán duyệt đồ thị BFS từ đỉnh s. | | | | | Dùng hàng đợi, đánh dấu đỉnh đã thăm. |

Nếu bỏ trống cột `LoaiCau`: có ít nhất một phương án A–D sẽ tự nhận là `MCQ`, ngược lại là `ESSAY`.

### 2.3. Quy chuẩn câu hỏi nhiều ý (`GROUP_ESSAY` & `GROUP_MCQ`)

File Excel cũ không có cột `MaNhom` / `ThuTuY` vẫn đọc bình thường 100%. Khi cần nhập **Tự luận nhiều ý** (`GROUP_ESSAY`) hoặc **Chùm trắc nghiệm dùng chung ngữ liệu** (`GROUP_MCQ`):

- Dòng **đề dẫn Cha**: điền cùng `MaNhom`, để trống `ThuTuY` (và tùy chọn đặt `LoaiCau` là `GROUP_ESSAY`, `GROUP_MCQ` hoặc `TULUAN_CHUM`; nếu bỏ trống `Chuong`/`Bloom` sẽ tự lấy theo ý con đầu tiên). Với `GROUP_ESSAY`, có thể đặt cột `KieuHienThi = chum` (hoặc `LoaiCau = TULUAN_CHUM`) để lưu cờ `'kieu_hien_thi': 'chum'` và xuất Word theo dạng **Tự luận chùm** (*Dùng ngữ liệu sau cho các câu X–Y* + đánh số câu độc lập) thay vì gộp ý `a), b), c)`.
- Các dòng **ý Con**: điền cùng `MaNhom`, điền `ThuTuY` (`1, 2, 3` hoặc `a, b, c`), mỗi ý con tự có `Chuong`, `Bloom`, `CLO`, `DapAn` (và tùy chọn `TrongSo`) riêng. Không trộn `MCQ` và `ESSAY` trong cùng một nhóm.

| MaNhom | ThuTuY | LoaiCau | NoiDung | A | B | C | D | DapAn | Chuong | Bloom | CLO | TrongSo |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| TL01 | | GROUP_ESSAY | Cho mảng `A = [5, 2, 9, 1]`. Thực hiện: | | | | | | 2 | | | |
| TL01 | a | ESSAY | Mô phỏng từng bước QuickSort. | | | | | Phân hoạch... | 2 | 2 | CLO2 | 1.5 |
| TL01 | b | ESSAY | Đánh giá độ phức tạp xấu nhất. | | | | | O(n²) | 2 | 4 | CLO3 | 1.0 |
| MCQ01 | | GROUP_MCQ | Cho cây BST chèn lần lượt `8, 3, 10`. | | | | | | 3 | | | |
| MCQ01 | 1 | MCQ | Nút gốc của cây là giá trị nào? | 3 | 8 | 10 | 1 | B | 3 | 1 | CLO1 | |
| MCQ01 | 2 | MCQ | Duyệt trung tự (LNR) cho dãy nào? | 3,8,10 | 8,3,10 | 10,8,3 | 3,10,8 | A | 3 | 2 | CLO2 | |

## 3. Quy chuẩn file Word (`.docx`)

Bộ đọc hỗ trợ **cả dạng đoạn văn lẫn dạng bảng (Table)** trong cùng một file Word (không viết lặp cùng một câu ở cả hai nơi).

### 3.1. Dạng đoạn văn

```text
Câu 1: [Chương: 3] [Bloom: 1] [CLO: CLO1] Hàng đợi (Queue) hoạt động theo nguyên tắc nào?
A. LIFO
B. FIFO
C. Random
D. Hash
Đáp án: B

Câu 2: [Chương: 4] [Bloom: 3] [CLO: CLO2] Phân tích độ phức tạp thời gian của QuickSort.
Đáp án: Trung bình O(n log n), xấu nhất O(n^2).

Câu 3: [Chương: 3] [Bloom: 1] Cấu trúc nào hoạt động theo nguyên tắc vào sau ra trước?
A. Queue    *B. Stack    C. Tree    D. Graph
```

| Thành phần | Quy tắc nhận diện |
| --- | --- |
| Đầu câu | `Câu`, `Câu hỏi`, `Bài`, `Question` hoặc `Q` + số (tùy chọn `(X điểm)`) + một trong các dấu `:` `.` `)` `-` `–` `—` |
| Thẻ metadata | `[Chương: 3]`, `[Bloom: 1]`, `[CLO: CLO1]`, `[Loại: MCQ]` |
| Phương án | Chữ in hoa `A.` đến `D.` (hoặc `A)`); mỗi dòng 1 phương án hoặc cách nhau bằng `Tab` / từ 2 dấu cách trở lên |
| Đáp án | Dòng `Đáp án:`, `Answer:`, `Key:` (hỗ trợ nhiều dòng kế tiếp cho đáp án tự luận) hoặc đặt dấu `*` sát chữ cái đúng (`*B.`, `B*.`) |

Lưu ý quan trọng khi soạn Word:

* **Gõ tay** `Câu 1:` và `A. B. C. D.` — không dùng tính năng đánh số tự động (Numbering/List) của Word vì văn bản thuần sẽ không chứa nhãn câu.
* Phương án trắc nghiệm bắt buộc viết **in hoa** `A B C D` (các ý con chữ thường `a)`, `b)` trong câu tự luận sẽ được giữ nguyên trong nội dung đề).
* Các dòng sau `Đáp án:` được nối vào phần đáp án cho đến câu hỏi kế tiếp; file `.docx` đề thi do hệ thống xuất ra (dạng `Câu 1 (2.5 điểm): ...`) có thể import ngược lại trực tiếp.

### 3.2. Dạng bảng (Table)

Một trong 5 dòng đầu của bảng là dòng tiêu đề dùng tên cột giống hệt mục 2.1; mỗi dòng bên dưới tương ứng một câu hỏi.

## 4. Quy tắc chuẩn hóa tự động

### 4.1. Nội dung và mã băm SHA-256

| Bước | Ví dụ |
| --- | --- |
| Chuẩn hóa Unicode NFC, đổi dấu ngoặc và gạch ngang Word | `“Stack”` → `"Stack"` |
| Bảo toàn xuống dòng `\n` khi lưu & hiển thị; gộp 1 dòng khi băm & embed | Câu MCQ Type K (`I, II, III, IV`), đoạn code/ma trận giữ nguyên `\n` khi lưu; SHA-256 và vector vẫn gộp 1 dòng |
| Gỡ tiền tố số thứ tự đầu câu | `Câu 1: Stack là gì?` → `Stack là gì?` |
| Khi băm: bỏ phân biệt hoa/thường và dấu câu hai đầu | `Stack là gì?` trùng `stack là gì` |
| Khi băm: gom vị trí dấu thanh tiếng Việt | `hoá` trùng `hóa` |
| Khi băm câu MCQ: ghép nội dung đáp án đúng | Hai câu MCQ cùng thân nhưng khác đáp án đúng có mã băm khác nhau |

### 4.2. Chuẩn hóa siêu dữ liệu

| Trường | Dữ liệu đầu vào chấp nhận | Giá trị chuẩn hóa |
| --- | --- | --- |
| Chương | `3`, `03`, `3.0`, `Chương 3: Stack`, `Ch. 3` | Chương thứ tự `3` |
| Chương | `Ngăn xếp` (không có số) | Tìm hoặc tạo chương theo tên đó |
| Bloom | `1`, `Nhận biết`, `Dễ`, `Remember` | `1` |
| Bloom | `2 - Thông hiểu`, `Trung bình` | `2` |
| Bloom | `Vận dụng`, `Khá`, `Apply` | `3` |
| Bloom | `Vận dụng cao`, `Khó`, `Phân tích` | `4` |
| CLO | `clo 2`, `CĐR 2`, `LO2` | `CLO2` |
| Loại câu | `TracNghiem`, `TN`, `MCQ` | `MCQ` |
| Loại câu | `TuLuan`, `TL`, `Essay` | `ESSAY` |
| Đáp án MCQ | `B`, `(b)`, `Đáp án: B`, `2`, hoặc nội dung phương án B | `B` |

## 5. Chống trùng khi nạp nhiều đề thi liên tiếp

Ví dụ đã lưu Đề 1, nay tải lên Đề 2:

1. **Bước xem trước:** từng câu của Đề 2 được đối chiếu STS 2 tầng với toàn bộ câu đã lưu của học phần và gắn nhãn `MOI`, `NGHI_TRUNG` hoặc `TRUNG`.
2. **Chọn câu lưu:** giao diện tích sẵn các câu `MOI`; bấm vào từng dòng trên bảng để xem đối chiếu chi tiết bên cột phải và tự quyết định giữ/bỏ.
3. **Bước lưu:** tầng `import_data.py` lọc bỏ toàn bộ câu trùng mã băm SHA-256 (cả trùng với DB lẫn trùng nội bộ trong cùng file) trước khi mã hóa vector và ghi PostgreSQL.

## 6. Các lỗi thường gặp & cách sửa

| Thông báo lỗi | Nguyên nhân | Cách khắc phục |
| --- | --- | --- |
| `Không tìm thấy cột nội dung câu hỏi` | Sai tên cột hoặc tiêu đề nằm dưới dòng 15 | Đổi tên cột theo mục 2.1, đưa tiêu đề lên trên |
| `Không tìm thấy câu hỏi nào trong file Word` | Dùng đánh số tự động của Word | Gõ tay `Câu 1:` |
| `Thiếu thông tin chương / chủ đề` | File thiếu cột/thẻ chương | Điền ô **Chương mặc định** trên giao diện |
| `Mức Bloom không hợp lệ` | Ô trống hoặc sai quy ước | Sửa lại trong file hoặc chọn **Bloom mặc định** |
| `Câu trắc nghiệm thiếu phương án` | Không đủ cả 4 ô A, B, C, D | Bổ sung đủ 4 phương án |
| `Thiếu đáp án đúng` | Câu MCQ chưa chỉ định đáp án | Điền cột `DapAn` hoặc đánh dấu `*` / dòng `Đáp án:` |
| `Học phần ... chưa tồn tại` | Chưa tạo học phần trong DB | Tạo học phần qua `POST /api/mon-hoc` trước |
| `Không hỗ trợ file Excel chứa macro` | Tải file `.xlsm` | Mở bằng Excel rồi *Save As → `.xlsx`* |

*Lưu ý:* Các ô giá trị mặc định trên giao diện (Chương, Bloom, CLO mặc định) chỉ bù vào những ô **bị bỏ trống** trong file, không ghi đè giá trị đã điền sẵn.