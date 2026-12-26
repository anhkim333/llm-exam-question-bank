from __future__ import annotations

import io
from typing import Any

import openpyxl
import pytest
from docx import Document

from core.clean import (
    chuan_hoa_bloom,
    chuan_hoa_chuong,
    chuan_hoa_clo,
    chuan_hoa_dap_an_mcq,
    clean_question,
)
from core.ingestion import reader
from core.sts_processing import sts, sts_rules


def test_clean_chuan_hoa_dau_va_metadata() -> None:
    c1 = clean_question("Câu 1: Hoà tan muối trong nước?")
    c2 = clean_question("1. Hòa tan muối trong nước")
    assert c1["content_hash"] == c2["content_hash"]
    assert c1["clean_text"] == "Hoà tan muối trong nước?"
    assert chuan_hoa_bloom("2 - Thông hiểu") == 2
    assert chuan_hoa_chuong("Chương 03: Cây nhị phân") == "3"
    assert chuan_hoa_clo("clo 2") == "CLO2"
    assert chuan_hoa_dap_an_mcq("Đáp án: (b)") == "B"

    with pytest.raises(ValueError):
        clean_question("   ")


def test_sts_rules_bat_bay_va_loai_tru_khong_gian() -> None:
    assert (
        sts_rules.kiem_tra_bay(
            "Độ phức tạp không gian của thuật toán là O(n)",
            "Độ phức tạp không gian của thuật toán là O(n)",
        )
        == []
    )
    assert any(
        "phủ định" in r
        for r in sts_rules.kiem_tra_bay(
            "Phát biểu nào sau đây đúng về Stack?",
            "Phát biểu nào sau đây không đúng về Stack?",
        )
    )
    assert any(
        "đối lập" in r
        for r in sts_rules.kiem_tra_bay(
            "Thuật toán duyệt theo chiều rộng BFS dùng gì?",
            "Thuật toán duyệt theo chiều sâu DFS dùng gì?",
        )
    )
    assert any(
        "số liệu" in r
        for r in sts_rules.kiem_tra_bay(
            "Mảng có 5 phần tử cần bao nhiêu phép so sánh?",
            "Mảng có 10 phần tử cần bao nhiêu phép so sánh?",
        )
    )
    assert sts_rules.canh_bao_dap_an_mcq("O(1)", "o(1)") == []
    assert sts_rules.canh_bao_dap_an_mcq("Hàng đợi", "Hàng đợi (Queue)") == []
    assert any(
        "Khác đáp án đúng MCQ" in r
        for r in sts_rules.canh_bao_dap_an_mcq("O(1)", "O(n)")
    )


def test_sts_trung_hash_khong_goi_embed() -> None:
    da_goi_embed = False
    logs: list[dict[str, Any]] = []

    def _cam_embed(_: str) -> list[float]:
        nonlocal da_goi_embed
        da_goi_embed = True
        return [0.0]

    def _ghi_log(**kw: Any) -> int:
        logs.append(kw)
        return 99

    pt = sts.PhuThuoc(
        tim_theo_hash=lambda *_: {
            "ma_cau_hoi": 7,
            "noi_dung": "Stack là gì?",
            "ma_mon_hoc": "DSA",
        },
        ma_hoa=_cam_embed,
        tim_top_k=lambda *a, **k: [],
        ghi_log_trung=_ghi_log,
    )
    kq = sts.kiem_tra_trung("Câu 1: Stack là gì?", "DSA", ghi_log=True, phu_thuoc=pt)
    assert kq.trung_hash is True
    assert kq.ket_luan == sts.TRUNG
    assert kq.thuat_toan == sts.THUAT_TOAN_HASH
    assert da_goi_embed is False
    assert kq.ma_lich_su == 99 and len(logs) == 1


def test_sts_ha_bac_khi_dinh_bay_va_khac_dap_an_mcq() -> None:
    pt = sts.PhuThuoc(
        tim_theo_hash=lambda *_: None,
        ma_hoa=lambda _: [1.0],
        tim_top_k=lambda *a, **k: [
            {"ma_cau_hoi": 1, "noi_dung": "Bỏ qua chính nó", "diem_tuong_dong": 0.99},
            {
                "ma_cau_hoi": 12,
                "noi_dung": "Thuật toán DFS duyệt đồ thị như thế nào?",
                "diem_tuong_dong": 0.91,
            },
            {
                "ma_cau_hoi": 15,
                "noi_dung": "Cây nhị phân là gì?",
                "diem_tuong_dong": 0.40,
            },
        ],
        ghi_log_trung=lambda **_: 100,
    )
    kq = sts.kiem_tra_trung(
        "Thuật toán BFS duyệt đồ thị như thế nào?",
        "DSA",
        top_k=2,
        ghi_log=True,
        ma_cau_hoi_bo_qua=1,
        phu_thuoc=pt,
    )
    assert [u.ma_cau_hoi for u in kq.ung_vien] == [12, 15]
    assert kq.ket_luan == sts.NGHI_TRUNG
    assert kq.thuat_toan == sts.THUAT_TOAN_COSINE_RULE
    assert kq.ung_vien[0].can_xem_ky is True
    assert kq.ung_vien[0].ket_luan_tho == sts.TRUNG

    pt_mcq = sts.PhuThuoc(
        tim_theo_hash=lambda *_: {
            "ma_cau_hoi": 20,
            "noi_dung": "Phát biểu nào sau đây đúng về cây AVL?",
            "ma_mon_hoc": "DSA",
            "dap_an": {
                "loai_cau": "MCQ",
                "dap_an_dung": "A",
                "lua_chon": {"A": "Cân bằng độ cao", "B": "Không cân bằng"},
            },
        },
        ma_hoa=lambda _: [1.0],
        tim_top_k=lambda *a, **k: [],
        ghi_log_trung=lambda **_: 101,
    )
    kq_mcq = sts.kiem_tra_trung(
        "Phát biểu nào sau đây đúng về cây AVL?",
        "DSA",
        dap_an_dung_moi="Độ phức tạp tìm kiếm O(log n)",
        phu_thuoc=pt_mcq,
    )
    assert kq_mcq.ket_luan == sts.NGHI_TRUNG
    assert kq_mcq.thuat_toan == sts.THUAT_TOAN_HASH_RULE
    assert any("Khác đáp án đúng MCQ" in r for r in kq_mcq.ung_vien[0].ly_do_bay)


