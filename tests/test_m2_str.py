from __future__ import annotations

from typing import Any

import pytest

from core.str_processing import str as str_service


def test_tinh_diem_lien_quan_chuan_hoa_trong_so_dong() -> None:
    d_du, mb, mc = str_service.tinh_diem_lien_quan(
        0.80,
        ma_muc_do_cau=2,
        clo_cau="CLO2",
        bloom_muc_tieu=2,
        clo_muc_tieu="clo 2",
    )
    assert (d_du, mb, mc) == (0.86, 1.0, 1.0)

    d_bloom, mb2, mc2 = str_service.tinh_diem_lien_quan(
        0.80,
        ma_muc_do_cau=2,
        clo_cau="CLO2",
        bloom_muc_tieu=2,
        clo_muc_tieu=None,
    )
    assert d_bloom == pytest.approx(round((0.70 * 0.80 + 0.15) / 0.85, 4))
    assert (mb2, mc2) == (1.0, 0.0)

    d_tu_do, _, _ = str_service.tinh_diem_lien_quan(
        0.80, ma_muc_do_cau=1, clo_cau="CLO1"
    )
    assert d_tu_do == 0.80

    d_am, _, _ = str_service.tinh_diem_lien_quan(
        -0.5, ma_muc_do_cau=1, clo_cau="CLO1"
    )
    assert d_am == 0.0


def test_tim_kiem_lien_quan_xep_hang_bo_qua_va_tat_ca_mon() -> None:
    ghi_nhan: dict[str, Any] = {}

    def _gia_ung_vien(_vec: Any, ma_mon: str | None, **kw: Any) -> list[dict[str, Any]]:
        ghi_nhan["ma_mon"] = ma_mon
        ghi_nhan["top_k"] = kw["top_k"]
        return [
            {
                "ma_cau_hoi": 1,
                "ma_mon_hoc": "DSA",
                "ten_mon_hoc": "CTDL",
                "ma_chuong": 1,
                "ten_chuong": "Ch1",
                "ma_muc_do": 1,
                "ten_muc_do": "Nhận biết",
                "clo": "CLO1",
                "loai_cau": "MCQ",
                "noi_dung": "Câu 1 cosine nhỉnh hơn nhưng lệch Bloom/CLO",
                "diem_tuong_dong": 0.78,
            },
            {
                "ma_cau_hoi": 2,
                "ma_mon_hoc": "DSA",
                "ten_mon_hoc": "CTDL",
                "ma_chuong": 2,
                "ten_chuong": "Ch2",
                "ma_muc_do": 2,
                "ten_muc_do": "Thông hiểu",
                "clo": "CLO2",
                "loai_cau": "MCQ",
                "noi_dung": "Câu 2 khớp cả Bloom và CLO",
                "diem_tuong_dong": 0.72,
            },
            {
                "ma_cau_hoi": 3,
                "ma_mon_hoc": "DSA",
                "ten_mon_hoc": "CTDL",
                "ma_chuong": 2,
                "ten_chuong": "Ch2",
                "ma_muc_do": 2,
                "ten_muc_do": "Thông hiểu",
                "clo": "CLO2",
                "loai_cau": "ESSAY",
                "noi_dung": "Câu 3 bị bỏ qua",
                "diem_tuong_dong": 0.99,
            },
        ]

    pt = str_service.PhuThuocSTR(
        ma_hoa=lambda _: [1.0], tim_ung_vien=_gia_ung_vien, ten_model="m"
    )
    kq = str_service.tim_kiem_lien_quan(
        "duyệt đồ thị BFS",
        ma_mon_hoc="   ",
        top_k=2,
        bloom_muc_tieu=2,
        clo_muc_tieu="CLO2",
        ma_cau_hoi_bo_qua=3,
        phu_thuoc=pt,
    )
    assert ghi_nhan["ma_mon"] is None
    assert ghi_nhan["top_k"] >= 51
    assert [c.ma_cau_hoi for c in kq.ket_qua] == [2, 1]
    assert kq.ket_qua[0].muc_lien_quan == str_service.RAT_LIEN_QUAN


def test_tim_kiem_lien_quan_tham_so_sai_bao_loi() -> None:
    pt = str_service.PhuThuocSTR(ma_hoa=lambda _: [1.0], tim_ung_vien=lambda *a, **k: [])
    with pytest.raises(ValueError):
        str_service.tim_kiem_lien_quan("BFS", top_k=0, phu_thuoc=pt)
    with pytest.raises(ValueError):
        str_service.tim_kiem_lien_quan("BFS", bloom_muc_tieu=5, phu_thuoc=pt)

def test_api_main_import_khong_loi_va_khong_trung_route() -> None:
    from api import routes_m1, routes_m2, routes_m3
    from api.main import app

    assert "post" in app.openapi()["paths"]["/api/tim-kiem"]

    cac_route = [
        (r.path, tuple(sorted(r.methods)))
        for module in (routes_m1, routes_m2, routes_m3)
        for r in module.router.routes
    ]
    assert ("/api/tim-kiem", ("POST",)) in cac_route
    assert len(cac_route) == len(set(cac_route))