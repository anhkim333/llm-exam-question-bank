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
| Số bản ghi tối đa mỗi lần | 1.000 bản ghi câu hỏi (tính cả dòng đề dẫn Cha và các ý Con nếu có nhóm) |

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

### 2.2. Đối chiếu nhanh 6 dạng câu hỏi chuẩn

| # | Dạng câu hỏi | `LoaiCau` | `MaNhom` / `ThuTuY` | `KieuHienThi` & ghi chú |
| :---: | --- | --- | --- | --- |
| 1 | Trắc nghiệm đơn | `MCQ` | Để trống | 1 dòng độc lập, đủ 4 ô `A–D` và `DapAn`. |
| 2 | Trắc nghiệm nhiều nhận định (Type K / Đúng–Sai) | `MCQ` | Để trống | 1 dòng độc lập; dùng `Alt + Enter` tạo xuống dòng `\n` cho `I, II, III, IV` ngay trong ô `NoiDung`. Hệ thống giữ nguyên `\n` khi lưu/hiển thị và chỉ đảo `A–D`. |
| 3 | Chùm trắc nghiệm (chung ngữ liệu) | Cha: `GROUP_MCQ`<br/>Con: `MCQ` | Cùng `MaNhom`; Cha trống `ThuTuY`, Con ghi `1, 2...` | Xuất Word in khung *"Dùng ngữ liệu sau cho các câu X–Y:"* kèm các câu con liền khối. |
| 4 | Tự luận đơn | `ESSAY` | Để trống | 1 dòng độc lập; hỗ trợ xuống dòng `\n` cho đoạn code, ma trận, biểu thức. |
| 5 | Tự luận nhiều ý (`a, b, c`) | Cha: `GROUP_ESSAY`<br/>Con: `ESSAY` | Cùng `MaNhom`; Cha trống `ThuTuY`, Con ghi `a, b, c` hoặc `1, 2, 3` | `KieuHienThi` để trống (hoặc `nhieu_y`). Xuất Word gộp dưới 1 số Câu lớn, ý con in `a), b), c)`. |
| 6 | Tự luận chùm | Cha: `TULUAN_CHUM` *(hoặc `GROUP_ESSAY`)*<br/>Con: `ESSAY` | Cùng `MaNhom`; Cha trống `ThuTuY`, Con ghi `1, 2...` | Đặt `KieuHienThi = chum` (hoặc `LoaiCau = TULUAN_CHUM`). Xuất Word in khung ngữ liệu + đánh số Câu độc lập cho từng câu con. |

### 2.3. Ví dụ 2 dòng chuẩn (MCQ & ESSAY)

| Chuong | Bloom | CLO | LoaiCau | NoiDung | A | B | C | D | DapAn |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 3 | 1 | CLO1 | MCQ | Stack hoạt động theo nguyên tắc nào? | FIFO | LIFO | Ngẫu nhiên | Ưu tiên | B |
| 6 | 3 | CLO3 | ESSAY | Trình bày thuật toán duyệt đồ thị BFS từ đỉnh s. | | | | | Dùng hàng đợi, đánh dấu đỉnh đã thăm. |

Nếu bỏ trống cột `LoaiCau`: có ít nhất một phương án A–D sẽ tự nhận là `MCQ`, ngược lại là `ESSAY`. Với câu **MCQ Type K**, chỉ cần bấm `Alt + Enter` trong ô `NoiDung` để xuống dòng giữa các mệnh đề `I.`, `II.`, `III.`, `IV.`.

### 2.4. Quy chuẩn câu hỏi nhóm Cha–Con (`GROUP_ESSAY`, `TULUAN_CHUM` & `GROUP_MCQ`)

File Excel cũ không có cột `MaNhom` / `ThuTuY` vẫn đọc bình thường 100%. Khi cần nhập **Tự luận nhiều ý** (`GROUP_ESSAY`), **Tự luận chùm** (`TULUAN_CHUM` / `KieuHienThi = chum`) hoặc **Chùm trắc nghiệm dùng chung ngữ liệu** (`GROUP_MCQ`):

- Dòng **đề dẫn Cha**: điền cùng `MaNhom`, để trống `ThuTuY` (và tùy chọn đặt `LoaiCau` là `GROUP_ESSAY`, `GROUP_MCQ` hoặc `TULUAN_CHUM`; nếu bỏ trống `Chuong`/`Bloom` sẽ tự lấy theo ý con đầu tiên). Với `GROUP_ESSAY`, đặt cột `KieuHienThi = chum` (hoặc `LoaiCau = TULUAN_CHUM`) để lưu cờ `'kieu_hien_thi': 'chum'` và xuất Word theo dạng **Tự luận chùm** (*Dùng ngữ liệu sau cho các câu X–Y* + đánh số câu độc lập) thay vì gộp ý `a), b), c)`.
- Các dòng **ý Con**: điền cùng `MaNhom`, điền `ThuTuY` (`1..32.767` hoặc `a..z`), mỗi ý con có thể khai báo `Chuong`, `Bloom`, `CLO`, `DapAn` (và tùy chọn `TrongSo`) riêng; nếu để trống `Chuong`, `Bloom` hoặc `CLO`, ý con sẽ **tự kế thừa từ dòng đề dẫn Cha** trước khi bù bằng giá trị mặc định trên giao diện. Không trộn `MCQ` và `ESSAY` trong cùng một nhóm.