def test_reader_doc_excel_va_word_phan_biet_mcq_essay() -> None:
    wb = openpyxl.Workbook()
    ws = wb.active
    assert ws is not None
    ws.append(["Chuong", "Bloom", "CLO", "NoiDung", "A", "B", "C", "D", "DapAn"])
    ws.append([1, 1, "CLO1", "Stack hoạt động theo nguyên tắc nào?", "FIFO", "LIFO", "Tree", "Graph", "B"])
    ws.append([2, 3, "CLO2", "Trình bày thuật toán BFS.", "", "", "", "", "Dùng Queue"])
    buf_x = io.BytesIO()
    wb.save(buf_x)
    ds_x, loi_x = reader.doc_file_client(buf_x.getvalue(), "mau.xlsx")
    assert len(ds_x) == 2 and not loi_x
    assert ds_x[0]["loai_cau"] == "MCQ" and ds_x[1]["loai_cau"] == "ESSAY"

    doc = Document()
    for dong in (
        "Câu 1: Hàng đợi hoạt động theo nguyên tắc nào?",
        "A. LIFO",
        "B. FIFO",
        "C. Random",
        "D. Hash",
        "Đáp án: B",
        "Câu 2: Phân tích độ phức tạp QuickSort.",
        "Đáp án: Trung bình O(n log n).",
    ):
        doc.add_paragraph(dong)
    buf_d = io.BytesIO()
    doc.save(buf_d)
    ds_d, loi_d = reader.doc_file_client(buf_d.getvalue(), "mau.docx")
    assert len(ds_d) == 2 and not loi_d
    assert ds_d[0]["loai_cau"] == "MCQ" and ds_d[1]["loai_cau"] == "ESSAY"

    with pytest.raises(ValueError):
        reader.doc_file_client(b"abc", "khong_ho_tro.xlsm")

def test_mcq_cung_than_khac_dap_an_khac_hash_va_qua_duoc_sts() -> None:
    m1 = clean_question("Phát biểu nào sau đây đúng về cây AVL?", "Cân bằng độ cao")
    m2 = clean_question("Phát biểu nào sau đây đúng về cây AVL?", "Độ phức tạp tìm kiếm O(log n)")
    m3 = clean_question("Câu 5: Phát biểu nào sau đây đúng về cây AVL?", "  cân bằng độ cao  ")
    assert m1["content_hash"] != m2["content_hash"]
    assert m1["content_hash"] == m3["content_hash"]

    kho = {
        m1["content_hash"]: {
            "ma_cau_hoi": 10,
            "noi_dung": m1["clean_text"],
            "ma_mon_hoc": "DSA",
            "dap_an": {
                "loai_cau": "MCQ",
                "dap_an_dung": "A",
                "lua_chon": {"A": "Cân bằng độ cao", "B": "X", "C": "Y", "D": "Z"},
            },
        }
    }
    pt = sts.PhuThuoc(
        tim_theo_hash=lambda h, *_: kho.get(h),
        ma_hoa=lambda _: [1.0],
        tim_top_k=lambda *a, **k: [
            {
                "ma_cau_hoi": 10,
                "noi_dung": m1["clean_text"],
                "diem_tuong_dong": 1.0,
                "dap_an": kho[m1["content_hash"]]["dap_an"],
            }
        ],
        ghi_log_trung=lambda **_: 1,
    )
    kq = sts.kiem_tra_trung(
        "Phát biểu nào sau đây đúng về cây AVL?",
        "DSA",
        dap_an_dung_moi="Độ phức tạp tìm kiếm O(log n)",
        phu_thuoc=pt,
    )
    assert kq.trung_hash is False
    assert kq.ket_luan == sts.NGHI_TRUNG
    assert kq.thuat_toan == sts.THUAT_TOAN_COSINE_RULE


