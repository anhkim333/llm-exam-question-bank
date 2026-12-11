from __future__ import annotations

import io
import zipfile
from typing import Any

import pytest
from docx import Document
from fastapi import HTTPException

from api import routes_m3
from api.schemas import LuuDeThiRequest, SinhDeRequest, XuatDeTruocRequest

MAU_CHI_TIET_DB: list[dict[str, Any]] = [
    {
        "thu_tu": 1,
        "ma_cau_hoi": 10,
        "ma_chuong": 1,
        "thu_tu_chuong": 1,
        "ten_chuong": "Chương 1",
        "ma_muc_do": 1,
        "ten_muc_do": "Nhận biết",
        "noi_dung": "Stack hoạt động theo nguyên tắc nào?",
        "dap_an": {
            "loai_cau": "MCQ",
            "clo": "CLO1",
            "lua_chon": {"A": "FIFO", "B": "LIFO", "C": "Random", "D": "Tree"},
            "dap_an_dung": "b",
        },
        "diem": 5.0,
    },
    {
        "thu_tu": 2,
        "ma_cau_hoi": 11,
        "ma_chuong": 2,
        "thu_tu_chuong": 2,
        "ten_chuong": "Chương 2",
        "ma_muc_do": 2,
        "ten_muc_do": "Thông hiểu",
        "noi_dung": "Trình bày thuật toán duyệt đồ thị BFS.",
        "dap_an": {
            "loai_cau": "ESSAY",
            "clo": "CLO2",
            "dap_an_dung": "Dùng hàng đợi Queue, đánh dấu đỉnh đã thăm.",
        },
        "diem": 5.0,
    },
]

MAU_DE_DB: dict[str, Any] = {
    "ma_de_thi": "DSA_20261212_01",
    "ma_mon_hoc": "DSA",
    "ten_mon_hoc": "Cấu trúc dữ liệu và Giải thuật",
    "tieu_de": "Đề thi giữa kỳ",
    "thoi_gian_lam_bai": 60,
    "tong_so_cau": 2,
    "chi_tiet": MAU_CHI_TIET_DB,
}


def test_sinh_de_request_ep_kieu_va_bo_khoang_trang() -> None:
    req = SinhDeRequest.model_validate(
        {
            "ma_mon_hoc": " DSA ",
            "tieu_de": " Đề giữa kỳ ",
            "tong_so_cau": 10,
            "phan_bo_bloom": {"1": 5, "2": 5},
            "rang_buoc_chuong": {"1": [2, 6]},
            "loai_cau": "",
            "seed": "",
        }
    )
    assert req.ma_mon_hoc == "DSA"
    assert req.phan_bo_bloom == {1: 5, 2: 5}
    assert req.loai_cau is None
    assert req.seed is None


def test_luu_de_thi_tu_sinh_ma_de(monkeypatch: pytest.MonkeyPatch) -> None:
    da_goi: dict[str, Any] = {}

    def _gia_save(
        ma_de_thi: str,
        ma_mon_hoc: str,
        tieu_de: str,
        thoi_gian: int,
        chi_tiet: list[dict[str, Any]],
    ) -> dict[str, Any]:
        da_goi.update(
            ma_de_thi=ma_de_thi,
            ma_mon_hoc=ma_mon_hoc,
            tieu_de=tieu_de,
            thoi_gian=thoi_gian,
            so_cau=len(chi_tiet),
        )
        return {"ma_de_thi": ma_de_thi, "tong_so_cau": len(chi_tiet)}

    monkeypatch.setattr(routes_m3.db, "save_exam", _gia_save)
    payload = LuuDeThiRequest.model_validate(
        {
            "ma_de_thi": "   ",
            "ma_mon_hoc": "DSA",
            "tieu_de": "Đề kiểm tra",
            "chi_tiet": [{"ma_cau_hoi": 10, "thu_tu": 1, "diem": 10.0}],
        }
    )
    kq = routes_m3.luu_de_thi(payload)
    assert kq["ma_de_thi"].startswith("DSA_")
    assert da_goi["so_cau"] == 1


def test_chi_tiet_va_xoa_de_khong_ton_tai_404(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(routes_m3.db, "get_exam_detail", lambda _: None)
    monkeypatch.setattr(routes_m3.db, "delete_exam", lambda _: False)

    with pytest.raises(HTTPException) as exc_get:
        routes_m3.chi_tiet_de_thi("KHONG_CO")
    assert exc_get.value.status_code == 404

    with pytest.raises(HTTPException) as exc_del:
        routes_m3.xoa_de_thi("KHONG_CO")
    assert exc_del.value.status_code == 404


def test_xuat_de_da_luu_docx_va_zip(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(routes_m3.db, "get_exam_detail", lambda _: MAU_DE_DB)

    res_de = routes_m3.xuat_de_da_luu("DSA_20261212_01", loai="de", ma_de="101")
    doc = Document(io.BytesIO(res_de.body))
    text = "\n".join(p.text for p in doc.paragraphs)
    assert "Stack hoạt động" in text
    assert "Dùng hàng đợi Queue" not in text

    res_zip = routes_m3.xuat_de_da_luu("DSA_20261212_01", loai="zip", so_ma_de=2)
    with zipfile.ZipFile(io.BytesIO(res_zip.body)) as zf:
        assert len(zf.namelist()) == 4


def test_xuat_de_xem_truoc_rong_bao_400() -> None:
    payload = XuatDeTruocRequest(loai="de", cac_cau=[])
    with pytest.raises(HTTPException) as exc:
        routes_m3.xuat_de_xem_truoc(payload)
    assert exc.value.status_code == 400