from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

import numpy as np
import pytest

from core import db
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


def test_db_search_str_candidates_loc_essay_va_ef_search(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[tuple[str, Any]] = []

    class _FakeCursor:
        def execute(self, sql: str, params: Any = None) -> None:
            calls.append((sql, params))

        def fetchall(self) -> list[Any]:
            return []

    @contextmanager
    def _fake_ctx() -> Iterator[_FakeCursor]:
        yield _FakeCursor()

    monkeypatch.setattr(db, "_db_cursor", _fake_ctx)
    vec = np.ones(db.VECTOR_DIM, dtype=np.float32)

    assert db.search_str_candidates(vec, " dsa ", top_k=100, loai_cau="ESSAY") == []
    assert len(calls) == 2
    assert "set_config('hnsw.ef_search', %s, true)" in calls[0][0]
    assert int(calls[0][1][0]) >= 400
    assert "UPPER(COALESCE(ch.dap_an->>'loai_cau', 'ESSAY')) = %s" in calls[1][0]
    assert "COALESCE(ch.dap_an->>'loai_cau', '')" not in calls[1][0]


def test_tim_kiem_lien_quan_noi_can_lay_100() -> None:
    ghi_nhan: list[int] = []

    def _gia_ung_vien(_vec: Any, _ma_mon: str | None, **kw: Any) -> list[dict[str, Any]]:
        ghi_nhan.append(int(kw["top_k"]))
        return []

    pt = str_service.PhuThuocSTR(ma_hoa=lambda _: [1.0], tim_ung_vien=_gia_ung_vien)
    str_service.tim_kiem_lien_quan("BFS", top_k=10, phu_thuoc=pt)
    str_service.tim_kiem_lien_quan("BFS", top_k=30, phu_thuoc=pt)

    assert ghi_nhan == [100, 150]


@pytest.mark.parametrize("gia_tri_loi", [float("nan"), float("inf"), float("-inf")])
def test_tinh_diem_lien_quan_nan_inf_khong_bi_kep_thanh_1(gia_tri_loi: float) -> None:
    diem, mb, mc = str_service.tinh_diem_lien_quan(
        gia_tri_loi, ma_muc_do_cau=1, clo_cau="CLO1"
    )
    assert (diem, mb, mc) == (0.0, 0.0, 0.0)

    pt = str_service.PhuThuocSTR(
        ma_hoa=lambda _: [1.0],
        tim_ung_vien=lambda *_a, **_k: [
            {
                "ma_cau_hoi": 99,
                "ma_mon_hoc": "DSA",
                "ten_mon_hoc": "CTDL",
                "ma_chuong": 1,
                "ten_chuong": "Ch1",
                "ma_muc_do": 1,
                "ten_muc_do": "Nhận biết",
                "clo": "CLO1",
                "loai_cau": "ESSAY",
                "noi_dung": "Câu có vector lỗi",
                "diem_tuong_dong": gia_tri_loi,
            }
        ],
    )
    kq = str_service.tim_kiem_lien_quan("BFS", top_k=5, phu_thuoc=pt)
    assert len(kq.ket_qua) == 1
    assert kq.ket_qua[0].diem_cosine == 0.0
    assert kq.ket_qua[0].diem_lien_quan == 0.0
    assert kq.ket_qua[0].muc_lien_quan == str_service.IT_LIEN_QUAN


def test_tim_kiem_lien_quan_tra_ngu_canh_cha_con_va_tuong_thich_nguoc(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from api import routes_m2
    from api.schemas import TimKiemRequest

    ung_vien = [
        {
            "ma_cau_hoi": 10,
            "ma_mon_hoc": "DSA",
            "ten_mon_hoc": "CTDL",
            "ma_chuong": 1,
            "ten_chuong": "Ch1",
            "ma_muc_do": 1,
            "ten_muc_do": "Nhận biết",
            "clo": "CLO1",
            "loai_cau": "MCQ",
            "noi_dung": "Câu đơn không truyền khóa Cha–Con",
            "diem_tuong_dong": 0.60,
        },
        {
            "ma_cau_hoi": 21,
            "ma_mon_hoc": "DSA",
            "ten_mon_hoc": "CTDL",
            "ma_chuong": 2,
            "ten_chuong": "Ch2",
            "ma_muc_do": 2,
            "ten_muc_do": "Thông hiểu",
            "clo": "CLO2",
            "loai_cau": "MCQ",
            "noi_dung": "Nút gốc của cây là gì?",
            "diem_tuong_dong": 0.90,
            "ma_cau_cha": 20,
            "thu_tu_y": 1,
            "noi_dung_cha": "Cho cây BST:\nChèn 8, 3, 10.",
            "loai_nhom": "",
            "kieu_hien_thi": "",
        },
        {
            "ma_cau_hoi": 32,
            "ma_mon_hoc": "DSA",
            "ten_mon_hoc": "CTDL",
            "ma_chuong": 3,
            "ten_chuong": "Ch3",
            "ma_muc_do": 3,
            "ten_muc_do": "Vận dụng",
            "clo": "CLO3",
            "loai_cau": "ESSAY",
            "noi_dung": "Viết truy vấn SQL thống kê mượn quá hạn.",
            "diem_tuong_dong": 0.85,
            "ma_cau_cha": 30,
            "thu_tu_y": 2,
            "noi_dung_cha": "Cho lược đồ thư viện UNETI:\nSACH(MaS, TenS)",
            "loai_nhom": "GROUP_ESSAY",
            "kieu_hien_thi": "CHUM",
        },
    ]
    pt = str_service.PhuThuocSTR(
        ma_hoa=lambda _: [1.0],
        tim_ung_vien=lambda *_a, **_k: ung_vien,
        ten_model="m",
    )

    kq_dict = str_service.tim_kiem_lien_quan(
        "cây BST và SQL", ma_mon_hoc="DSA", top_k=5, phu_thuoc=pt
    ).to_dict()
    theo_id = {c["ma_cau_hoi"]: c for c in kq_dict["ket_qua"]}

    # Câu đơn giữ mặc định tương thích ngược 100%
    assert theo_id[10]["ma_cau_cha"] is None
    assert theo_id[10]["thu_tu_y"] is None
    assert theo_id[10]["noi_dung_cha"] == ""
    assert theo_id[10]["loai_nhom"] == ""
    assert theo_id[10]["kieu_hien_thi"] == ""

    # Câu con GROUP_MCQ tự suy loai_nhom khi để trống và giữ nguyên xuống dòng
    assert theo_id[21]["ma_cau_cha"] == 20
    assert theo_id[21]["thu_tu_y"] == 1
    assert theo_id[21]["noi_dung_cha"] == "Cho cây BST:\nChèn 8, 3, 10."
    assert theo_id[21]["loai_nhom"] == "GROUP_MCQ"
    assert theo_id[21]["kieu_hien_thi"] == ""

    # Câu con GROUP_ESSAY chùm giữ nguyên kieu_hien_thi chuẩn hóa chữ thường
    assert theo_id[32]["ma_cau_cha"] == 30
    assert theo_id[32]["thu_tu_y"] == 2
    assert theo_id[32]["noi_dung_cha"] == "Cho lược đồ thư viện UNETI:\nSACH(MaS, TenS)"
    assert theo_id[32]["loai_nhom"] == "GROUP_ESSAY"
    assert theo_id[32]["kieu_hien_thi"] == "chum"

    # Kiểm tra qua handler POST /api/tim-kiem
    monkeypatch.setattr(str_service, "tao_phu_thuoc_that", lambda: pt)
    api_res = routes_m2.tim_kiem_cau_hoi(
        TimKiemRequest(noi_dung="cây BST", ma_mon_hoc="DSA", top_k=5)
    )
    api_by_id = {c["ma_cau_hoi"]: c for c in api_res["ket_qua"]}
    assert api_by_id[21]["noi_dung_cha"] == "Cho cây BST:\nChèn 8, 3, 10."
    assert api_by_id[32]["kieu_hien_thi"] == "chum"