def test_clean_tien_to_ky_tu_vo_hinh_mcq_va_clo() -> None:
    goc = clean_question("Stack là gì?")
    for mau in (
        "Question 1: Stack là gì?",
        "Q 2 - Stack là gì?",
        "Q3 – Stack là gì?",
        "Câu 4 — Stack là gì?",
        "\ufeffStack\u200b là\u200c gì\u200d?",
    ):
        kq = clean_question(mau)
        assert kq["clean_text"] == "Stack là gì?"
        assert kq["content_hash"] == goc["content_hash"]

    da_cham_phay = clean_question("Dấu kết thúc lệnh trong C là gì?", ";")
    da_hai_cham = clean_question("Dấu kết thúc lệnh trong C là gì?", ":")
    da_rong = clean_question("Dấu kết thúc lệnh trong C là gì?", "")
    da_khoang_trang = clean_question("Dấu kết thúc lệnh trong C là gì?", "  ;  ")
    assert da_cham_phay["content_hash"] != da_hai_cham["content_hash"]
    assert da_cham_phay["content_hash"] != da_rong["content_hash"]
    assert da_cham_phay["content_hash"] == da_khoang_trang["content_hash"]

    assert chuan_hoa_clo("CLO01") == "CLO1"
    assert chuan_hoa_clo("clo 002") == "CLO2"
    assert chuan_hoa_clo("CĐR 03 - Phân tích") == "CLO3"
    assert chuan_hoa_clo("g1") == "G1"


def test_reader_word_y_con_thuong_dap_an_nhieu_dong_va_import_nguoc_de_xuat() -> None:
    from core.exam_generation import exam_export

    doc = Document()
    for dong in (
        "Câu 1: Cho mảng A gồm n phần tử:",
        "a) Trình bày thuật toán QuickSort.",
        "b) Đánh giá độ phức tạp trong trường hợp xấu nhất.",
        "Đáp án: Chọn chốt pivot và phân hoạch mảng.",
        "Trường hợp xấu nhất xảy ra khi mảng đã có thứ tự, độ phức tạp O(n^2).",
        "Không gian phụ trung bình O(log n).",
    ):
        doc.add_paragraph(dong)
    buf = io.BytesIO()
    doc.save(buf)
    ds, loi = reader.doc_word_upload(buf.getvalue())
    assert not loi and len(ds) == 1
    cau = ds[0]
    assert cau["loai_cau"] == "ESSAY"
    assert cau["lua_chon"] == {"A": "", "B": "", "C": "", "D": ""}
    assert "a) Trình bày thuật toán QuickSort." in cau["noi_dung"]
    assert "b) Đánh giá độ phức tạp" in cau["noi_dung"]
    assert "Không gian phụ" not in cau["noi_dung"]
    assert "Trường hợp xấu nhất" in cau["dap_an"]
    assert "Không gian phụ trung bình O(log n)." in cau["dap_an"]

    de_docx = exam_export.xuat_de_thi_docx(
        [
            {
                "thu_tu": 1,
                "diem": 2.5,
                "loai_cau": "MCQ",
                "noi_dung": "Cấu trúc Stack hoạt động theo nguyên tắc nào?",
                "lua_chon": {"A": "FIFO", "B": "LIFO", "C": "Tree", "D": "Graph"},
            },
            {
                "thu_tu": 2,
                "diem": 7.5,
                "loai_cau": "ESSAY",
                "noi_dung": "Phân tích thuật toán tìm kiếm nhị phân.",
            },
        ],
        tieu_de="Đề thi mẫu",
        ma_mon_hoc="DSA",
    )
    ds_nguoc, loi_nguoc = reader.doc_word_upload(de_docx)
    assert not loi_nguoc and len(ds_nguoc) == 2
    assert ds_nguoc[0]["loai_cau"] == "MCQ"
    assert ds_nguoc[0]["lua_chon"] == {"A": "FIFO", "B": "LIFO", "C": "Tree", "D": "Graph"}
    assert "Cấu trúc Stack" in ds_nguoc[0]["noi_dung"]
    assert ds_nguoc[1]["loai_cau"] == "ESSAY"
    assert "Phân tích thuật toán tìm kiếm nhị phân." in ds_nguoc[1]["noi_dung"]


def test_sts_rules_so_am_mot_ben_nghi_van_va_dap_an_mcq() -> None:
    assert sts_rules._trich_so("Chọn từ 1-4 phần tử") == {"1", "4"}
    assert sts_rules._trich_so("Vòng lặp chạy n-1 bước và (n)-1 phép gán") == {"1"}
    assert sts_rules._trich_so("Giá trị ban đầu là -05.0 và -0.0") == {"-5", "0"}

    assert any(
        "số liệu" in r
        for r in sts_rules.kiem_tra_bay(
            "Hàm trả về -1 khi không tìm thấy phần tử",
            "Hàm trả về 1 khi không tìm thấy phần tử",
        )
    )
    assert any(
        "số liệu" in r
        for r in sts_rules.kiem_tra_bay(
            "Độ phức tạp thuật toán sắp xếp là O(n^2)",
            "Độ phức tạp thuật toán sắp xếp là O(n log n)",
        )
    )

    for cau_hoi_nghi_van in (
        "Cây AVL có luôn cân bằng không?",
        "Cây AVL có luôn cân bằng hay không?",
        "Cây AVL luôn cân bằng phải không?",
    ):
        assert (
            sts_rules.kiem_tra_bay(
                cau_hoi_nghi_van,
                "Cây AVL có luôn tự cân bằng?",
            )
            == []
        )
    assert any(
        "phủ định" in r
        for r in sts_rules.kiem_tra_bay(
            "Cây BST có thể không cân bằng hay không?",
            "Cây BST luôn cân bằng?",
        )
    )

    for moi, kho in (
        ("n + 1", "n - 1"),
        ("x == y", "x != y"),
        ("a < b", "a > b"),
        ("n * 2", "n / 2"),
        ("Cân bằng", "Không cân bằng"),
        ("5 phần tử", "15 phần tử"),
        ("O(n)", "O(n^2)"),
        (";", ":"),
        (";", "int"),
        ("Không", "Không gian"),
    ):
        assert any(
            "Khác đáp án đúng MCQ" in r
            for r in sts_rules.canh_bao_dap_an_mcq(moi, kho)
        ), f"Phải cảnh báo cho cặp ({moi!r}, {kho!r})"

    assert sts_rules.canh_bao_dap_an_mcq(";", " ; ") == []
    assert sts_rules.canh_bao_dap_an_mcq("O(n^2)", "O(n^2) (trường hợp xấu nhất)") == []