| MaNhom | ThuTuY | LoaiCau | KieuHienThi | NoiDung | A | B | C | D | DapAn | Chuong | Bloom | CLO | TrongSo |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| TL01 | | GROUP_ESSAY | nhieu_y | Cho mảng `A = [5, 2, 9, 1]`. Thực hiện: | | | | | | 2 | | | |
| TL01 | a | ESSAY | | Mô phỏng từng bước QuickSort. | | | | | Phân hoạch... | 2 | 2 | CLO2 | 1.5 |
| TL01 | b | ESSAY | | Đánh giá độ phức tạp xấu nhất. | | | | | O(n²) | 2 | 4 | CLO3 | 1.0 |
| TLC01 | | TULUAN_CHUM | chum | Cho lược đồ `SinhVien(MaSV, HoTen, MaLop)` và `Lop(MaLop, TenLop)`. | | | | | | 4 | | | |
| TLC01 | 1 | ESSAY | | Viết biểu thức đại số quan hệ lấy tên sinh viên lớp CNTT01. | | | | | π_HoTen(...) | 4 | 3 | CLO3 | 2.0 |
| TLC01 | 2 | ESSAY | | Viết câu lệnh SQL đếm số sinh viên theo từng lớp. | | | | | SELECT ... | 4 | 3 | CLO3 | 2.0 |
| MCQ01 | | GROUP_MCQ | | Cho cây BST chèn lần lượt `8, 3, 10`. | | | | | | 3 | | | |
| MCQ01 | 1 | MCQ | | Nút gốc của cây là giá trị nào? | 3 | 8 | 10 | 1 | B | 3 | 1 | CLO1 | |
| MCQ01 | 2 | MCQ | | Duyệt trung tự (LNR) cho dãy nào? | 3,8,10 | 8,3,10 | 10,8,3 | 3,10,8 | A | 3 | 2 | CLO2 | |

## 3. Quy chuẩn file Word (`.docx`)

Bộ đọc hỗ trợ **cả dạng đoạn văn lẫn dạng bảng (Table)** trong cùng một file Word (không viết lặp cùng một câu ở cả hai nơi). Phạm vi hỗ trợ khác nhau giữa hai dạng:

- **Dạng đoạn văn (mục 3.1):** Chỉ hỗ trợ **câu đơn** (`MCQ` đơn, `MCQ` nhiều nhận định Type K có xuống dòng `\n`, và `ESSAY` đơn). Không tách cấu trúc nhóm Cha–Con (`MaNhom`, `ThuTuY`, `KieuHienThi`, `TrongSo`).
- **Dạng bảng (mục 3.2):** Dùng chung bộ đọc bảng với Excel nên **hỗ trợ đầy đủ cả 6 dạng câu hỏi** (bao gồm `GROUP_MCQ`, `GROUP_ESSAY` nhiều ý và `TULUAN_CHUM`).

### 3.1. Dạng đoạn văn (chỉ câu đơn & Type K)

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
* Các dòng sau `Đáp án:` được nối vào phần đáp án cho đến câu hỏi kế tiếp; file `.docx` đề thi do hệ thống xuất ra (dạng `Câu 1 (2.5 điểm): ...`) có thể import ngược lại trực tiếp **đối với câu đơn** (nếu đề có câu nhóm/chùm dùng chung ngữ liệu, hãy nhập qua Excel hoặc Word dạng bảng để giữ nguyên cấu trúc Cha–Con).

### 3.2. Dạng bảng (Table — hỗ trợ đủ 6 dạng)

