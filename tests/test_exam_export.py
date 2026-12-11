from __future__ import annotations

import io
import zipfile

import pytest
from docx import Document

from core.exam_generation.exam_export import (
    xuat_bo_de_zip,
    xuat_dap_an_docx,
    xuat_de_thi_docx,
)

MAU_CAU_HOI = [
    {
        "thu_tu": 1,
        "loai_cau": "MCQ",
        "noi_dung": "Cấu trúc dữ liệu Stack hoạt động theo nguyên tắc nào?",
        "lua_chon": {"A": "FIFO", "B": "LIFO", "C": "Random", "D": "Priority"},
        "dap_an_dung": "B",
        "diem": 2.5,
    },
    {
        "thu_tu": 2,
        "loai_cau": "MCQ",
        "noi_dung": "Độ phức tạp thời gian trung bình của tìm kiếm nhị phân là gì?",
        "lua_chon": {
            "A": "O(1) trong mọi trường hợp bất kể kích thước mảng",
            "B": "O(log n) nhờ chia đôi không gian tìm kiếm mỗi bước",
            "C": "O(n) do phải duyệt tuần tự từng phần tử",
            "D": "O(n^2) khi mảng có phần tử trùng lặp",
        },
        "dap_an_dung": "B",
        "diem": 2.5,
    },
    {
        "thu_tu": 3,
        "loai_cau": "ESSAY",
        "noi_dung": "Trình bày thuật toán duyệt đồ thị BFS và độ phức tạp.",
        "lua_chon": {},
        "dap_an_dung": "Dùng hàng đợi Queue, đánh dấu đỉnh đã thăm. Độ phức tạp O(V + E).",
        "diem": 5.0,
    },
]


def test_xuat_de_thi_khong_lo_dap_an() -> None:
    raw = xuat_de_thi_docx(
        MAU_CAU_HOI,
        tieu_de="Đề thi giữa kỳ",
        ma_mon_hoc="DSA",
        ten_mon_hoc="Cấu trúc dữ liệu",
        thoi_gian_lam_bai=60,
        ma_de="101",
    )
    doc = Document(io.BytesIO(raw))
    noi_dung = "\n".join(p.text for p in doc.paragraphs)
    assert "PHẦN I. TRẮC NGHIỆM" in noi_dung
    assert "PHẦN II. TỰ LUẬN" in noi_dung
    assert "Stack" in noi_dung
    assert "Dùng hàng đợi Queue" not in noi_dung


def test_xuat_dap_an_co_bang_mcq_va_huong_dan_tu_luan() -> None:
    raw = xuat_dap_an_docx(
        MAU_CAU_HOI,
        tieu_de="Đề thi giữa kỳ",
        ma_mon_hoc="DSA",
        ma_de="101",
    )
    doc = Document(io.BytesIO(raw))
    noi_dung = "\n".join(p.text for p in doc.paragraphs)
    assert "I. BẢNG ĐÁP ÁN TRẮC NGHIỆM" in noi_dung
    assert "II. HƯỚNG DẪN CHẤM TỰ LUẬN" in noi_dung
    assert "Dùng hàng đợi Queue" in noi_dung
    assert len(doc.tables) == 2  # 1 bảng khung tiêu đề + 1 bảng đáp án MCQ


def test_xuat_bo_de_zip_du_file() -> None:
    raw_zip = xuat_bo_de_zip(
        [
            {"ma_de": "101", "cau_hoi": MAU_CAU_HOI},
            {"ma_de": "102", "cau_hoi": list(reversed(MAU_CAU_HOI))},
        ],
        tieu_de="Đề thi giữa kỳ",
        ma_mon_hoc="DSA",
    )
    with zipfile.ZipFile(io.BytesIO(raw_zip)) as zf:
        assert sorted(zf.namelist()) == [
            "DSA_DapAn_101.docx",
            "DSA_DapAn_102.docx",
            "DSA_De_101.docx",
            "DSA_De_102.docx",
        ]


def test_rong_bao_loi() -> None:
    with pytest.raises(ValueError):
        xuat_de_thi_docx([])
    with pytest.raises(ValueError):
        xuat_dap_an_docx([])
    with pytest.raises(ValueError):
        xuat_bo_de_zip([])