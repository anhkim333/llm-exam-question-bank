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
    m3 = clean_question("Câu 5: Phát biểu nào sau đây đúng về cây AVL?", "  cân bằng độ cao. ")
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