def test_embed_lock_bao_ve_load_segment_encode(monkeypatch: pytest.MonkeyPatch) -> None:
    import threading
    import time

    import numpy as np

    from core import embed

    assert isinstance(getattr(embed, "_EMBED_LOCK", None), type(threading.Lock()))

    so_lan_khoi_tao = 0
    dang_chay_seg = 0
    max_chay_seg = 0
    dang_chay_enc = 0
    max_chay_enc = 0
    dem_lock = threading.Lock()
    rao_load = threading.Barrier(4)
    rao_embed = threading.Barrier(4)

    class _FakeModel:
        def __init__(self, _name: str) -> None:
            nonlocal so_lan_khoi_tao
            time.sleep(0.03)
            with dem_lock:
                so_lan_khoi_tao += 1

        def encode(self, texts: list[str], **_kw: Any) -> np.ndarray:
            nonlocal dang_chay_enc, max_chay_enc
            with dem_lock:
                dang_chay_enc += 1
                max_chay_enc = max(max_chay_enc, dang_chay_enc)
            time.sleep(0.03)
            with dem_lock:
                dang_chay_enc -= 1
            return np.ones((len(texts), embed.EMBEDDING_DIM), dtype=np.float32)

    def _fake_tokenize(text: str) -> str:
        nonlocal dang_chay_seg, max_chay_seg
        with dem_lock:
            dang_chay_seg += 1
            max_chay_seg = max(max_chay_seg, dang_chay_seg)
        time.sleep(0.02)
        with dem_lock:
            dang_chay_seg -= 1
        return text

    monkeypatch.setattr(embed, "_model", None)
    monkeypatch.setattr(embed, "SentenceTransformer", _FakeModel)
    monkeypatch.setattr(embed.ViTokenizer, "tokenize", _fake_tokenize)

    from concurrent.futures import ThreadPoolExecutor

    def _worker_load() -> None:
        rao_load.wait(timeout=2)
        embed.load_model()

    with ThreadPoolExecutor(max_workers=4) as pool:
        for fut in [pool.submit(_worker_load) for _ in range(4)]:
            fut.result(timeout=5)
    assert so_lan_khoi_tao == 1

    def _worker_embed() -> None:
        rao_embed.wait(timeout=2)
        vec = embed.embed_one("Stack là gì?")
        assert vec.shape == (embed.EMBEDDING_DIM,)

    with ThreadPoolExecutor(max_workers=4) as pool:
        for fut in [pool.submit(_worker_embed) for _ in range(4)]:
            fut.result(timeout=5)
    assert max_chay_seg == 1
    assert max_chay_enc == 1


def test_sts_kiem_tra_trung_theo_ngu_canh_cau_cha() -> None:
    da_ma_hoa: list[str] = []
    da_tim_hash: list[str] = []

    def _ma_hoa(text: str) -> list[float]:
        da_ma_hoa.append(text)
        return [1.0, 0.0]

    def _tim_hash(ma_bam: str, *_a: Any) -> dict[str, Any] | None:
        da_tim_hash.append(ma_bam)
        return None

    pt = sts.PhuThuoc(
        tim_theo_hash=_tim_hash,
        ma_hoa=_ma_hoa,
        tim_top_k=lambda *a, **k: [
            {
                "ma_cau_hoi": 21,
                "noi_dung": "Đánh giá độ phức tạp thời gian.",
                "diem_tuong_dong": 0.90,
                "ma_cau_cha": 20,
                "thu_tu_y": 2,
                "noi_dung_cha": "Cho thuật toán QuickSort với mảng n phần tử.",
                "dap_an": {"loai_cau": "ESSAY"},
            }
        ],
        ghi_log_trung=lambda **_: 1,
    )

    kq = sts.kiem_tra_trung(
        "Đánh giá độ phức tạp thời gian.",
        "DSA",
        noi_dung_cha="Cho thuật toán QuickSort với mảng n phần tử.",
        phu_thuoc=pt,
    )
    assert da_ma_hoa == [
        "Đánh giá độ phức tạp thời gian. | Cho thuật toán QuickSort với mảng n phần tử."
    ]
    assert kq.noi_dung_da_lam_sach == "Đánh giá độ phức tạp thời gian."
    assert da_tim_hash[0] != clean_question("Đánh giá độ phức tạp thời gian.")["content_hash"]
    assert kq.ung_vien[0].ma_cau_cha == 20
    assert kq.ung_vien[0].thu_tu_y == 2
    assert kq.ung_vien[0].noi_dung_cha == "Cho thuật toán QuickSort với mảng n phần tử."


