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
        "Cho thuật toán QuickSort với mảng n phần tử.\nĐánh giá độ phức tạp thời gian."
    ]
    assert kq.noi_dung_da_lam_sach == "Đánh giá độ phức tạp thời gian."
    assert da_tim_hash[0] != clean_question("Đánh giá độ phức tạp thời gian.")["content_hash"]
    assert kq.ung_vien[0].ma_cau_cha == 20
    assert kq.ung_vien[0].thu_tu_y == 2
    assert kq.ung_vien[0].noi_dung_cha == "Cho thuật toán QuickSort với mảng n phần tử."