Một trong 5 dòng đầu của bảng là dòng tiêu đề dùng tên cột giống hệt mục 2.1 (kể cả `MaNhom`, `ThuTuY`, `KieuHienThi`, `TrongSo`); mỗi dòng bên dưới tương ứng một dòng dữ liệu câu hỏi hoặc dòng Cha/Con của nhóm.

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
| Chương | `Ngăn xếp` (không có số, tối đa `200` ký tự) | Tìm hoặc tạo chương theo tên đó |
| Bloom | `1`, `Nhận biết`, `Dễ`, `Remember` | `1` |
| Bloom | `2 - Thông hiểu`, `Trung bình` | `2` |
| Bloom | `Vận dụng`, `Khá`, `Apply` | `3` |
| Bloom | `Vận dụng cao`, `Khó`, `Phân tích` | `4` |
| CLO | `clo 2`, `CĐR 2`, `LO2` | `CLO2` |
| Loại câu | `MCQ`, `TracNghiem`, `TN`, `MultipleChoice`, `SingleChoice`, `Choice`, `Quiz` | `MCQ` |
| Loại câu | `Essay`, `TuLuan`, `TL`, `ShortAnswer`, `Open`, `Code`, `BaiTap` | `ESSAY` |
| Loại câu nhóm | `GroupEssay`, `TuLuanNhieuY`, `NhomTuLuan`, `NhomTL`, `BaiTapNhieuY` | `GROUP_ESSAY` |
| Loại câu nhóm | `TuLuanChum`, `ChumTuLuan`, `ChumTL`, `GroupEssayChum` | `GROUP_ESSAY` + `kieu_hien_thi = 'chum'` |
| Loại câu nhóm | `GroupMCQ`, `ChumMCQ`, `ChumTracNghiem`, `NhomMCQ`, `NhomTN`, `Cloze`, `Reading` | `GROUP_MCQ` |
| Kiểu hiển thị | `nhieu_y`, `abc`, `mac_dinh` / `chum`, `cluster` | `""` (mặc định) / `"chum"` |
| Thứ tự ý con | `1..32.767`, `a..z` (`b)`), `ý 3`, `câu 2`, `part 2`, `sub 1` | Số nguyên trong khoảng `1..32.767` |
| Trọng số điểm | `1.5`, `1,5`, `2` (số thực hữu hạn trong `(0, 1000]`) | Số thực dương (`float`, `<= 1000`) |
| Đáp án MCQ | `B`, `(b)`, `Đáp án: B`, `2`, hoặc nội dung phương án B | `B` |

## 5. Chống trùng khi nạp nhiều đề thi liên tiếp

Ví dụ đã lưu Đề 1, nay tải lên Đề 2:

1. **Bước xem trước:** từng câu của Đề 2 được đối chiếu STS 2 tầng với toàn bộ câu đã lưu của học phần và gắn nhãn `MOI`, `NGHI_TRUNG` hoặc `TRUNG` (hiển thị độ tương đồng `%` kèm tooltip Cosine).
2. **Chọn câu lưu:** câu đơn có 1 checkbox riêng; câu nhóm (`GROUP_MCQ`, `GROUP_ESSAY`, `TULUAN_CHUM`) được gom thành **1 checkbox duy nhất trên dòng đề dẫn Cha** và chỉ tự động tích chọn khi **100% ý con trong khối đều là `MOI`** (`Mới cả khối`). Giảng viên bấm vào bất kỳ dòng nào trên bảng để xem đối chiếu chi tiết bên cột phải và tự quyết định giữ/bỏ cả khối.
3. **Bước lưu:** tầng `import_data.py` lọc bỏ câu trùng mã băm SHA-256 (cả trùng với DB lẫn trùng nội bộ trong cùng file) và đảm bảo **tính nguyên tử theo khối Cha–Con**: nếu **100% ý con** trong nhóm đều trùng mã băm thì bỏ qua êm toàn khối (cộng vào `trung_hash`); nếu chỉ **một phần ý con** bị trùng mã băm hoặc có ý con lỗi thì từ chối lưu và báo lỗi tường minh để không tạo nhóm khuyết ý trong PostgreSQL.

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
| `có ThuTuY (...) nhưng thiếu MaNhom` | Điền cột `ThuTuY` nhưng bỏ trống `MaNhom` | Bổ sung cùng `MaNhom` cho dòng Cha và các ý Con |
| `loại câu GROUP_ESSAY/GROUP_MCQ bắt buộc phải có MaNhom` | Khai báo loại dòng Cha nhưng bỏ trống `MaNhom` | Điền cùng `MaNhom` cho dòng Cha và các ý Con |
| `dòng đề dẫn Cha không được có ThuTuY` | Dòng `GROUP_ESSAY`/`GROUP_MCQ` bị điền nhầm `ThuTuY` | Để trống ô `ThuTuY` ở dòng đề dẫn Cha |
| `Nhóm '...': thiếu dòng đề dẫn Cha` | Các ý Con cùng `MaNhom` không có dòng Cha đi kèm | Thêm đúng 1 dòng đề dẫn Cha cùng `MaNhom` (trống `ThuTuY`) |
| `Nhóm '...': bị trùng thứ tự ý (...)` / `ý con bị trùng nội dung` | Hai ý con cùng nhóm bị trùng `ThuTuY` hoặc trùng nguyên văn | Sửa lại `ThuTuY` tăng dần duy nhất và nội dung phân biệt |
| `không được trộn lẫn câu MCQ và ESSAY trong cùng một nhóm` | Một nhóm có cả ý con `MCQ` lẫn `ESSAY` | Tách thành 2 `MaNhom` riêng biệt |
| `có ý con bị trùng mã băm với câu hỏi đã tồn tại — từ chối lưu nhóm khuyết ý` | Chỉ một phần ý con trong nhóm đã có trong CSDL | Bỏ chọn cả khối hoặc sửa lại các ý con bị trùng để nạp nguyên nhóm |

*Lưu ý:* Các ô giá trị mặc định trên giao diện (Chương, Bloom, CLO mặc định) chỉ bù vào những ô **bị bỏ trống** trong file, không ghi đè giá trị đã điền sẵn.