def test_clean_bao_toan_xuong_dong_code_ma_tran_nhung_gop_1_dong_khi_bam() -> None:
    from core.clean import gop_mot_dong

    # 1. MCQ Type K (I, II, III, IV) giữ \n ở clean_text nhưng cùng hash với bản 1 dòng
    type_k_nhieu_dong = (
        "Câu 1: Cho các nhận định sau về Stack:\r\n"
        "I. Hoạt động theo LIFO.  \r\n"
        "II. Push và Pop đều O(1).\n\n\n"
        "Nhận định nào đúng?"
    )
    type_k_mot_dong = (
        "Cho các nhận định sau về Stack: "
        "I. Hoạt động theo LIFO. II. Push và Pop đều O(1). Nhận định nào đúng?"
    )
    kq_nhieu = clean_question(type_k_nhieu_dong, "Chỉ I và II")
    kq_mot = clean_question(type_k_mot_dong, "Chỉ I và II")
    assert "\n" in kq_nhieu["clean_text"]
    assert "I. Hoạt động theo LIFO.\nII. Push và Pop đều O(1).\n\nNhận định nào đúng?" in kq_nhieu["clean_text"]
    assert kq_nhieu["content_hash"] == kq_mot["content_hash"]
    assert "\n" not in gop_mot_dong(kq_nhieu["clean_text"])
    assert gop_mot_dong(kq_nhieu["clean_text"]) == type_k_mot_dong

    # 2. Đoạn code thụt lề & ma trận bảo toàn khoảng trắng đầu dòng và ngắt dòng
    code_tho = "Câu 2:\ndef fib(n):\n    if n <= 1:\n        return n\n    return fib(n-1) + fib(n-2)"
    kq_code = clean_question(code_tho)
    assert kq_code["clean_text"] == "def fib(n):\n    if n <= 1:\n        return n\n    return fib(n-1) + fib(n-2)"

    ma_tran_tho = "Câu 3: Cho ma trận kề:\n0  1  0\n1  0  1\n0  1  0"
    kq_mt = clean_question(ma_tran_tho)
    assert kq_mt["clean_text"] == "Cho ma trận kề:\n0  1  0\n1  0  1\n0  1  0"

    # 3. Câu nhiều dòng bắt đầu ngay bằng nhận định 1. / 2. không bị cắt nhầm nhãn "1."
    nhan_dinh_so = "Câu 4:\n1. Stack là LIFO.\n2. Queue là FIFO.\nPhát biểu nào đúng?"
    kq_nd = clean_question(nhan_dinh_so)
    assert kq_nd["clean_text"].startswith("1. Stack là LIFO.\n2. Queue là FIFO.")


def test_sts_rules_canh_bao_dap_an_mcq_type_k_la_ma() -> None:
    for moi, kho in (
        ("I, II, III", "I, II, III, IV"),
        ("Chỉ I và II", "I và II và III"),
        ("I, III", "I, III, IV"),
    ):
        assert any(
            "Khác đáp án đúng MCQ" in r
            for r in sts_rules.canh_bao_dap_an_mcq(moi, kho)
        ), f"Phải cảnh báo cho cặp Type K ({moi!r}, {kho!r})"

    assert sts_rules.canh_bao_dap_an_mcq("I, II, III", "i, ii, iii") == []
    assert sts_rules.canh_bao_dap_an_mcq("Hàng đợi", "Hàng đợi (Queue)") == []


def test_ghep_ngu_canh_dat_cau_con_truoc_cau_cha_va_gop_1_dong() -> None:
    from core.clean import ghep_ngu_canh_cau_con

    cha_dai = "Cho ngữ liệu nhiều dòng:\n" + " ".join(f"tu{i}" for i in range(1, 220))
    con_nhieu_dong = "Xác định đầu ra:\nI. Kết quả 1\nII. Kết quả 2"
    chuoi_ghep = ghep_ngu_canh_cau_con(cha_dai, con_nhieu_dong)
    assert "\n" not in chuoi_ghep
    assert chuoi_ghep.startswith("Xác định đầu ra: I. Kết quả 1 II. Kết quả 2 | Cho ngữ liệu nhiều dòng:")


def test_sts_chong_trung_gia_cac_y_con_cung_cha_va_cung_ma_nhom() -> None:
    # 1. Truyền ma_cau_cha_bo_qua -> lọc bỏ toàn bộ anh em cùng câu Cha
    pt_bo_cha = sts.PhuThuoc(
        tim_theo_hash=lambda *_: None,
        ma_hoa=lambda _: [1.0, 0.0],
        tim_top_k=lambda *a, **k: [
            {
                "ma_cau_hoi": 21,
                "noi_dung": "Mô phỏng từng bước thuật toán QuickSort.",
                "diem_tuong_dong": 0.92,
                "ma_cau_cha": 20,
                "thu_tu_y": 1,
                "noi_dung_cha": "Cho mảng A = [5, 2, 9, 1]. Thực hiện:",
            },
            {
                "ma_cau_hoi": 30,
                "noi_dung": "Cây nhị phân là gì?",
                "diem_tuong_dong": 0.35,
                "ma_cau_cha": None,
                "noi_dung_cha": "",
            },
        ],
        ghi_log_trung=lambda **_: 1,
    )
    kq_bo_cha = sts.kiem_tra_trung(
        "Đánh giá độ phức tạp không gian của thuật toán trên.",
        "DSA",
        noi_dung_cha="Cho mảng A = [5, 2, 9, 1]. Thực hiện:",
        ma_cau_cha_bo_qua=20,
        phu_thuoc=pt_bo_cha,
    )
    assert [u.ma_cau_hoi for u in kq_bo_cha.ung_vien] == [30]
    assert kq_bo_cha.ket_luan == sts.MOI

    # 2. Không truyền ma_cau_cha_bo_qua nhưng cùng nguyên văn đề dẫn Cha, khác nội dung Con:
    #    chỉ gọi lại ma_hoa trên riêng phần Con để triệt tiêu điểm ảo do đề dẫn dài.
    so_lan_ma_hoa: list[str] = []

    def _ma_hoa_theo_noi_dung(text: str) -> list[float]:
        so_lan_ma_hoa.append(text)
        if "QuickSort" in text and "|" not in text:
            return [1.0, 0.0]
        if "không gian" in text and "|" not in text:
            return [0.0, 1.0]
        return [0.7, 0.7]

    pt_cung_cha = sts.PhuThuoc(
        tim_theo_hash=lambda *_: None,
        ma_hoa=_ma_hoa_theo_noi_dung,
        tim_top_k=lambda *a, **k: [
            {
                "ma_cau_hoi": 21,
                "noi_dung": "Mô phỏng từng bước QuickSort.",
                "diem_tuong_dong": 0.91,
                "ma_cau_cha": 20,
                "thu_tu_y": 1,
                "noi_dung_cha": "Cho mảng A = [5, 2, 9, 1]. Thực hiện:",
            },
        ],
        ghi_log_trung=lambda **_: 1,
    )
    kq_cung_cha = sts.kiem_tra_trung(
        "Đánh giá độ phức tạp không gian.",
        "DSA",
        noi_dung_cha="Cho mảng A = [5, 2, 9, 1]. Thực hiện:",
        phu_thuoc=pt_cung_cha,
    )
    assert kq_cung_cha.ket_luan == sts.MOI
    assert kq_cung_cha.ung_vien[0].diem_cosine == 0.0
    assert len(so_lan_ma_hoa) == 3  # 1 lần ghép ngữ cảnh + 2 lần riêng phần Con


def test_sts_phan_biet_hai_cau_con_cung_loi_hoi_nhung_khac_cau_cha() -> None:
    # Hai câu con giống hệt lời hỏi nhưng đề dẫn Cha khác nhau (QuickSort vs MergeSort)
    da_goi_ma_hoa: list[str] = []

    def _ma_hoa(text: str) -> list[float]:
        da_goi_ma_hoa.append(text)
        return [1.0, 0.0]

    pt = sts.PhuThuoc(
        tim_theo_hash=lambda *_: None,
        ma_hoa=_ma_hoa,
        tim_top_k=lambda *a, **k: [
            {
                "ma_cau_hoi": 41,
                "noi_dung": "Đánh giá độ phức tạp thời gian của thuật toán trên.",
                "diem_tuong_dong": 0.91,
                "ma_cau_cha": 40,
                "thu_tu_y": 1,
                "noi_dung_cha": "Cho thuật toán QuickSort trên mảng n phần tử.",
                "dap_an": {"loai_cau": "ESSAY"},
            }
        ],
        ghi_log_trung=lambda **_: 1,
    )
    kq = sts.kiem_tra_trung(
        "Đánh giá độ phức tạp thời gian của thuật toán trên.",
        "DSA",
        noi_dung_cha="Cho thuật toán MergeSort trên mảng n phần tử.",
        phu_thuoc=pt,
    )
    # Khác Cha -> KHÔNG gọi thừa ma_hoa riêng phần Con
    assert len(da_goi_ma_hoa) == 1
    assert kq.ket_luan == sts.NGHI_TRUNG
    assert kq.thuat_toan == sts.THUAT_TOAN_COSINE_RULE
    assert kq.ung_vien[0].can_xem_ky is True
    assert any("ngữ cảnh" in r.lower() or "cha" in r.lower() for r in kq.ung_vien[0].ly_do_bay)

    # Khác số liệu nằm ở đề dẫn Cha (n = 5 vs n = 10) cũng bị bắt
    ly_do_so = sts_rules.canh_bao_ngu_canh_cha(
        "Cho đoạn code đệ quy với n = 5.",
        "Cho đoạn code đệ quy với n = 10.",
    )
    assert any("số liệu" in r.lower() for r in ly_do_so)
    # Cùng đề dẫn Cha -> không cảnh báo
    assert sts_rules.canh_bao_ngu_canh_cha(
        "Cho thuật toán QuickSort trên mảng n phần tử.",
        "Cho thuật toán QuickSort trên mảng n phần tử.",
    ) == []


def test_sts_ghi_log_false_khong_ghi_lich_su_trung() -> None:
    logs: list[dict[str, Any]] = []

    def _ghi_log(**kw: Any) -> int:
        logs.append(kw)
        return 123

    # Nhánh 1: Trùng Hash nhưng ghi_log=False -> không ghi lịch sử
    pt_hash = sts.PhuThuoc(
        tim_theo_hash=lambda *_: {
            "ma_cau_hoi": 7,
            "noi_dung": "Stack là gì?",
            "ma_mon_hoc": "DSA",
        },
        ma_hoa=lambda _: [1.0],
        tim_top_k=lambda *a, **k: [],
        ghi_log_trung=_ghi_log,
    )
    kq_hash = sts.kiem_tra_trung("Stack là gì?", "DSA", ghi_log=False, phu_thuoc=pt_hash)
    assert kq_hash.ket_luan == sts.TRUNG
    assert kq_hash.ma_lich_su is None
    assert logs == []

    # Nhánh 2: Trùng Vector (Cosine >= 0.85) nhưng ghi_log=False -> không ghi lịch sử
    pt_vec = sts.PhuThuoc(
        tim_theo_hash=lambda *_: None,
        ma_hoa=lambda _: [1.0],
        tim_top_k=lambda *a, **k: [
            {
                "ma_cau_hoi": 15,
                "noi_dung": "Ngăn xếp hoạt động theo nguyên tắc nào?",
                "diem_tuong_dong": 0.93,
            }
        ],
        ghi_log_trung=_ghi_log,
    )
    kq_vec = sts.kiem_tra_trung(
        "Nguyên tắc hoạt động của ngăn xếp là gì?",
        "DSA",
        ghi_log=False,
        phu_thuoc=pt_vec,
    )
    assert kq_vec.ket_luan == sts.TRUNG
    assert kq_vec.ma_lich_su is None
    assert logs == []


def test_sts_hash_exclude_id_parent_va_chan_fk_23503_khi_ghi_log(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from collections.abc import Iterator
    from contextlib import contextmanager

    from core import db

    # 1. db.find_by_hash chỉ gắn thêm điều kiện khi exclude_id / exclude_parent_id khác None
    calls: list[tuple[str, Any]] = []

    class _Cur:
        def execute(self, sql: str, params: Any = None) -> None:
            calls.append((sql, params))

        def fetchone(self) -> Any:
            return None

    @contextmanager
    def _ctx() -> Iterator[_Cur]:
        yield _Cur()

    monkeypatch.setattr(db, "_db_cursor", _ctx)
    db.find_by_hash("a" * 64, "DSA")
    assert "ma_cau_hoi <>" not in calls[-1][0] and "ma_cau_cha <>" not in calls[-1][0]

    db.find_by_hash("a" * 64, "DSA", exclude_id=50, exclude_parent_id=20)
    assert "ch.ma_cau_hoi <> %s" in calls[-1][0]
    assert "(ch.ma_cau_cha IS NULL OR ch.ma_cau_cha <> %s)" in calls[-1][0]
    assert calls[-1][1] == ["a" * 64, "DSA", 50, 20]

    # 2. Tầng Hash của sts.kiem_tra_trung truyền exclude_id/exclude_parent_id để không bị LIMIT 1 che mất câu trùng khác (#80)
    nhan_tham_so_hash: list[tuple[Any, ...]] = []
    ghi_logs: list[dict[str, Any]] = []

    def _tim_hash(*args: Any) -> dict[str, Any] | None:
        nhan_tham_so_hash.append(args)
        exclude_id = args[2] if len(args) > 2 else None
        if exclude_id == 50:
            return {"ma_cau_hoi": 80, "noi_dung": "Stack là gì?", "ma_mon_hoc": "DSA"}
        return {"ma_cau_hoi": 50, "noi_dung": "Stack là gì?", "ma_mon_hoc": "DSA"}

    pt_khong_ton_tai = sts.PhuThuoc(
        tim_theo_hash=_tim_hash,
        ma_hoa=lambda _: [1.0],
        tim_top_k=lambda *_a, **_k: [],
        ghi_log_trung=lambda **kw: (ghi_logs.append(kw), 777)[1],
        cau_hoi_ton_tai=lambda qid: qid == 80,  # ID 50 giả lập không tồn tại -> hạ về None
    )
    kq = sts.kiem_tra_trung(
        "Stack là gì?",
        "DSA",
        ghi_log=True,
        ma_cau_hoi_bo_qua=50,
        ma_cau_cha_bo_qua=20,
        phu_thuoc=pt_khong_ton_tai,
    )
    assert kq.trung_hash is True and kq.ket_luan == sts.TRUNG
    assert kq.ung_vien[0].ma_cau_hoi == 80
    assert nhan_tham_so_hash[0][2:] == (50, 20)
    # ma_cau_hoi_bo_qua=50 không tồn tại trong cau_hoi -> lưu None để không nổ FK 23503
    assert ghi_logs[0]["ma_cau_hoi_goc"] is None

    # Ngược lại nếu ma_cau_hoi_bo_qua tồn tại thật -> giữ nguyên ID gốc trong log
    ghi_logs.clear()
    pt_ton_tai = sts.PhuThuoc(
        tim_theo_hash=_tim_hash,
        ma_hoa=lambda _: [1.0],
        tim_top_k=lambda *_a, **_k: [],
        ghi_log_trung=lambda **kw: (ghi_logs.append(kw), 778)[1],
        cau_hoi_ton_tai=lambda qid: qid in (50, 80),
    )
    sts.kiem_tra_trung(
        "Stack là gì?",
        "DSA",
        ghi_log=True,
        ma_cau_hoi_bo_qua=50,
        phu_thuoc=pt_ton_tai,
    )
    assert ghi_logs[0]["ma_cau_hoi_goc"] == 50


def test_sts_cau_con_mo_rong_top_k_va_sap_xep_lai_sau_khi_cham_rieng_con() -> None:
    top_k_yeu_cau: list[int] = []
    cha_chung = "Cho đồ thị có hướng G = (V, E) biểu diễn bằng danh sách kề."

    def _ma_hoa(van_ban: str) -> list[float]:
        if "|" in van_ban:
            return [1.0, 0.0]
        if "Dijkstra" in van_ban:
            return [1.0, 0.0]
        return [0.0, 1.0]

    def _tim_top_k(_vec: Any, _mon: str, *, top_k: int = 5, **_kw: Any) -> list[dict[str, Any]]:
        top_k_yeu_cau.append(top_k)
        # 3 ý cùng Cha đứng đầu với điểm ghép ảo 0.93, nhưng khác hoàn toàn nội dung ý con;
        # câu trùng thật (hạng 4, điểm 0.89) đứng phía sau top_k=3.
        return [
            {
                "ma_cau_hoi": 10 + i,
                "noi_dung": f"Viết hàm đếm bậc vào của đỉnh {i}.",
                "diem_tuong_dong": 0.93 - i * 0.01,
                "ma_cau_cha": 10,
                "thu_tu_y": i,
                "noi_dung_cha": cha_chung,
            }
            for i in (1, 2, 3)
        ] + [
            {
                "ma_cau_hoi": 99,
                "noi_dung": "Trình bày thuật toán Dijkstra tìm đường đi ngắn nhất trên đồ thị G.",
                "diem_tuong_dong": 0.89,
                "ma_cau_cha": None,
                "noi_dung_cha": "",
            }
        ]

    pt = sts.PhuThuoc(
        tim_theo_hash=lambda *_: None,
        ma_hoa=_ma_hoa,
        tim_top_k=_tim_top_k,
        ghi_log_trung=lambda **_: 1,
    )
    kq = sts.kiem_tra_trung(
        "Trình bày thuật toán Dijkstra tìm đường đi ngắn nhất.",
        "DSA",
        top_k=3,
        noi_dung_cha=cha_chung,
        phu_thuoc=pt,
    )
    assert top_k_yeu_cau == [10]  # max(3 * 3, 10)
    assert kq.ket_luan == sts.TRUNG
    assert len(kq.ung_vien) == 3
    # Phải được sort lại giảm dần theo diem_cosine: câu #99 (0.89) nhảy lên đầu bảng
    assert kq.ung_vien[0].ma_cau_hoi == 99
    assert kq.ung_vien[0].diem_cosine == 0.89
    assert [u.diem_cosine for u in kq.ung_vien] == sorted(
        (u.diem_cosine for u in kq.ung_vien), reverse=True
    )


def test_clean_nul_type_k_mot_dong_ascii_isdigit_va_canh_bao_nhan_chu() -> None:
    from core.clean import chuan_hoa_thu_tu_y

    # 1. Lọc ký tự NUL \x00 ngay đầu clean_question
    sach_nul = clean_question("Câu 1:\x00 Stack\x00 là gì?")
    assert "\x00" not in sach_nul["clean_text"]
    assert sach_nul["clean_text"] == "Stack là gì?"

    # 2. Giữ lại nhãn "1." ở câu Type K viết 1 dòng khi có "2." phía sau
    type_k_1_dong = clean_question(
        "Câu 5: 1. Stack hoạt động theo LIFO. 2. Queue hoạt động theo FIFO. Phát biểu nào đúng?"
    )
    assert type_k_1_dong["clean_text"].startswith(
        "1. Stack hoạt động theo LIFO. 2. Queue hoạt động theo FIFO."
    )

    # 3. Ký tự mũ Unicode '²' không lọt isdigit() gây nổ int('²')
    assert chuan_hoa_chuong("²") == "²"
    with pytest.raises(ValueError, match="Thứ tự ý không hợp lệ"):
        chuan_hoa_thu_tu_y("²")

    # 4. canh_bao_dap_an_mcq bắt lệch tập nhãn chữ cái Type K (a), (b) vs (a), (b), (c)
    for moi, kho in (
        ("(a) và (b)", "(a) và (b), (c)"),
        ("Chỉ (a), (b)", "Cả (a), (b) và (c)"),
        ("Chỉ a và b đúng", "Chỉ a, b và c đúng"),
        ("Mệnh đề A, B", "Mệnh đề A, B, C"),
    ):
        assert any(
            "Khác đáp án đúng MCQ" in r
            for r in sts_rules.canh_bao_dap_an_mcq(moi, kho)
        ), f"Phải cảnh báo cho cặp nhãn chữ Type K ({moi!r}, {kho!r})"

    assert sts_rules.canh_bao_dap_an_mcq("(a) và (b)", "a và b") == []




