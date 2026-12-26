from __future__ import annotations

import io
import zipfile
from typing import Any

import pytest
from docx import Document
from fastapi import HTTPException

from api import routes_m3
from api.schemas import LuuDeThiRequest, SinhDeRequest, XuatDeTruocRequest
from core.exam_generation import exam_export
from core.exam_generation.question_gen import (
    CauHoiTrongDe,
    MaTranDeThi,
    PhuThuocSinhDe,
    co_the_dao_lua_chon,
    kiem_tra_kha_thi,
    kiem_tra_ma_tran,
    phan_bo_diem,
    sinh_cac_ma_de,
    sinh_de_tu_dong,
)


def _tao_ung_vien(so_luong: int = 12) -> list[dict[str, Any]]:
    ds: list[dict[str, Any]] = []
    for i in range(1, so_luong + 1):
        bloom = ((i - 1) % 4) + 1
        loai = "MCQ" if i % 3 != 0 else "ESSAY"
        dap_an: dict[str, Any] = (
            {
                "loai_cau": "MCQ",
                "clo": f"CLO{bloom}",
                "lua_chon": {"A": f"A{i}", "B": f"B{i}", "C": f"C{i}", "D": f"D{i}"},
                "dap_an_dung": "B",
            }
            if loai == "MCQ"
            else {
                "loai_cau": "ESSAY",
                "clo": f"CLO{bloom}",
                "dap_an_dung": f"Hướng dẫn chấm câu {i}",
            }
        )
        ds.append(
            {
                "ma_cau_hoi": i,
                "ma_mon_hoc": "DSA",
                "ma_chuong": (i % 3) + 1,
                "thu_tu_chuong": (i % 3) + 1,
                "ten_chuong": f"Chương {(i % 3) + 1}",
                "ma_muc_do": bloom,
                "ten_muc_do": f"Mức {bloom}",
                "clo": f"CLO{bloom}",
                "loai_cau": loai,
                "noi_dung": f"Nội dung câu hỏi số {i}",
                "dap_an": dap_an,
                "so_lan_da_dung": 0 if i <= 4 else 5,
            }
        )
    return ds


# ---------- 1. Ma trận, giải chọn câu, chia điểm & đảo mã đề ----------

@pytest.mark.parametrize(
    "ma_tran_sai",
    [
        MaTranDeThi(ma_mon_hoc="", tieu_de="Đề", tong_so_cau=4),
        MaTranDeThi(ma_mon_hoc="DSA", tieu_de="Đề", tong_so_cau=0),
        MaTranDeThi(
            ma_mon_hoc="DSA", tieu_de="Đề", tong_so_cau=4, phan_bo_bloom={1: 2, 2: 1}
        ),
        MaTranDeThi(
            ma_mon_hoc="DSA", tieu_de="Đề", tong_so_cau=4, nguong_tuong_dong_toi_da=1.5
        ),
        MaTranDeThi(
            ma_mon_hoc="DSA", tieu_de="Đề", tong_so_cau=4, rang_buoc_chuong={1: (3, 1)}
        ),
    ],
)
def test_kiem_tra_ma_tran_sai_bao_loi(ma_tran_sai: MaTranDeThi) -> None:
    with pytest.raises(ValueError):
        kiem_tra_ma_tran(ma_tran_sai)


def test_precheck_bao_thieu_cau() -> None:
    uv = _tao_ung_vien(4)
    mt = MaTranDeThi(
        ma_mon_hoc="DSA",
        tieu_de="Đề thiếu",
        tong_so_cau=6,
        phan_bo_bloom={1: 3, 2: 3},
        rang_buoc_chuong={1: (4, 6)},
    )
    loi = kiem_tra_kha_thi(uv, kiem_tra_ma_tran(mt))
    assert len(loi) >= 2


def test_sinh_de_tranh_xung_dot_uu_tien_it_dung_va_tai_lap_seed() -> None:
    uv = _tao_ung_vien(12)
    pt = PhuThuocSinhDe(
        lay_ung_vien=lambda *a, **k: uv,
        lay_cap_xung_dot=lambda _ids, _thr: [(1, 2, 0.90)],
        lay_cap_giong_nhat=lambda ids: {
            "ma_cau_a": ids[0],
            "ma_cau_b": ids[1],
            "diem_tuong_dong": 0.45,
        },
    )
    mt = MaTranDeThi(
        ma_mon_hoc="DSA",
        tieu_de="Đề giữa kỳ",
        tong_so_cau=4,
        phan_bo_bloom={1: 1, 2: 1, 3: 1, 4: 1},
        so_ma_de=2,
        seed=42,
    )
    kq1 = sinh_de_tu_dong(mt, phu_thuoc=pt)
    kq2 = sinh_de_tu_dong(mt, phu_thuoc=pt)
    assert kq1.kha_thi is True
    ids1 = [c.ma_cau_hoi for c in kq1.de_goc]
    assert ids1 == [c.ma_cau_hoi for c in kq2.de_goc]
    assert not ({1, 2}.issubset(set(ids1)))
    assert len(kq1.cac_ma_de) == 2

    # Xung đột đầy giữa tất cả câu -> báo bất khả thi rõ ràng
    tat_ca_xung_dot = [(i, j, 0.95) for i in range(1, 13) for j in range(i + 1, 13)]
    pt_ket = PhuThuocSinhDe(
        lay_ung_vien=lambda *a, **k: uv,
        lay_cap_xung_dot=lambda _ids, _thr: tat_ca_xung_dot,
    )
    kq_ket = sinh_de_tu_dong(mt, phu_thuoc=pt_ket)
    assert kq_ket.kha_thi is False and len(kq_ket.loi_kha_thi) >= 1


@pytest.mark.parametrize("so_cau", [1, 3, 7, 15, 30, 40])
def test_phan_bo_diem_tong_chinh_xac_10(so_cau: int) -> None:
    ds_diem = phan_bo_diem(so_cau, 10.0)
    assert len(ds_diem) == so_cau
    assert round(sum(ds_diem), 2) == 10.0


def test_khong_dao_phuong_an_co_tat_ca_cac_phuong_an_tren() -> None:
    assert not co_the_dao_lua_chon(
        {"A": "X", "B": "Y", "C": "Z", "D": "Tất cả các phương án trên đều đúng"}
    )
    assert co_the_dao_lua_chon({"A": "Stack", "B": "Queue", "C": "Tree", "D": "Graph"})


# ---------- 2. Xuất file Word (.docx) & ZIP ----------

def test_xuat_docx_va_zip() -> None:
    uv = _tao_ung_vien(8)
    pt = PhuThuocSinhDe(
        lay_ung_vien=lambda *a, **k: uv,
        lay_cap_xung_dot=lambda _ids, _thr: [],
    )
    mt = MaTranDeThi(
        ma_mon_hoc="DSA",
        tieu_de="Đề thi thử",
        tong_so_cau=4,
        phan_bo_bloom={1: 1, 2: 1, 3: 1, 4: 1},
        so_ma_de=2,
        seed=7,
    )
    kq = sinh_de_tu_dong(mt, phu_thuoc=pt)
    assert kq.kha_thi is True

    raw_de = exam_export.xuat_de_thi_docx(kq.de_goc, tieu_de="Đề thi thử", ma_mon_hoc="DSA")
    text_de = "\n".join(p.text for p in Document(io.BytesIO(raw_de)).paragraphs)
    assert "Nội dung câu hỏi số" in text_de
    assert "Hướng dẫn chấm câu" not in text_de

    raw_da = exam_export.xuat_dap_an_docx(kq.de_goc, tieu_de="Đề thi thử", ma_mon_hoc="DSA")
    doc_da = Document(io.BytesIO(raw_da))
    assert len(doc_da.tables) >= 2
    assert "Hướng dẫn chấm câu" in "\n".join(p.text for p in doc_da.paragraphs)

    raw_zip = exam_export.xuat_bo_de_zip(kq.cac_ma_de, tieu_de="Đề thi thử", ma_mon_hoc="DSA")
    with zipfile.ZipFile(io.BytesIO(raw_zip)) as zf:
        assert len(zf.namelist()) == 4

    with pytest.raises(ValueError):
        exam_export.xuat_de_thi_docx([])


# ---------- 3. REST API Module 3 (schemas + routes_m3) ----------

def test_routes_m3_schemas_luu_404_va_xuat(monkeypatch: pytest.MonkeyPatch) -> None:
    req = SinhDeRequest.model_validate(
        {
            "ma_mon_hoc": " DSA ",
            "tieu_de": " Đề giữa kỳ ",
            "tong_so_cau": 4,
            "phan_bo_bloom": {"1": 2, "2": 2},
            "loai_cau": "",
            "seed": "",
        }
    )
    assert req.ma_mon_hoc == "DSA" and req.phan_bo_bloom == {1: 2, 2: 2}
    assert req.loai_cau is None and req.seed is None

    monkeypatch.setattr(
        routes_m3.db,
        "save_exam",
        lambda ma, *_a: {"ma_de_thi": ma, "tong_so_cau": 1},
    )
    luu = LuuDeThiRequest.model_validate(
        {
            "ma_de_thi": "   ",
            "ma_mon_hoc": "DSA",
            "tieu_de": "Đề 1",
            "chi_tiet": [{"ma_cau_hoi": 1, "thu_tu": 1, "diem": 10.0}],
        }
    )
    assert routes_m3.luu_de_thi(luu)["ma_de_thi"].startswith("DSA_")

    monkeypatch.setattr(routes_m3.db, "get_exam_detail", lambda _: None)
    monkeypatch.setattr(routes_m3.db, "delete_exam", lambda _: False)
    with pytest.raises(HTTPException) as exc_get:
        routes_m3.chi_tiet_de_thi("KHONG_CO")
    assert exc_get.value.status_code == 404
    with pytest.raises(HTTPException) as exc_del:
        routes_m3.xoa_de_thi("KHONG_CO")
    assert exc_del.value.status_code == 404

    mau_db: dict[str, Any] = {
        "ma_de_thi": "DSA_20261212_01",
        "ma_mon_hoc": "DSA",
        "ten_mon_hoc": "CTDL & GT",
        "tieu_de": "Đề giữa kỳ",
        "thoi_gian_lam_bai": 60,
        "tong_so_cau": 2,
        "cac_cau": _tao_ung_vien(3)[:2],
    }
    monkeypatch.setattr(routes_m3.db, "get_exam_detail", lambda _: mau_db)
    res_zip = routes_m3.xuat_de_da_luu("DSA_20261212_01", loai="zip", so_ma_de=2)
    with zipfile.ZipFile(io.BytesIO(res_zip.body)) as zf:
        assert len(zf.namelist()) == 4

    from pydantic import ValidationError

    with pytest.raises(ValidationError):
        XuatDeTruocRequest(loai="de", cac_cau=[])

    with pytest.raises(HTTPException) as exc_400:
        routes_m3.xuat_de_xem_truoc(
            XuatDeTruocRequest(loai="zip", cac_cau=[{"noi_dung": "x"}], cac_ma_de=[])
        )
    assert exc_400.value.status_code == 400


# ---------- 4. Hồi quy Đợt 2: Lát cắt 2 (models.py & variants.py) ----------


@pytest.mark.parametrize(
    "ma_tran_sai",
    [
        MaTranDeThi(ma_mon_hoc="DSA", tieu_de="Đề", tong_so_cau=150, tong_diem=1.0),
        MaTranDeThi(ma_mon_hoc="DSA", tieu_de="Đề", tong_so_cau=1, tong_diem=0.004),
        MaTranDeThi(ma_mon_hoc="DSA", tieu_de="Đề", tong_so_cau=5, tong_diem=10.125),
        MaTranDeThi(
            ma_mon_hoc="DSA", tieu_de="Đề", tong_so_cau=4, phan_bo_bloom={1: 0, 2: 0}
        ),
        MaTranDeThi(
            ma_mon_hoc="DSA",
            tieu_de="Đề",
            tong_so_cau=4,
            so_cau_loai={"MCQ": 0, "ESSAY": 0},
        ),
        MaTranDeThi(
            ma_mon_hoc="DSA",
            tieu_de="Đề",
            tong_so_cau=4,
            rang_buoc_clo={"clo 1": (1, 2), "CLO1": (0, 1)},
        ),
    ],
)
def test_kiem_tra_ma_tran_chan_diem_nho_dict_0_va_clo_trung(
    ma_tran_sai: MaTranDeThi,
) -> None:
    with pytest.raises(ValueError):
        kiem_tra_ma_tran(ma_tran_sai)


def test_kiem_tra_ma_tran_tu_suy_loai_cau_va_cho_phep_bloom_rong() -> None:
    mt = kiem_tra_ma_tran(
        MaTranDeThi(
            ma_mon_hoc="DSA",
            tieu_de="Đề",
            tong_so_cau=4,
            phan_bo_bloom={},
            so_cau_loai={"MCQ": 4},
            loai_cau=None,
        )
    )
    assert mt.loai_cau == "MCQ"
    assert mt.phan_bo_bloom == {}


def test_phan_bo_diem_chan_cau_0_diem() -> None:
    with pytest.raises(ValueError):
        phan_bo_diem(150, 1.0)
    with pytest.raises(ValueError):
        phan_bo_diem(1, 0.004)


@pytest.mark.parametrize(
    "phuong_an_co_dinh",
    [
        "Cả A, B và C",
        "A và B đều đúng",
        "A, B đều sai",
        "Cả 2 phương án trên",
        "Cả hai ý trên",
        "Các ý trên",
        "Các câu trên",
        "Tất cả đúng",
        "Tất cả sai",
        "Không câu nào đúng",
        "All of the above",
        "None of the above",
        "Both A and B",
    ],
)
def test_co_the_dao_lua_chon_chan_mau_co_dinh_mo_rong(phuong_an_co_dinh: str) -> None:
    assert not co_the_dao_lua_chon(
        {"A": "X", "B": "Y", "C": "Z", "D": phuong_an_co_dinh}
    )


@pytest.mark.parametrize(
    "phuong_an_dsa",
    [
        "Nút A và B kề nhau",
        "Đỉnh A, B có cạnh nối trực tiếp",
    ],
)
def test_co_the_dao_lua_chon_khong_khoa_oan_dsa(phuong_an_dsa: str) -> None:
    assert co_the_dao_lua_chon({"A": phuong_an_dsa, "B": "X", "C": "Y", "D": "Z"})


def test_sinh_cac_ma_de_tranh_trung_dap_an_khong_chuan_va_ma_chu() -> None:
    c1 = CauHoiTrongDe(
        1, 1, "DSA-0001", 1, 1, "Ch1", 1, "NB", "CLO1", "ESSAY", "Q1", {}, "HD1", 5.0
    )
    c2 = CauHoiTrongDe(
        2, 2, "DSA-0002", 1, 1, "Ch1", 2, "TH", "CLO1", "ESSAY", "Q2", {}, "HD2", 5.0
    )
    for seed in range(1, 11):
        ds = sinh_cac_ma_de([c1, c2], so_ma_de=2, khoa_ngau_nhien=seed)
        thu_tu_1 = [c.ma_cau_hoi for c in ds[0].cac_cau]
        thu_tu_2 = [c.ma_cau_hoi for c in ds[1].cac_cau]
        assert thu_tu_1 != thu_tu_2

    ds4 = sinh_cac_ma_de([c1, c2], so_ma_de=4, khoa_ngau_nhien=2026)
    assert len(ds4) == 4

    mcq_cham = CauHoiTrongDe(
        1,
        10,
        "DSA-0010",
        1,
        1,
        "Ch1",
        1,
        "NB",
        "CLO1",
        "MCQ",
        "Stack theo cơ chế nào?",
        {"A": "FIFO", "B": "LIFO", "C": "LRU", "D": "RR"},
        "B.",
        5.0,
    )
    mcq_loi = CauHoiTrongDe(
        2,
        11,
        "DSA-0011",
        1,
        1,
        "Ch1",
        1,
        "NB",
        "CLO1",
        "MCQ",
        "Câu có đáp án lỗi",
        {"A": "Mot", "B": "Hai", "C": "Ba", "D": "Bon"},
        "KHONG_HOP_LE",
        5.0,
    )
    kq_mcq = sinh_cac_ma_de([mcq_cham, mcq_loi], so_ma_de=1, khoa_ngau_nhien=99)[0]
    theo_id = {c.ma_cau_hoi: c for c in kq_mcq.cac_cau}
    assert theo_id[10].dap_an_dung in {"A", "B", "C", "D"}
    assert theo_id[10].lua_chon[theo_id[10].dap_an_dung] == "LIFO"
    assert theo_id[11].lua_chon == {"A": "Mot", "B": "Hai", "C": "Ba", "D": "Bon"}

    de_6 = [
        CauHoiTrongDe(
            i, i, f"DSA-{i:04d}", 1, 1, "Ch1", 1, "NB", "CLO1", "ESSAY", f"Q{i}", {}, f"A{i}", 1.0
        )
        for i in range(1, 7)
    ]
    ma_chu = sinh_cac_ma_de(de_6, khoa_ngau_nhien="DSA_01", danh_sach_ma_de=["A1", "A2"])
    assert [m.ma_de for m in ma_chu] == ["A1", "A2"]
    assert [c.ma_cau_hoi for c in ma_chu[0].cac_cau] != [
        c.ma_cau_hoi for c in ma_chu[1].cac_cau
    ]


# ---------- 5. Hồi quy Đợt 2: Lát cắt 3 (solver.py) ----------


def test_solver_ma_tran_vo_nghiem_giao_chuong_clo_tra_none() -> None:
    from core.exam_generation.solver import giai_chon_cau

    uv = [
        {
            "ma_cau_hoi": 1,
            "ma_chuong": 1,
            "ma_muc_do": 1,
            "clo": "CLO2",
            "loai_cau": "MCQ",
            "noi_dung": "Q1",
            "dap_an": {},
        },
        {
            "ma_cau_hoi": 2,
            "ma_chuong": 2,
            "ma_muc_do": 1,
            "clo": "CLO1",
            "loai_cau": "MCQ",
            "noi_dung": "Q2",
            "dap_an": {},
        },
    ]
    mt = kiem_tra_ma_tran(
        MaTranDeThi(
            ma_mon_hoc="DSA",
            tieu_de="Đề giao vô nghiệm",
            tong_so_cau=1,
            rang_buoc_chuong={1: (1, 1)},
            rang_buoc_clo={"CLO1": (1, 1)},
        )
    )
    assert giai_chon_cau(uv, {}, mt, seed=42) is None


def test_solver_giao_bloom_chuong_clo_cuoi_slot_khong_vi_pham() -> None:
    from core.exam_generation.solver import giai_chon_cau

    uv_vo_nghiem = [
        {"ma_cau_hoi": 1, "ma_chuong": 1, "ma_muc_do": 1, "clo": "CLO2", "loai_cau": "MCQ", "noi_dung": "Q1", "dap_an": {}},
        {"ma_cau_hoi": 2, "ma_chuong": 2, "ma_muc_do": 2, "clo": "CLO2", "loai_cau": "MCQ", "noi_dung": "Q2", "dap_an": {}},
        {"ma_cau_hoi": 3, "ma_chuong": 1, "ma_muc_do": 2, "clo": "CLO1", "loai_cau": "MCQ", "noi_dung": "Q3", "dap_an": {}},
    ]
    mt = kiem_tra_ma_tran(
        MaTranDeThi(
            ma_mon_hoc="DSA",
            tieu_de="Đề giao 3 chiều",
            tong_so_cau=2,
            phan_bo_bloom={1: 1, 2: 1},
            rang_buoc_chuong={1: (1, 2), 2: (1, 2)},
            rang_buoc_clo={"CLO1": (1, 2)},
        )
    )
    assert giai_chon_cau(uv_vo_nghiem, {}, mt, seed=7) is None

    uv_co_nghiem = [
        *uv_vo_nghiem,
        {"ma_cau_hoi": 4, "ma_chuong": 1, "ma_muc_do": 1, "clo": "CLO1", "loai_cau": "MCQ", "noi_dung": "Q4", "dap_an": {}},
    ]
    kq = giai_chon_cau(uv_co_nghiem, {}, mt, seed=7)
    assert kq is not None
    assert {c["ma_cau_hoi"] for c in kq} == {2, 4}


def test_solver_cat_tia_tran_chuong_nhanh_va_khong_cat_oan_ngoai() -> None:
    import time

    from core.exam_generation.solver import giai_chon_cau

    uv_clique = [
        {
            "ma_cau_hoi": i,
            "ma_chuong": 1 if i <= 40 else 2,
            "ma_muc_do": 1,
            "clo": "CLO1",
            "loai_cau": "MCQ",
            "noi_dung": f"Q{i}",
            "dap_an": {},
        }
        for i in range(1, 81)
    ]
    xd_clique = {i: set(range(1, 41)) - {i} for i in range(1, 41)}
    mt_clique = kiem_tra_ma_tran(
        MaTranDeThi(
            ma_mon_hoc="DSA",
            tieu_de="Test cắt tỉa trần",
            tong_so_cau=10,
            rang_buoc_chuong={1: (1, 5), 2: (0, 5)},
        )
    )
    t0 = time.monotonic()
    kq_clique = giai_chon_cau(uv_clique, xd_clique, mt_clique, seed=1)
    thoi_gian = time.monotonic() - t0
    assert kq_clique is None
    assert thoi_gian < 0.5

    # Phần 'ngoai' (Chương 3 & CLO2 không nằm trong rang_buoc_*) KHÔNG được bị cắt oan
    uv_ngoai = [
        {"ma_cau_hoi": 1, "ma_chuong": 1, "ma_muc_do": 1, "clo": "CLO1", "loai_cau": "MCQ", "noi_dung": "Q1", "dap_an": {}},
        {"ma_cau_hoi": 2, "ma_chuong": 1, "ma_muc_do": 1, "clo": "CLO1", "loai_cau": "MCQ", "noi_dung": "Q2", "dap_an": {}},
        {"ma_cau_hoi": 3, "ma_chuong": 3, "ma_muc_do": 1, "clo": "CLO2", "loai_cau": "MCQ", "noi_dung": "Q3", "dap_an": {}},
        {"ma_cau_hoi": 4, "ma_chuong": 3, "ma_muc_do": 1, "clo": "CLO2", "loai_cau": "MCQ", "noi_dung": "Q4", "dap_an": {}},
        {"ma_cau_hoi": 5, "ma_chuong": 3, "ma_muc_do": 1, "clo": "CLO2", "loai_cau": "MCQ", "noi_dung": "Q5", "dap_an": {}},
    ]
    mt_ngoai = kiem_tra_ma_tran(
        MaTranDeThi(
            ma_mon_hoc="DSA",
            tieu_de="Test phần ngoài",
            tong_so_cau=4,
            rang_buoc_chuong={1: (0, 1)},
            rang_buoc_clo={"CLO1": (0, 1)},
        )
    )
    kq_ngoai = giai_chon_cau(uv_ngoai, {}, mt_ngoai, seed=1)
    assert kq_ngoai is not None and len(kq_ngoai) == 4


def test_solver_ton_trong_timeout_va_giu_chu_ky_cu() -> None:
    from core.exam_generation.solver import giai_chon_cau

    uv = _tao_ung_vien(12)
    mt = kiem_tra_ma_tran(
        MaTranDeThi(ma_mon_hoc="DSA", tieu_de="Timeout", tong_so_cau=4)
    )
    # timeout_giay <= 0 hoặc hết giờ tức thời đều trả None an toàn
    assert giai_chon_cau(uv, {}, mt, seed=1, timeout_giay=0.0) is None
    # Chữ ký 4 tham số cũ vẫn hoạt động
    kq_cu = giai_chon_cau(uv, {}, mt, 1)
    assert kq_cu is not None and len(kq_cu) == 4


# ---------- 6. Hồi quy Đợt 2: Lát cắt 4 (db.py & question_gen.py) ----------


def test_db_exam_candidates_va_conflict_loc_vector_va_ten_model(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from collections.abc import Iterator
    from contextlib import contextmanager

    from core import db

    calls: list[tuple[str, Any]] = []

    class _FakeCursor:
        def execute(self, sql: str, params: Any = None) -> None:
            calls.append((sql, params))

        def fetchall(self) -> list[Any]:
            return []

        def fetchone(self) -> Any:
            return None

    @contextmanager
    def _fake_ctx() -> Iterator[_FakeCursor]:
        yield _FakeCursor()

    monkeypatch.setattr(db, "_db_cursor", _fake_ctx)

    assert db.get_exam_candidates(" dsa ") == []
    assert "ch.vector_noi_dung IS NOT NULL" in calls[-1][0]

    assert db.get_conflict_pairs([1, 2], 0.7) == []
    assert "a.ten_model IS NOT DISTINCT FROM b.ten_model" in calls[-1][0]

    assert db.get_max_pair_similarity([1, 2]) is None
    assert "a.ten_model IS NOT DISTINCT FROM b.ten_model" in calls[-1][0]


def test_sinh_de_loc_ung_vien_tinh_truoc_precheck_va_xung_dot() -> None:
    uv_hon_hop = [
        {
            "ma_cau_hoi": i,
            "ma_mon_hoc": "DSA",
            "ma_chuong": 1,
            "thu_tu_chuong": 1,
            "ten_chuong": "Chương 1",
            "ma_muc_do": 2 if i <= 5 else 1,
            "ten_muc_do": "Mức",
            "clo": "CLO1",
            "loai_cau": "MCQ" if i <= 5 else "ESSAY",
            "noi_dung": f"Câu {i}",
            "dap_an": {"loai_cau": "MCQ" if i <= 5 else "ESSAY", "clo": "CLO1"},
            "so_lan_da_dung": 0,
        }
        for i in range(1, 11)
    ]
    ghi_loai: list[str | None] = []
    da_goi_xung_dot = False

    def _lay_uv(_mon: str, *, loai_cau: str | None = None, **_k: Any) -> list[dict[str, Any]]:
        ghi_loai.append(loai_cau)
        return uv_hon_hop

    def _lay_xd(_ids: list[int], _thr: float) -> list[tuple[int, int, float]]:
        nonlocal da_goi_xung_dot
        da_goi_xung_dot = True
        return []

    mt = MaTranDeThi(
        ma_mon_hoc="DSA",
        tieu_de="Đề lọc tĩnh",
        tong_so_cau=5,
        phan_bo_bloom={1: 5},
        so_cau_loai={"MCQ": 5},
        loai_cau=None,
    )
    kq = sinh_de_tu_dong(
        mt,
        phu_thuoc=PhuThuocSinhDe(lay_ung_vien=_lay_uv, lay_cap_xung_dot=_lay_xd),
    )
    assert ghi_loai == ["MCQ"]
    assert kq.kha_thi is False
    assert kq.so_ung_vien_hop_le == 0
    assert da_goi_xung_dot is False

    # Chương bị cấm (hi=0) phải bị lọc trước khi truyền ID sang lay_cap_xung_dot
    ids_xung_dot: list[int] = []
    uv_12 = _tao_ung_vien(12)
    mt_cam_ch2 = MaTranDeThi(
        ma_mon_hoc="DSA",
        tieu_de="Cấm chương 2",
        tong_so_cau=4,
        rang_buoc_chuong={2: (0, 0)},
        seed=5,
    )
    kq2 = sinh_de_tu_dong(
        mt_cam_ch2,
        phu_thuoc=PhuThuocSinhDe(
            lay_ung_vien=lambda *_a, **_k: uv_12,
            lay_cap_xung_dot=lambda ids, _thr: (ids_xung_dot.extend(ids), [])[1],
        ),
    )
    assert kq2.kha_thi is True
    ch2_ids = {u["ma_cau_hoi"] for u in uv_12 if u["ma_chuong"] == 2}
    assert set(ids_xung_dot).isdisjoint(ch2_ids)


# ---------- 7. Hồi quy Đợt 2: Lát cắt 5 (exam_export.py) ----------


def test_xuat_docx_loc_ky_tu_dieu_khien_xml() -> None:
    cac_cau = [
        {
            "thu_tu": 1,
            "loai_cau": "MCQ",
            "noi_dung": "Dòng 1\x0bDòng 2\x00\x07\ufffe\uffff",
            "lua_chon": {"A": "A\x0c1", "B": "B\x0b2", "C": "C\x01\x7f", "D": "D"},
            "dap_an_dung": "A",
            "diem": 5.0,
        },
        {
            "thu_tu": 2,
            "loai_cau": "ESSAY",
            "noi_dung": "Trình bày\x0bngăn xếp",
            "dap_an_dung": "Ý 1\x0bÝ 2\x0cÝ 3\x00",
            "diem": 5.0,
        },
    ]
    raw_de = exam_export.xuat_de_thi_docx(
        cac_cau,
        tieu_de="Đề\x0bkiểm tra\x07",
        ma_mon_hoc="DSA",
        ten_mon_hoc="CTDL\x0cGT",
        ten_truong="TRƯỜNG\x00UNETI",
        ten_khoa="KHOA\x0bCNTT",
    )
    text_de = "\n".join(p.text for p in Document(io.BytesIO(raw_de)).paragraphs)
    assert "Dòng 1\nDòng 2" in text_de

    raw_da = exam_export.xuat_dap_an_docx(
        cac_cau,
        tieu_de="Đề\x0bkiểm tra",
        ma_mon_hoc="DSA",
    )
    text_da = "\n".join(p.text for p in Document(io.BytesIO(raw_da)).paragraphs)
    assert "Ý 1\nÝ 2\nÝ 3" in text_da


def test_xuat_docx_danh_so_tuan_tu_khi_tron_mcq_essay() -> None:
    cac_cau_tron = [
        {
            "thu_tu": 1,
            "loai_cau": "ESSAY",
            "noi_dung": "Câu tự luận gốc số 1",
            "dap_an_dung": "Hướng dẫn tự luận",
            "diem": 5.0,
        },
        {
            "thu_tu": 2,
            "loai_cau": "MCQ",
            "noi_dung": "Câu trắc nghiệm gốc số 2",
            "lua_chon": {"A": "1", "B": "2", "C": "3", "D": "4"},
            "dap_an_dung": "B",
            "diem": 5.0,
        },
    ]
    raw_de = exam_export.xuat_de_thi_docx(cac_cau_tron, tieu_de="Đề trộn", ma_mon_hoc="DSA")
    text_de = "\n".join(p.text for p in Document(io.BytesIO(raw_de)).paragraphs)
    assert "Câu 1 (5 điểm): Câu trắc nghiệm gốc số 2" in text_de
    assert "Câu 2 (5 điểm): Câu tự luận gốc số 1" in text_de

    raw_da = exam_export.xuat_dap_an_docx(cac_cau_tron, tieu_de="Đề trộn", ma_mon_hoc="DSA")
    doc_da = Document(io.BytesIO(raw_da))
    # Bảng 0: tiêu đề UNETI, Bảng 1: bảng đáp án MCQ ngang 2 hàng
    bang_mcq = doc_da.tables[1]
    assert len(bang_mcq.rows) == 2 and len(bang_mcq.columns) == 2
    assert [c.text.strip() for c in bang_mcq.rows[0].cells] == ["Câu", "1"]
    assert [c.text.strip() for c in bang_mcq.rows[1].cells] == ["Đáp án", "B"]
    text_da = "\n".join(p.text for p in doc_da.paragraphs)
    assert "Câu 2 (5 điểm): Hướng dẫn tự luận" in text_da


def test_xuat_zip_ma_de_rong_va_trung_ten_entry() -> None:
    cau_mau = [
        {
            "thu_tu": 1,
            "loai_cau": "ESSAY",
            "noi_dung": "Nội dung mẫu",
            "dap_an_dung": "Đáp án mẫu",
            "diem": 10.0,
        }
    ]
    cac_ma = [
        {"ma_de": "   ", "cac_cau": cau_mau},
        {"ma_de": "101/A", "cac_cau": cau_mau},
        {"ma_de": "101_A", "cac_cau": cau_mau},
    ]
    raw_zip = exam_export.xuat_bo_de_zip(cac_ma, tieu_de="Đề ZIP", ma_mon_hoc="DSA")
    with zipfile.ZipFile(io.BytesIO(raw_zip)) as zf:
        ten_file = zf.namelist()
    assert len(ten_file) == 6
    assert len(set(ten_file)) == 6
    assert "DSA_De_101.docx" in ten_file


# ---------- 8. Hồi quy Đợt 2: Lát cắt 6 (schemas.py, db.save_exam, routes_m3.py) ----------


def test_schemas_luu_de_cam_dau_gach_cheo_va_gioi_han_thu_tu() -> None:
    from pydantic import ValidationError

    from api.schemas import ChiTietCauDePayload

    for ma_sai in ("HK1/2026", ".", ".."):
        with pytest.raises(ValidationError):
            LuuDeThiRequest.model_validate(
                {
                    "ma_de_thi": ma_sai,
                    "ma_mon_hoc": "DSA",
                    "tieu_de": "Đề 1",
                    "chi_tiet": [{"ma_cau_hoi": 1, "thu_tu": 1, "diem": 10.0}],
                }
            )

    rong = LuuDeThiRequest.model_validate(
        {
            "ma_de_thi": "   ",
            "ma_mon_hoc": "DSA",
            "tieu_de": "Đề 1",
            "chi_tiet": [{"ma_cau_hoi": 1, "thu_tu": 1, "diem": 10.0}],
        }
    )
    assert rong.ma_de_thi is None

    hop_le = LuuDeThiRequest.model_validate(
        {
            "ma_de_thi": "  DE-01.2026  ",
            "ma_mon_hoc": "DSA",
            "tieu_de": "Đề 1",
            "chi_tiet": [{"ma_cau_hoi": 1, "thu_tu": 1, "diem": 10.0}],
        }
    )
    assert hop_le.ma_de_thi == "DE-01.2026"

    with pytest.raises(ValidationError):
        ChiTietCauDePayload(ma_cau_hoi=1, thu_tu=201, diem=5.0)


def test_db_save_exam_chan_trung_va_cau_khac_mon(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from collections.abc import Iterator
    from contextlib import contextmanager

    from core import db

    calls: list[tuple[str, Any]] = []
    fetchone_vals: list[Any] = []

    class _FakeCursor:
        def execute(self, sql: str, params: Any = None) -> None:
            calls.append((sql, params))

        def executemany(self, sql: str, params: Any = None) -> None:
            calls.append((sql, params))

        def fetchone(self) -> Any:
            return fetchone_vals.pop(0) if fetchone_vals else None

    @contextmanager
    def _fake_ctx() -> Iterator[_FakeCursor]:
        yield _FakeCursor()

    monkeypatch.setattr(db, "_db_cursor", _fake_ctx)

    with pytest.raises(ValueError, match="ma_cau_hoi"):
        db.save_exam(
            "DE_1",
            "dsa",
            "Đề 1",
            60,
            [
                {"ma_cau_hoi": 5, "thu_tu": 1, "diem": 5.0},
                {"ma_cau_hoi": 5, "thu_tu": 2, "diem": 5.0},
            ],
        )
    assert calls == []

    with pytest.raises(ValueError, match="thu_tu"):
        db.save_exam(
            "DE_1",
            "dsa",
            "Đề 1",
            60,
            [
                {"ma_cau_hoi": 5, "thu_tu": 1, "diem": 5.0},
                {"ma_cau_hoi": 6, "thu_tu": 1, "diem": 5.0},
            ],
        )
    assert calls == []

    fetchone_vals.extend([(1,), (1,)])
    with pytest.raises(ValueError, match="DSA"):
        db.save_exam(
            "DE_1",
            " dsa ",
            "Đề 1",
            60,
            [
                {"ma_cau_hoi": 5, "thu_tu": 1, "diem": 5.0},
                {"ma_cau_hoi": 6, "thu_tu": 2, "diem": 5.0},
            ],
        )
    assert len(calls) == 2
    assert calls[0][1] == ("DSA",)
    assert calls[1][1] == ([5, 6], "DSA")
    assert all("INSERT INTO de_thi" not in sql for sql, _ in calls)


def test_routes_m3_xuat_ma_de_chu_khac_nhau_va_bat_loi(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import psycopg2

    mau_db: dict[str, Any] = {
        "ma_de_thi": "DSA_20261216_01",
        "ma_mon_hoc": "DSA",
        "ten_mon_hoc": "CTDL & GT",
        "tieu_de": "Đề giữa kỳ",
        "thoi_gian_lam_bai": 60,
        "tong_so_cau": 6,
        "cac_cau": _tao_ung_vien(6),
    }
    monkeypatch.setattr(routes_m3.db, "get_exam_detail", lambda _: mau_db)

    res_a1 = routes_m3.xuat_de_da_luu("DSA_20261216_01", loai="de", ma_de="A1")
    res_a2 = routes_m3.xuat_de_da_luu("DSA_20261216_01", loai="de", ma_de="A2")
    txt_a1 = "\n".join(p.text for p in Document(io.BytesIO(res_a1.body)).paragraphs)
    txt_a2 = "\n".join(p.text for p in Document(io.BytesIO(res_a2.body)).paragraphs)
    assert txt_a1 != txt_a2

    class _FakeDiag:
        def __init__(self, constraint_name: str | None) -> None:
            self.constraint_name = constraint_name

    class _FakeIntegrity(psycopg2.IntegrityError):
        def __init__(self, code: str, constraint_name: str | None) -> None:
            super().__init__("fake")
            self._code = code
            self._diag = _FakeDiag(constraint_name)

        @property
        def pgcode(self) -> str:
            return self._code

        @property
        def diag(self) -> Any:
            return self._diag

    luu_req = LuuDeThiRequest.model_validate(
        {
            "ma_de_thi": "DSA_01",
            "ma_mon_hoc": "DSA",
            "tieu_de": "Đề 1",
            "chi_tiet": [{"ma_cau_hoi": 1, "thu_tu": 1, "diem": 10.0}],
        }
    )

    def _raise_de_thi_dup(*_a: Any) -> Any:
        raise _FakeIntegrity("23505", "de_thi_pkey")

    monkeypatch.setattr(routes_m3.db, "save_exam", _raise_de_thi_dup)
    with pytest.raises(HTTPException) as exc_409:
        routes_m3.luu_de_thi(luu_req)
    assert exc_409.value.status_code == 409

    def _raise_chi_tiet_dup(*_a: Any) -> Any:
        raise _FakeIntegrity("23505", "chi_tiet_de_thi_pkey")

    monkeypatch.setattr(routes_m3.db, "save_exam", _raise_chi_tiet_dup)
    with pytest.raises(HTTPException) as exc_400_ct:
        routes_m3.luu_de_thi(luu_req)
    assert exc_400_ct.value.status_code == 400

    def _raise_data_err(*_a: Any) -> Any:
        raise psycopg2.DataError("integer out of range")

    monkeypatch.setattr(routes_m3.db, "save_exam", _raise_data_err)
    with pytest.raises(HTTPException) as exc_400_data:
        routes_m3.luu_de_thi(luu_req)
    assert exc_400_data.value.status_code == 400

    # xuat_de_da_luu phải bắt ValueError -> 400 thay vì 500
    monkeypatch.setattr(
        routes_m3.exam_export,
        "xuat_de_thi_docx",
        lambda *_a, **_k: (_ for _ in ()).throw(ValueError("lỗi xuất")),
    )
    with pytest.raises(HTTPException) as exc_xuat_400:
        routes_m3.xuat_de_da_luu("DSA_20261216_01", loai="de")
    assert exc_xuat_400.value.status_code == 400

    # _tao_ma_de_mac_dinh có hậu tố 4 hex, độ dài <= 30 và không đụng trong cùng 1 giây
    ma1 = routes_m3._tao_ma_de_mac_dinh("DSA_LONG_SUBJECT")
    ma2 = routes_m3._tao_ma_de_mac_dinh("DSA_LONG_SUBJECT")
    assert len(ma1) <= 30 and len(ma2) <= 30
    assert ma1 != ma2
    assert len(ma1.rsplit("_", 1)[-1]) == 4


def _tao_y_con(
    ma_cau: int,
    ma_cha: int,
    thu_tu_y: int,
    *,
    loai_cau: str = "ESSAY",
    loai_nhom: str = "GROUP_ESSAY",
    noi_dung_cha: str = "Đề dẫn chung",
    chuong: int = 1,
    bloom: int = 1,
    clo: str = "CLO1",
    so_lan_da_dung: int = 0,
    trong_so: float | None = None,
    lua_chon: dict[str, str] | None = None,
    dap_an_dung: str = "",
) -> dict[str, Any]:
    dap_an: dict[str, Any] = {
        "loai_cau": loai_cau,
        "clo": clo,
        "dap_an_dung": dap_an_dung or ("B" if loai_cau == "MCQ" else f"HD {ma_cau}"),
    }
    if loai_cau == "MCQ":
        dap_an["lua_chon"] = lua_chon or {
            "A": f"A{ma_cau}",
            "B": f"B{ma_cau}",
            "C": f"C{ma_cau}",
            "D": f"D{ma_cau}",
        }
    if trong_so is not None:
        dap_an["trong_so"] = trong_so
    return {
        "ma_cau_hoi": ma_cau,
        "ma_mon_hoc": "DSA",
        "ma_chuong": chuong,
        "thu_tu_chuong": chuong,
        "ten_chuong": f"Chương {chuong}",
        "ma_muc_do": bloom,
        "ten_muc_do": f"Mức {bloom}",
        "clo": clo,
        "loai_cau": loai_cau,
        "noi_dung": f"Ý con {thu_tu_y} của nhóm {ma_cha}",
        "dap_an": dap_an,
        "so_lan_da_dung": so_lan_da_dung,
        "ma_cau_cha": ma_cha,
        "thu_tu_y": thu_tu_y,
        "noi_dung_cha": noi_dung_cha,
        "loai_nhom": loai_nhom,
    }


def test_gom_thanh_khoi_va_thong_ke_vector_dong_gop() -> None:
    from core.exam_generation.models import ExamUnit, gom_thanh_khoi

    ds = [
        _tao_ung_vien(1)[0],
        # Cố tình đảo thứ tự 3 trước 1 để kiểm tra sắp xếp theo thu_tu_y
        _tao_y_con(103, 100, 3, chuong=2, bloom=3, clo="CLO2", so_lan_da_dung=4),
        _tao_y_con(101, 100, 1, chuong=1, bloom=1, clo="CLO1", so_lan_da_dung=1),
        _tao_y_con(102, 100, 2, chuong=2, bloom=2, clo="CLO2", so_lan_da_dung=2),
    ]
    khoi = gom_thanh_khoi(ds)
    assert len(khoi) == 2
    assert all(isinstance(k, ExamUnit) for k in khoi)

    don = next(k for k in khoi if not k.la_nhom)
    assert don.so_y == 1 and don.ma_cau_cha is None

    nhom = next(k for k in khoi if k.la_nhom)
    assert nhom.ma_cau_cha == 100
    assert nhom.loai_nhom == "GROUP_ESSAY"
    assert nhom.so_y == 3
    assert [c["ma_cau_hoi"] for c in nhom.cac_cau] == [101, 102, 103]
    assert nhom.dem_bloom == {1: 1, 2: 1, 3: 1}
    assert nhom.dem_chuong == {1: 1, 2: 2}
    assert nhom.dem_clo == {"CLO1": 1, "CLO2": 2}
    assert nhom.dem_loai == {"ESSAY": 3}
    assert nhom.so_lan_da_dung_max == 4


def test_solver_khoi_nguyen_tu_da_chuong_bloom_clo_va_cat_tia_hi() -> None:
    # Khối A (3 ý): Ch1/B1/CLO1, Ch2/B2/CLO2, Ch2/B3/CLO2
    # Khối B (2 ý): cả 2 đều Ch2 -> nếu chọn kèm Khối A sẽ vượt trần Ch2 hi=2
    # Câu đơn 50: Ch1/B2/CLO2 -> ghép với Khối A cho đúng 4 ý!
    ung_vien = [
        _tao_y_con(101, 100, 1, chuong=1, bloom=1, clo="CLO1"),
        _tao_y_con(102, 100, 2, chuong=2, bloom=2, clo="CLO2"),
        _tao_y_con(103, 100, 3, chuong=2, bloom=3, clo="CLO2"),
        _tao_y_con(201, 200, 1, chuong=2, bloom=2, clo="CLO2"),
        _tao_y_con(202, 200, 2, chuong=2, bloom=2, clo="CLO2"),
        {
            "ma_cau_hoi": 50,
            "ma_mon_hoc": "DSA",
            "ma_chuong": 1,
            "thu_tu_chuong": 1,
            "ten_chuong": "Chương 1",
            "ma_muc_do": 2,
            "ten_muc_do": "Mức 2",
            "clo": "CLO2",
            "loai_cau": "ESSAY",
            "noi_dung": "Câu đơn bổ sung",
            "dap_an": {"loai_cau": "ESSAY", "clo": "CLO2", "dap_an_dung": "HD"},
            "so_lan_da_dung": 0,
        },
    ]
    pt = PhuThuocSinhDe(
        lay_ung_vien=lambda *_a, **_k: ung_vien,
        lay_cap_xung_dot=lambda *_a, **_k: [],
    )
    ma_tran = MaTranDeThi(
        ma_mon_hoc="DSA",
        tieu_de="Đề kiểm tra khối",
        tong_so_cau=4,
        phan_bo_bloom={1: 1, 2: 2, 3: 1},
        rang_buoc_chuong={1: (1, 2), 2: (1, 2)},
        rang_buoc_clo={"CLO1": (1, 2), "CLO2": (2, 3)},
        seed=42,
    )
    kq = sinh_de_tu_dong(ma_tran, phu_thuoc=pt)
    assert kq.kha_thi is True
    assert kq.tong_so_cau == 4
    ids = {c.ma_cau_hoi for c in kq.de_goc}
    assert ids == {101, 102, 103, 50}

    # Bất khả thi khi kho chỉ có khối 3 ý mà ma trận yêu cầu 2 ý
    kho_chi_3 = ung_vien[:3]
    pt_3 = PhuThuocSinhDe(
        lay_ung_vien=lambda *_a, **_k: kho_chi_3,
        lay_cap_xung_dot=lambda *_a, **_k: [],
    )
    kq_fail = sinh_de_tu_dong(
        MaTranDeThi(ma_mon_hoc="DSA", tieu_de="Đề 2 câu", tong_so_cau=2, seed=1),
        phu_thuoc=pt_3,
    )
    assert kq_fail.kha_thi is False


def test_solver_xung_dot_cap_khoi_va_bo_qua_xung_dot_noi_bo_cung_khoi() -> None:
    ung_vien = [
        _tao_y_con(101, 100, 1, chuong=1, bloom=1, clo="CLO1", so_lan_da_dung=0),
        _tao_y_con(102, 100, 2, chuong=1, bloom=2, clo="CLO1", so_lan_da_dung=0),
        _tao_y_con(201, 200, 1, chuong=2, bloom=1, clo="CLO2", so_lan_da_dung=0),
        _tao_y_con(202, 200, 2, chuong=2, bloom=2, clo="CLO2", so_lan_da_dung=0),
        _tao_y_con(301, 300, 1, chuong=3, bloom=1, clo="CLO3", so_lan_da_dung=5),
        _tao_y_con(302, 300, 2, chuong=3, bloom=2, clo="CLO3", so_lan_da_dung=5),
    ]
    # (101, 102) cùng khối 100 -> KHÔNG được tính xung đột
    # (102, 201) khác khối -> Khối 100 xung đột Khối 200 -> buộc ghép 100 + 300 (hoặc 200 + 300)
    xung_dot = [
        (101, 102, 0.88),
        (102, 201, 0.85),
    ]
    pt = PhuThuocSinhDe(
        lay_ung_vien=lambda *_a, **_k: ung_vien,
        lay_cap_xung_dot=lambda *_a, **_k: xung_dot,
    )
    kq = sinh_de_tu_dong(
        MaTranDeThi(ma_mon_hoc="DSA", tieu_de="Đề tránh trùng khối", tong_so_cau=4, seed=7),
        phu_thuoc=pt,
    )
    assert kq.kha_thi is True
    ids = {c.ma_cau_hoi for c in kq.de_goc}
    assert len(ids) == 4
    # Không được chọn đồng thời cả Khối 100 và Khối 200
    assert not ({101, 102}.issubset(ids) and {201, 202}.issubset(ids))
    # Phải giữ nguyên khối (chọn là chọn đủ cả 2 ý)
    for cap in ({101, 102}, {201, 202}, {301, 302}):
        giao = ids & cap
        assert len(giao) in (0, 2)


def test_phan_bo_diem_theo_trong_so_luon_khop_chinh_xac_10() -> None:
    from core.exam_generation.variants import (
        chuyen_sang_cau_trong_de,
        phan_bo_diem_theo_trong_so,
    )

    for ds_ts in (
        [1.5, 1.0, 0.5],
        [1.0, 1.0, 1.0],
        [1.0] * 7,
        [0.5, 1.5, 2.0, 1.0, 0.5],
    ):
        diem = phan_bo_diem_theo_trong_so(ds_ts, 10.0)
        assert len(diem) == len(ds_ts)
        assert all(d >= 0.01 for d in diem)
        assert round(sum(diem), 2) == 10.0

    diem_15_10_05 = phan_bo_diem_theo_trong_so([1.5, 1.0, 0.5], 10.0)
    assert diem_15_10_05[0] > diem_15_10_05[1] > diem_15_10_05[2]

    ds_cau = [
        _tao_y_con(101, 100, 1, trong_so=2.0, bloom=1),
        _tao_y_con(102, 100, 2, trong_so=1.0, bloom=3),
        _tao_y_con(103, 100, 3, trong_so=1.0, bloom=2),
    ]
    de_goc = chuyen_sang_cau_trong_de(ds_cau, "DSA", 10.0)
    assert [c.ma_cau_hoi for c in de_goc] == [101, 102, 103]
    assert [c.diem for c in de_goc] == [5.0, 2.5, 2.5]
    assert round(sum(c.diem for c in de_goc), 2) == 10.0
    assert all(c.ma_cau_cha == 100 and c.loai_nhom == "GROUP_ESSAY" for c in de_goc)


def test_dao_ma_de_theo_khoi_giu_thu_tu_y_va_dao_abcd_group_mcq() -> None:
    from core.exam_generation.variants import chuyen_sang_cau_trong_de

    ds_cau = [
        _tao_ung_vien(1)[0],  # câu đơn MCQ id=1
        _tao_y_con(
            201,
            200,
            1,
            loai_cau="MCQ",
            loai_nhom="GROUP_MCQ",
            noi_dung_cha="Ngữ liệu cây BST",
            lua_chon={"A": "Nut 3", "B": "Nut 8", "C": "Nut 10", "D": "Nut 1"},
            dap_an_dung="B",
        ),
        _tao_y_con(
            202,
            200,
            2,
            loai_cau="MCQ",
            loai_nhom="GROUP_MCQ",
            noi_dung_cha="Ngữ liệu cây BST",
            lua_chon={
                "A": "Đúng với LNR",
                "B": "Đúng với NLR",
                "C": "Đúng với LRN",
                "D": "Tất cả các phương án trên",
            },
            dap_an_dung="D",
        ),
        _tao_y_con(301, 300, 1, loai_cau="ESSAY", loai_nhom="GROUP_ESSAY", noi_dung_cha="Bài tự luận lớn"),
        _tao_y_con(302, 300, 2, loai_cau="ESSAY", loai_nhom="GROUP_ESSAY", noi_dung_cha="Bài tự luận lớn"),
        _tao_y_con(303, 300, 3, loai_cau="ESSAY", loai_nhom="GROUP_ESSAY", noi_dung_cha="Bài tự luận lớn"),
        {
            "ma_cau_hoi": 9,
            "ma_mon_hoc": "DSA",
            "ma_chuong": 1,
            "thu_tu_chuong": 1,
            "ten_chuong": "Chương 1",
            "ma_muc_do": 2,
            "ten_muc_do": "Mức 2",
            "clo": "CLO2",
            "loai_cau": "ESSAY",
            "noi_dung": "Câu tự luận đơn",
            "dap_an": {"loai_cau": "ESSAY", "clo": "CLO2", "dap_an_dung": "HD đơn"},
            "so_lan_da_dung": 0,
        },
    ]

    de_goc = chuyen_sang_cau_trong_de(ds_cau, "DSA", 10.0)
    cac_ma = sinh_cac_ma_de(de_goc, so_ma_de=6, khoa_ngau_nhien=2026)
    assert len(cac_ma) == 6

    cac_lc_201: set[tuple[str, ...]] = set()
    for bien_the in cac_ma:
        ids = [c.ma_cau_hoi for c in bien_the.cac_cau]
        assert round(sum(c.diem for c in bien_the.cac_cau), 2) == 10.0
        assert [c.thu_tu for c in bien_the.cac_cau] == list(range(1, 8))
        # MCQ trước, ESSAY sau
        assert all(c.loai_cau == "MCQ" for c in bien_the.cac_cau[:3])
        assert all(c.loai_cau == "ESSAY" for c in bien_the.cac_cau[3:])
        # GROUP_MCQ (201, 202) luôn đứng liền kề đúng thứ tự
        pos_201 = ids.index(201)
        assert ids[pos_201 : pos_201 + 2] == [201, 202]
        # GROUP_ESSAY (301, 302, 303) luôn đứng liền kề cố định thứ tự a, b, c
        pos_301 = ids.index(301)
        assert ids[pos_301 : pos_301 + 3] == [301, 302, 303]

        c201 = bien_the.cac_cau[pos_201]
        assert c201.lua_chon[c201.dap_an_dung] == "Nut 8"
        assert bien_the.bang_dap_an[c201.thu_tu] == c201.dap_an_dung
        cac_lc_201.add(tuple(c201.lua_chon[k] for k in ("A", "B", "C", "D")))

        # Câu 202 có "Tất cả các phương án trên" -> khóa đảo A/B/C/D
        c202 = bien_the.cac_cau[pos_201 + 1]
        assert c202.dap_an_dung == "D"
        assert c202.lua_chon["D"] == "Tất cả các phương án trên"

    assert len(cac_lc_201) > 1


def _trich_van_ban_doc_va_bang(doc: Any) -> str:
    cac_dong = [p.text for p in doc.paragraphs]
    for bang in doc.tables:
        for hang in bang.rows:
            for o in hang.cells:
                cac_dong.extend(p.text for p in o.paragraphs)
    return "\n".join(cac_dong)


def test_xuat_word_nhom_group_mcq_va_group_essay_va_routes_m3_tu_db() -> None:
    ds_db = [
        {
            "thu_tu": 1,
            "diem": 2.0,
            "ma_cau_hoi": 1,
            "ma_chuong": 1,
            "thu_tu_chuong": 1,
            "ten_chuong": "Chương 1",
            "ma_muc_do": 1,
            "ten_muc_do": "Nhận biết",
            "clo": "CLO1",
            "loai_cau": "MCQ",
            "noi_dung": "Stack là cấu trúc gì?",
            "dap_an": {
                "loai_cau": "MCQ",
                "lua_chon": {"A": "FIFO", "B": "LIFO", "C": "Tree", "D": "Graph"},
                "dap_an_dung": "B",
            },
            "ma_cau_cha": None,
            "thu_tu_y": None,
            "noi_dung_cha": "",
            "loai_nhom": "",
        },
        {
            "thu_tu": 2,
            "diem": 1.5,
            "ma_cau_hoi": 201,
            "ma_chuong": 2,
            "thu_tu_chuong": 2,
            "ten_chuong": "Chương 2",
            "ma_muc_do": 1,
            "ten_muc_do": "Nhận biết",
            "clo": "CLO1",
            "loai_cau": "MCQ",
            "noi_dung": "Nút gốc của cây là giá trị nào?",
            "dap_an": {
                "loai_cau": "MCQ",
                "lua_chon": {"A": "3", "B": "8", "C": "10", "D": "1"},
                "dap_an_dung": "B",
            },
            "ma_cau_cha": 200,
            "thu_tu_y": 1,
            "noi_dung_cha": "Cho cây BST chèn lần lượt 8, 3, 10.",
            "loai_nhom": "GROUP_MCQ",
        },
        {
            "thu_tu": 3,
            "diem": 1.5,
            "ma_cau_hoi": 202,
            "ma_chuong": 2,
            "thu_tu_chuong": 2,
            "ten_chuong": "Chương 2",
            "ma_muc_do": 2,
            "ten_muc_do": "Thông hiểu",
            "clo": "CLO2",
            "loai_cau": "MCQ",
            "noi_dung": "Duyệt LNR cho dãy nào?",
            "dap_an": {
                "loai_cau": "MCQ",
                "lua_chon": {"A": "3,8,10", "B": "8,3,10", "C": "10,8,3", "D": "3,10,8"},
                "dap_an_dung": "A",
            },
            "ma_cau_cha": 200,
            "thu_tu_y": 2,
            "noi_dung_cha": "Cho cây BST chèn lần lượt 8, 3, 10.",
            "loai_nhom": "GROUP_MCQ",
        },
        {
            "thu_tu": 4,
            "diem": 2.5,
            "ma_cau_hoi": 301,
            "ma_chuong": 3,
            "thu_tu_chuong": 3,
            "ten_chuong": "Chương 3",
            "ma_muc_do": 3,
            "ten_muc_do": "Vận dụng",
            "clo": "CLO2",
            "loai_cau": "ESSAY",
            "noi_dung": "Mô phỏng thuật toán QuickSort.",
            "dap_an": {"loai_cau": "ESSAY", "dap_an_dung": "Chọn chốt và phân hoạch."},
            "ma_cau_cha": 300,
            "thu_tu_y": 1,
            "noi_dung_cha": "Cho mảng A = [5, 2, 9, 1]. Thực hiện các yêu cầu sau:",
            "loai_nhom": "GROUP_ESSAY",
        },
        {
            "thu_tu": 5,
            "diem": 2.5,
            "ma_cau_hoi": 302,
            "ma_chuong": 3,
            "thu_tu_chuong": 3,
            "ten_chuong": "Chương 3",
            "ma_muc_do": 4,
            "ten_muc_do": "Vận dụng cao",
            "clo": "CLO3",
            "loai_cau": "ESSAY",
            "noi_dung": "Đánh giá độ phức tạp xấu nhất.",
            "dap_an": {"loai_cau": "ESSAY", "dap_an_dung": "O(n^2) khi mảng đã có thứ tự."},
            "ma_cau_cha": 300,
            "thu_tu_y": 2,
            "noi_dung_cha": "Cho mảng A = [5, 2, 9, 1]. Thực hiện các yêu cầu sau:",
            "loai_nhom": "GROUP_ESSAY",
        },
    ]

    cac_cau = routes_m3._dung_cau_hoi_tu_db(ds_db, "DSA")
    assert cac_cau[1].ma_cau_cha == 200 and cac_cau[1].loai_nhom == "GROUP_MCQ"
    assert cac_cau[3].ma_cau_cha == 300 and cac_cau[3].loai_nhom == "GROUP_ESSAY"

    de_bytes = exam_export.xuat_de_thi_docx(cac_cau, tieu_de="Đề nhiều ý", ma_mon_hoc="DSA", ma_de="101")
    doc_de = Document(io.BytesIO(de_bytes))
    text_de = _trich_van_ban_doc_va_bang(doc_de)
    assert "Dùng ngữ liệu sau cho các câu 2–3:" in text_de
    assert "Cho cây BST chèn lần lượt 8, 3, 10." in text_de
    assert "Câu 2 (1.5 điểm):" in text_de
    assert "Câu 3 (1.5 điểm):" in text_de
    assert "Câu 4 (5 điểm): Cho mảng A = [5, 2, 9, 1]. Thực hiện các yêu cầu sau:" in text_de
    assert "a) (2.5 điểm) Mô phỏng thuật toán QuickSort." in text_de
    assert "b) (2.5 điểm) Đánh giá độ phức tạp xấu nhất." in text_de

    da_bytes = exam_export.xuat_dap_an_docx(cac_cau, tieu_de="Đề nhiều ý", ma_mon_hoc="DSA", ma_de="101")
    doc_da = Document(io.BytesIO(da_bytes))
    text_da = "\n".join(p.text for p in doc_da.paragraphs)
    # Bảng đáp án MCQ ngang 3 hàng (3 câu điểm không đều: 2; 1,5; 1,5)
    bang_mcq = doc_da.tables[1]
    assert len(bang_mcq.rows) == 3 and len(bang_mcq.columns) == 4
    assert [c.text.strip() for c in bang_mcq.rows[0].cells] == ["Câu", "1", "2", "3"]
    assert [c.text.strip() for c in bang_mcq.rows[1].cells] == ["Đáp án", "B", "B", "A"]
    assert [c.text.strip() for c in bang_mcq.rows[2].cells] == ["Điểm", "2", "1,5", "1,5"]
    # Hướng dẫn chấm tự luận khớp Câu 4 -> a), b)
    assert "Câu 4 (5 điểm):" in text_da
    assert "a) (2.5 điểm): Chọn chốt và phân hoạch." in text_da
    assert "b) (2.5 điểm): O(n^2) khi mảng đã có thứ tự." in text_da


def test_khung_tieu_de_uneti_chuan_numpages_va_ma_de() -> None:
    from docx.oxml.ns import qn

    cau_mau = [
        {
            "thu_tu": 1,
            "loai_cau": "MCQ",
            "noi_dung": "Stack hoạt động theo nguyên lý nào?",
            "lua_chon": {"A": "FIFO", "B": "LIFO", "C": "LRU", "D": "RR"},
            "dap_an_dung": "B",
            "diem": 10.0,
        }
    ]

    # 1. File đề có mã đề 101 và đầy đủ ten_mon_hoc
    raw_de = exam_export.xuat_de_thi_docx(
        cau_mau,
        tieu_de="Đề thi cuối kỳ",
        ma_mon_hoc="DSA",
        ten_mon_hoc="Cấu trúc dữ liệu và Giải thuật",
        thoi_gian_lam_bai=90,
        ma_de="101",
    )
    doc_de = Document(io.BytesIO(raw_de))
    tbl = doc_de.tables[0]
    trai = tbl.rows[0].cells[0].text
    phai = tbl.rows[0].cells[1].text
    toan_bo_p = "\n".join(p.text for p in doc_de.paragraphs)

    assert "BỘ CÔNG THƯƠNG" not in trai
    assert "BỘ CÔNG THƯƠNG" not in toan_bo_p
    assert "Học phần:" not in toan_bo_p
    assert "Không sử dụng tài liệu" not in toan_bo_p

    # Cột trái: 2 dòng tên trường -> gạch ngang -> tên khoa
    assert "TRƯỜNG ĐẠI HỌC" in trai
    assert "KINH TẾ - KỸ THUẬT CÔNG NGHIỆP" in trai
    assert "KHOA CÔNG NGHỆ THÔNG TIN" in trai
    pos_truong = trai.index("KINH TẾ - KỸ THUẬT CÔNG NGHIỆP")
    pos_gach = trai.index("──")
    pos_khoa = trai.index("KHOA CÔNG NGHỆ THÔNG TIN")
    assert pos_truong < pos_gach < pos_khoa

    # Cột phải: chuẩn UNETI
    assert "ĐỀ THI HẾT HỌC PHẦN" in phai
    assert "CẤU TRÚC DỮ LIỆU VÀ GIẢI THUẬT" in phai
    assert "Hệ đào tạo: ĐẠI HỌC" in phai
    assert "Thời gian làm bài: 90 phút, không kể thời gian phát đề" in phai
    assert "Đề thi gồm" in phai and "trang" in phai
    assert phai.rstrip().endswith("──")

    # Dòng mã đề dưới bảng tiêu đề
    assert "ĐỀ SỐ 101" in toan_bo_p

    # Kiểm tra layout bảng fixed, không viền dưới, độ rộng 2 cột hợp lý (~48%/52%)
    tbl_pr = tbl._tbl.tblPr
    layout = tbl_pr.find(qn("w:tblLayout"))
    assert layout is not None and layout.get(qn("w:type")) == "fixed"
    bottom_border = tbl_pr.find(f"{qn('w:tblBorders')}/{qn('w:bottom')}")
    assert bottom_border is not None and bottom_border.get(qn("w:val")) == "none"
    w_trai = tbl.rows[0].cells[0].width
    w_phai = tbl.rows[0].cells[1].width
    assert w_trai is not None and w_phai is not None and w_trai < w_phai

    # Kiểm tra trường OpenXML NUMPAGES (có xml:space="preserve") và updateFields=true
    xml_de = doc_de.element.xml
    assert "NUMPAGES" in xml_de
    instr_nodes = tbl.rows[0].cells[1]._tc.findall(f".//{qn('w:instrText')}")
    assert any(
        "NUMPAGES" in (n.text or "") and n.get("{http://www.w3.org/XML/1998/namespace}space") == "preserve"
        for n in instr_nodes
    )
    fld_types = [
        n.get(qn("w:fldCharType"))
        for n in tbl.rows[0].cells[1]._tc.findall(f".//{qn('w:fldChar')}")
    ]
    assert {"begin", "separate", "end"}.issubset(set(fld_types))
    upd = doc_de.settings.element.find(qn("w:updateFields"))
    assert upd is not None and upd.get(qn("w:val")) == "true"

    # 2. File đề gốc (ma_de="") -> ẩn dòng ĐỀ SỐ, fallback tên môn sang ma_mon_hoc
    raw_goc = exam_export.xuat_de_thi_docx(
        cau_mau,
        tieu_de="Đề thi thử",
        ma_mon_hoc="dsa",
        ten_mon_hoc="",
        ma_de="",
        ten_truong="Trường Đại học Bách Khoa Hà Nội",
        ten_khoa="Khoa Toán - Tin",
    )
    doc_goc = Document(io.BytesIO(raw_goc))
    assert "ĐỀ SỐ" not in "\n".join(p.text for p in doc_goc.paragraphs)
    trai_goc = doc_goc.tables[0].rows[0].cells[0].text
    phai_goc = doc_goc.tables[0].rows[0].cells[1].text
    assert "TRƯỜNG ĐẠI HỌC\nBÁCH KHOA HÀ NỘI" in trai_goc
    assert "KHOA TOÁN - TIN" in trai_goc
    assert "DSA" in phai_goc

    # 3. File đáp án: ĐÁP ÁN & HƯỚNG DẪN CHẤM + Đáp án gồm {NUMPAGES} trang + fallback tieu_de
    raw_da = exam_export.xuat_dap_an_docx(
        cau_mau,
        tieu_de="Thi kết thúc",
        ma_mon_hoc="",
        ten_mon_hoc="",
        ma_de="202",
        ten_truong="Học viện Công nghệ",
    )
    doc_da = Document(io.BytesIO(raw_da))
    trai_da = doc_da.tables[0].rows[0].cells[0].text
    phai_da = doc_da.tables[0].rows[0].cells[1].text
    assert "HỌC VIỆN CÔNG NGHỆ" in trai_da
    assert "ĐÁP ÁN & HƯỚNG DẪN CHẤM" in phai_da
    assert "THI KẾT THÚC" in phai_da
    assert "Đáp án gồm" in phai_da and "trang" in phai_da
    assert "ĐỀ SỐ 202" in "\n".join(p.text for p in doc_da.paragraphs)
    upd_da = doc_da.settings.element.find(qn("w:updateFields"))
    assert upd_da is not None and upd_da.get(qn("w:val")) == "true"


def test_variants_va_xuat_word_mcq_nhieu_y_giu_nguyen_thu_tu_nhan_dinh() -> None:
    noi_dung_type_k = (
        "Cho các nhận định sau về cây nhị phân tìm kiếm (BST):\n"
        "I. Duyệt trung tự (LNR) cho dãy tăng dần.\n"
        "II. Chiều cao xấu nhất là O(n).\n"
        "III. Tìm kiếm luôn đạt O(1).\n"
        "IV. Nút trái luôn nhỏ hơn nút gốc.\n"
        "Những nhận định nào ĐÚNG?"
    )
    cau_type_k = CauHoiTrongDe(
        thu_tu=1,
        ma_cau_hoi=501,
        ma_hien_thi="DSA-0501",
        ma_chuong=3,
        thu_tu_chuong=3,
        ten_chuong="Chương 3",
        ma_muc_do=2,
        ten_muc_do="Thông hiểu",
        clo="CLO2",
        loai_cau="MCQ",
        noi_dung=noi_dung_type_k,
        lua_chon={
            "A": "Chỉ I và II",
            "B": "I, II và IV",
            "C": "I, III và IV",
            "D": "Cả I, II, III và IV",
        },
        dap_an_dung="B",
        diem=5.0,
    )
    cau_khoa_nhan_dinh = CauHoiTrongDe(
        thu_tu=2,
        ma_cau_hoi=502,
        ma_hien_thi="DSA-0502",
        ma_chuong=3,
        thu_tu_chuong=3,
        ten_chuong="Chương 3",
        ma_muc_do=2,
        ten_muc_do="Thông hiểu",
        clo="CLO2",
        loai_cau="MCQ",
        noi_dung="Phát biểu nào sau đây đúng về hàng đợi?",
        lua_chon={
            "A": "Hoạt động theo FIFO",
            "B": "Thêm ở cuối, lấy ở đầu",
            "C": "Ứng dụng trong duyệt BFS",
            "D": "Tất cả các nhận định trên đều đúng",
        },
        dap_an_dung="D",
        diem=5.0,
    )

    assert not co_the_dao_lua_chon(cau_khoa_nhan_dinh.lua_chon)
    assert co_the_dao_lua_chon(cau_type_k.lua_chon)

    cac_ma = sinh_cac_ma_de([cau_type_k, cau_khoa_nhan_dinh], so_ma_de=5, khoa_ngau_nhien=2026)
    cac_hoan_vi_k: set[tuple[str, ...]] = set()
    for bien_the in cac_ma:
        theo_id = {c.ma_cau_hoi: c for c in bien_the.cac_cau}
        tk = theo_id[501]
        assert tk.noi_dung == noi_dung_type_k
        assert tk.lua_chon[tk.dap_an_dung] == "I, II và IV"
        cac_hoan_vi_k.add(tuple(tk.lua_chon[k] for k in ("A", "B", "C", "D")))

        kd = theo_id[502]
        assert kd.dap_an_dung == "D"
        assert kd.lua_chon["D"] == "Tất cả các nhận định trên đều đúng"
    assert len(cac_hoan_vi_k) > 1

    raw_de = exam_export.xuat_de_thi_docx(
        cac_ma[0].cac_cau, tieu_de="Đề Type K", ma_mon_hoc="DSA", ma_de="101"
    )
    text_de = "\n".join(p.text for p in Document(io.BytesIO(raw_de)).paragraphs)
    assert "I. Duyệt trung tự (LNR) cho dãy tăng dần.\nII. Chiều cao xấu nhất là O(n)." in text_de


def test_db_va_xuat_word_uneti_phan_biet_tu_luan_nhieu_y_va_tu_luan_chum() -> None:
    ds_db = [
        {
            "thu_tu": 1,
            "diem": 2.0,
            "ma_cau_hoi": 1,
            "ma_chuong": 1,
            "thu_tu_chuong": 1,
            "ten_chuong": "Chương 1",
            "ma_muc_do": 1,
            "ten_muc_do": "Nhận biết",
            "clo": "CLO1",
            "loai_cau": "MCQ",
            "noi_dung": "Stack là cấu trúc gì?",
            "dap_an": {
                "loai_cau": "MCQ",
                "lua_chon": {"A": "FIFO", "B": "LIFO", "C": "Tree", "D": "Graph"},
                "dap_an_dung": "B",
            },
            "ma_cau_cha": None,
            "thu_tu_y": None,
            "noi_dung_cha": "",
            "loai_nhom": "",
            "kieu_hien_thi": "",
        },
        # Tự luận nhiều ý (a, b): kieu_hien_thi rỗng (mặc định)
        {
            "thu_tu": 2,
            "diem": 1.5,
            "ma_cau_hoi": 301,
            "ma_chuong": 2,
            "thu_tu_chuong": 2,
            "ten_chuong": "Chương 2",
            "ma_muc_do": 2,
            "ten_muc_do": "Thông hiểu",
            "clo": "CLO2",
            "loai_cau": "ESSAY",
            "noi_dung": "Mô phỏng QuickSort.",
            "dap_an": {"loai_cau": "ESSAY", "dap_an_dung": "HD a QuickSort."},
            "ma_cau_cha": 300,
            "thu_tu_y": 1,
            "noi_dung_cha": "Cho mảng A = [5, 2, 9]. Thực hiện:",
            "loai_nhom": "GROUP_ESSAY",
            "kieu_hien_thi": "",
        },
        {
            "thu_tu": 3,
            "diem": 1.5,
            "ma_cau_hoi": 302,
            "ma_chuong": 2,
            "thu_tu_chuong": 2,
            "ten_chuong": "Chương 2",
            "ma_muc_do": 3,
            "ten_muc_do": "Vận dụng",
            "clo": "CLO2",
            "loai_cau": "ESSAY",
            "noi_dung": "Đánh giá độ phức tạp.",
            "dap_an": {"loai_cau": "ESSAY", "dap_an_dung": "HD b O(n log n)."},
            "ma_cau_cha": 300,
            "thu_tu_y": 2,
            "noi_dung_cha": "Cho mảng A = [5, 2, 9]. Thực hiện:",
            "loai_nhom": "GROUP_ESSAY",
            "kieu_hien_thi": "",
        },
        # Tự luận chùm: kieu_hien_thi == "chum"
        {
            "thu_tu": 4,
            "diem": 2.5,
            "ma_cau_hoi": 401,
            "ma_chuong": 3,
            "thu_tu_chuong": 3,
            "ten_chuong": "Chương 3",
            "ma_muc_do": 3,
            "ten_muc_do": "Vận dụng",
            "clo": "CLO3",
            "loai_cau": "ESSAY",
            "noi_dung": "Thiết kế lược đồ quan hệ chuẩn 3NF.",
            "dap_an": {"loai_cau": "ESSAY", "dap_an_dung": "HD Câu 3NF."},
            "ma_cau_cha": 400,
            "thu_tu_y": 1,
            "noi_dung_cha": "Cho bài toán quản lý thư viện số UNETI.",
            "loai_nhom": "GROUP_ESSAY",
            "kieu_hien_thi": "chum",
        },
        {
            "thu_tu": 5,
            "diem": 2.5,
            "ma_cau_hoi": 402,
            "ma_chuong": 3,
            "thu_tu_chuong": 3,
            "ten_chuong": "Chương 3",
            "ma_muc_do": 4,
            "ten_muc_do": "Vận dụng cao",
            "clo": "CLO4",
            "loai_cau": "ESSAY",
            "noi_dung": "Viết truy vấn SQL thống kê mượn quá hạn.",
            "dap_an": {"loai_cau": "ESSAY", "dap_an_dung": "HD Câu SQL quá hạn."},
            "ma_cau_cha": 400,
            "thu_tu_y": 2,
            "noi_dung_cha": "Cho bài toán quản lý thư viện số UNETI.",
            "loai_nhom": "GROUP_ESSAY",
            "kieu_hien_thi": "chum",
        },
    ]

    cac_cau = routes_m3._dung_cau_hoi_tu_db(ds_db, "DSA")
    assert cac_cau[1].kieu_hien_thi == ""
    assert cac_cau[3].kieu_hien_thi == "chum"
    assert cac_cau[4].kieu_hien_thi == "chum"

    de_bytes = exam_export.xuat_de_thi_docx(cac_cau, tieu_de="Đề hỗn hợp", ma_mon_hoc="DSA", ma_de="101")
    text_de = _trich_van_ban_doc_va_bang(Document(io.BytesIO(de_bytes)))
    # Tự luận nhiều ý vẫn gộp dưới Câu 2 -> a), b)
    assert "Câu 2 (3 điểm): Cho mảng A = [5, 2, 9]. Thực hiện:" in text_de
    assert "a) (1.5 điểm) Mô phỏng QuickSort." in text_de
    assert "b) (1.5 điểm) Đánh giá độ phức tạp." in text_de
    # Tự luận chùm in đoạn dẫn ngữ liệu + đánh số độc lập Câu 3, Câu 4
    assert "Dùng ngữ liệu sau cho các câu 3–4:" in text_de
    assert "Cho bài toán quản lý thư viện số UNETI." in text_de
    assert "Câu 3 (2.5 điểm): Thiết kế lược đồ quan hệ chuẩn 3NF." in text_de
    assert "Câu 4 (2.5 điểm): Viết truy vấn SQL thống kê mượn quá hạn." in text_de

    da_bytes = exam_export.xuat_dap_an_docx(cac_cau, tieu_de="Đề hỗn hợp", ma_mon_hoc="DSA", ma_de="101")
    text_da = "\n".join(p.text for p in Document(io.BytesIO(da_bytes)).paragraphs)
    assert "Câu 2 (3 điểm):" in text_da
    assert "a) (1.5 điểm): HD a QuickSort." in text_da
    assert "b) (1.5 điểm): HD b O(n log n)." in text_da
    assert "Câu 3 (2.5 điểm): HD Câu 3NF." in text_da
    assert "Câu 4 (2.5 điểm): HD Câu SQL quá hạn." in text_da


def test_xuat_docx_gom_y_con_cung_cha_khi_xen_ke_va_lech_thu_tu() -> None:
    cac_cau_lech = [
        {
            "thu_tu": 1,
            "ma_cau_hoi": 502,
            "loai_cau": "ESSAY",
            "noi_dung": "Đánh giá độ phức tạp.",
            "dap_an_dung": "O(n log n).",
            "diem": 2.0,
            "ma_cau_cha": 500,
            "thu_tu_y": 2,
            "noi_dung_cha": "Cho mảng A = [5, 2, 9]. Thực hiện:",
            "loai_nhom": "GROUP_ESSAY",
        },
        {
            "thu_tu": 2,
            "ma_cau_hoi": 600,
            "loai_cau": "ESSAY",
            "noi_dung": "Phân biệt ngăn xếp và hàng đợi.",
            "dap_an_dung": "LIFO và FIFO.",
            "diem": 6.0,
            "ma_cau_cha": "khong_hop_le",
        },
        {
            "thu_tu": 3,
            "ma_cau_hoi": 501,
            "loai_cau": "ESSAY",
            "noi_dung": "Mô phỏng QuickSort.",
            "dap_an_dung": "Chọn chốt và phân hoạch.",
            "diem": 2.0,
            "ma_cau_cha": "500",
            "thu_tu_y": 1,
            "noi_dung_cha": "Cho mảng A = [5, 2, 9]. Thực hiện:",
            "loai_nhom": "GROUP_ESSAY",
        },
    ]

    de_bytes = exam_export.xuat_de_thi_docx(
        cac_cau_lech, tieu_de="Đề gom nhóm lệch", ma_mon_hoc="DSA", ma_de="102"
    )
    text_de = "\n".join(p.text for p in Document(io.BytesIO(de_bytes)).paragraphs)
    assert text_de.count("Cho mảng A = [5, 2, 9]. Thực hiện:") == 1
    assert "Câu 1 (4 điểm): Cho mảng A = [5, 2, 9]. Thực hiện:" in text_de
    assert "a) (2 điểm) Mô phỏng QuickSort." in text_de
    assert "b) (2 điểm) Đánh giá độ phức tạp." in text_de
    assert "Câu 2 (6 điểm): Phân biệt ngăn xếp và hàng đợi." in text_de
    assert text_de.index("a) (2 điểm) Mô phỏng QuickSort.") < text_de.index(
        "b) (2 điểm) Đánh giá độ phức tạp."
    )


def test_phan_biet_het_ngan_sach_va_vo_nghiem(monkeypatch: pytest.MonkeyPatch) -> None:
    from core.exam_generation import question_gen, solver

    uv = _tao_ung_vien(4)
    ma_tran = kiem_tra_ma_tran(
        MaTranDeThi(ma_mon_hoc="DSA", tieu_de="Đề test ngân sách", tong_so_cau=2, seed=42)
    )

    # 1. Trực tiếp trên solver: chạm ngân sách bước (het_ngan_sach=True) vs vô nghiệm thật (False)
    tt_het: dict[str, bool] = {}
    assert (
        solver.giai_chon_cau(uv, {}, ma_tran, 42, max_buoc=0, trang_thai_dung=tt_het)
        is None
    )
    assert tt_het["het_ngan_sach"] is True

    xung_dot_day_du = {
        u["ma_cau_hoi"]: {
            v["ma_cau_hoi"] for v in uv if v["ma_cau_hoi"] != u["ma_cau_hoi"]
        }
        for u in uv
    }
    tt_vo: dict[str, bool] = {}
    assert (
        solver.giai_chon_cau(
            uv, xung_dot_day_du, ma_tran, 42, trang_thai_dung=tt_vo
        )
        is None
    )
    assert tt_vo["het_ngan_sach"] is False

    # 2. Qua sinh_de_tu_dong: vô nghiệm thật báo thông điệp không tìm được tổ hợp
    cac_cap_xung_dot = [
        (uv[i]["ma_cau_hoi"], uv[j]["ma_cau_hoi"], 0.92)
        for i in range(len(uv))
        for j in range(i + 1, len(uv))
    ]
    pt_vo = PhuThuocSinhDe(
        lay_ung_vien=lambda *_a, **_kw: uv,
        lay_cap_xung_dot=lambda *_a, **_kw: cac_cap_xung_dot,
    )
    kq_vo = sinh_de_tu_dong(ma_tran, phu_thuoc=pt_vo)
    assert kq_vo.kha_thi is False
    assert "Không tìm được tổ hợp câu hỏi" in kq_vo.loi_kha_thi[0]
    assert "Hết thời gian" not in kq_vo.loi_kha_thi[0]

    # 3. Qua sinh_de_tu_dong: chạm ngân sách duyệt báo thông điệp hết thời gian/ngân sách
    giai_goc = solver.giai_chon_cau

    def _giai_het_buoc(
        ung_vien_arg: list[dict[str, Any]],
        xung_dot_arg: dict[int, set[int]],
        ma_tran_arg: MaTranDeThi,
        seed_arg: int,
        *,
        trang_thai_dung: dict[str, bool] | None = None,
    ) -> list[dict[str, Any]] | None:
        return giai_goc(
            ung_vien_arg,
            xung_dot_arg,
            ma_tran_arg,
            seed_arg,
            max_buoc=0,
            trang_thai_dung=trang_thai_dung,
        )

    monkeypatch.setattr(question_gen, "giai_chon_cau", _giai_het_buoc)
    pt_het = PhuThuocSinhDe(
        lay_ung_vien=lambda *_a, **_kw: uv,
        lay_cap_xung_dot=lambda *_a, **_kw: [],
    )
    kq_het = sinh_de_tu_dong(ma_tran, phu_thuoc=pt_het)
    assert kq_het.kha_thi is False
    assert "Hết thời gian/ngân sách tìm kiếm" in kq_het.loi_kha_thi[0]


def test_xuat_word_khung_ngu_lieu_cau_chum_bang_1_o_cant_split_va_giu_code() -> None:
    from docx.oxml.ns import qn

    de_dan_code = "Cho đoạn mã Python sau:\ndef tim_kiem(a, x):\n    for i, v in enumerate(a):\n        if v == x:\n            return i\n    return -1"
    cac_cau = [
        {
            "thu_tu": 1,
            "diem": 2.5,
            "ma_cau_hoi": 201,
            "loai_cau": "MCQ",
            "noi_dung": "Độ phức tạp xấu nhất là gì?",
            "lua_chon": {"A": "O(1)", "B": "O(log n)", "C": "O(n)", "D": "O(n^2)"},
            "dap_an_dung": "C",
            "ma_cau_cha": 200,
            "thu_tu_y": 1,
            "noi_dung_cha": de_dan_code,
            "loai_nhom": "GROUP_MCQ",
        },
        {
            "thu_tu": 2,
            "diem": 2.5,
            "ma_cau_hoi": 202,
            "loai_cau": "MCQ",
            "noi_dung": "Hàm trả về gì nếu không tìm thấy?",
            "lua_chon": {"A": "0", "B": "-1", "C": "None", "D": "False"},
            "dap_an_dung": "B",
            "ma_cau_cha": 200,
            "thu_tu_y": 2,
            "noi_dung_cha": de_dan_code,
            "loai_nhom": "GROUP_MCQ",
        },
        {
            "thu_tu": 3,
            "diem": 5.0,
            "ma_cau_hoi": 301,
            "loai_cau": "ESSAY",
            "noi_dung": "Đề xuất cách tối ưu nếu mảng đã sắp xếp.",
            "dap_an_dung": "Dùng tìm kiếm nhị phân.",
            "ma_cau_cha": 300,
            "thu_tu_y": 1,
            "noi_dung_cha": "Tình huống hệ thống quản lý thư viện UNETI:\n    - Bảng SACH(MaSach, TenSach)\n    - Bảng MUON(MaSV, MaSach)",
            "loai_nhom": "GROUP_ESSAY",
            "kieu_hien_thi": "chum",
        },
    ]

    raw_de = exam_export.xuat_de_thi_docx(
        cac_cau, tieu_de="Đề chùm", ma_mon_hoc="DSA", ma_de="101"
    )
    doc = Document(io.BytesIO(raw_de))

    # Bảng 0: tiêu đề UNETI, Bảng 1..2: 2 khung ngữ liệu (1x1), Bảng 3: chữ ký
    khung_ngu_lieu = [
        t for t in doc.tables if len(t.rows) == 1 and len(t.columns) == 1
    ]
    assert len(khung_ngu_lieu) == 2

    for bang in khung_ngu_lieu:
        row = bang.rows[0]
        cell = row.cells[0]
        # Chống cắt đôi qua trang
        tr_pr = row._tr.find(qn("w:trPr"))
        assert tr_pr is not None and tr_pr.find(qn("w:cantSplit")) is not None
        # Nền xám nhạt F3F4F6
        tc_pr = cell._tc.find(qn("w:tcPr"))
        assert tc_pr is not None
        shd = tc_pr.find(qn("w:shd"))
        assert shd is not None and shd.get(qn("w:fill")) == "F3F4F6"
        # Viền trái đậm 18..24, viền ngoài mảnh
        borders = bang._tbl.tblPr.find(qn("w:tblBorders"))
        assert borders is not None
        left_b = borders.find(qn("w:left"))
        assert left_b is not None and left_b.get(qn("w:val")) == "single"
        assert 18 <= int(left_b.get(qn("w:sz") or "0")) <= 24
        # Padding ô
        assert tc_pr.find(qn("w:tcMar")) is not None
        # Tiêu đề in đậm, đứng (không nghiêng)
        p_tieu_de = cell.paragraphs[0]
        assert p_tieu_de.text.startswith("Dùng ngữ liệu sau cho ")
        assert all(r.bold is True and not r.italic for r in p_tieu_de.runs)

    # Giữ nguyên xuống dòng & thụt lề code
    o_mcq = khung_ngu_lieu[0].rows[0].cells[0]
    assert "Dùng ngữ liệu sau cho các câu 1–2:" in o_mcq.paragraphs[0].text
    assert "    for i, v in enumerate(a):\n        if v == x:" in o_mcq.paragraphs[1].text

    o_essay = khung_ngu_lieu[1].rows[0].cells[0]
    assert "Dùng ngữ liệu sau cho câu 3:" in o_essay.paragraphs[0].text
    assert "    - Bảng SACH(MaSach, TenSach)" in o_essay.paragraphs[1].text


def test_xuat_dap_an_mcq_hon_10_cau_chia_bang_ngang_diem_deu() -> None:
    from docx.enum.table import WD_ALIGN_VERTICAL, WD_TABLE_ALIGNMENT
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.oxml.ns import qn

    ds_dap_an = ["A", "B", "C", "D"]
    cac_cau = [
        {
            "thu_tu": i,
            "loai_cau": "MCQ",
            "noi_dung": f"Câu hỏi trắc nghiệm số {i}",
            "lua_chon": {"A": "1", "B": "2", "C": "3", "D": "4"},
            "dap_an_dung": ds_dap_an[(i - 1) % 4],
            "diem": 0.5,
        }
        for i in range(1, 15)
    ]

    raw_da = exam_export.xuat_dap_an_docx(
        cac_cau, tieu_de="Đề 14 câu MCQ", ma_mon_hoc="DSA", ma_de="101"
    )
    doc_da = Document(io.BytesIO(raw_da))

    p_muc = next(p for p in doc_da.paragraphs if p.text.strip() == "I. BẢNG ĐÁP ÁN TRẮC NGHIỆM")
    assert p_muc.paragraph_format.keep_with_next is True

    p_chu_thich = next(
        p for p in doc_da.paragraphs if "Mỗi câu trắc nghiệm đúng được 0,5 điểm" in p.text
    )
    assert p_chu_thich.paragraph_format.keep_with_next is True
    assert all(r.italic is True for r in p_chu_thich.runs)

    # Bảng 0: tiêu đề UNETI, Bảng 1..2: 2 bảng đáp án MCQ, Bảng 3: khung chữ ký
    assert len(doc_da.tables) == 4
    bang_1, bang_2 = doc_da.tables[1], doc_da.tables[2]

    # Bảng 1: 10 câu (2 hàng x 11 cột), không thừa ô trống
    assert len(bang_1.rows) == 2 and len(bang_1.columns) == 11
    assert [c.text.strip() for c in bang_1.rows[0].cells] == ["Câu"] + [str(i) for i in range(1, 11)]
    assert [c.text.strip() for c in bang_1.rows[1].cells] == ["Đáp án"] + [
        ds_dap_an[(i - 1) % 4] for i in range(1, 11)
    ]

    # Bảng 2: 4 câu còn lại (2 hàng x 5 cột), không thừa ô trống
    assert len(bang_2.rows) == 2 and len(bang_2.columns) == 5
    assert [c.text.strip() for c in bang_2.rows[0].cells] == ["Câu", "11", "12", "13", "14"]
    assert [c.text.strip() for c in bang_2.rows[1].cells] == ["Đáp án", "C", "D", "A", "B"]

    # Kiểm tra độ rộng cố định, căn giữa, viền, cantSplit, nền xám F3F4F6, tcMar
    dxa_nhan = round(2.2 * 1440 / 2.54)
    dxa_cau = round(1.5 * 1440 / 2.54)
    for bang, so_cau in ((bang_1, 10), (bang_2, 4)):
        assert bang.alignment == WD_TABLE_ALIGNMENT.CENTER
        tbl_pr = bang._tbl.tblPr
        assert tbl_pr.find(qn("w:tblLayout")).get(qn("w:type")) == "fixed"
        assert int(tbl_pr.find(qn("w:tblW")).get(qn("w:w"))) == dxa_nhan + so_cau * dxa_cau

        borders = tbl_pr.find(qn("w:tblBorders"))
        assert borders is not None
        for canh in ("top", "left", "bottom", "right", "insideH", "insideV"):
            el = borders.find(qn(f"w:{canh}"))
            assert el is not None and el.get(qn("w:val")) == "single" and el.get(qn("w:sz")) == "4"

        for r_idx, row in enumerate(bang.rows):
            tr_pr = row._tr.find(qn("w:trPr"))
            assert tr_pr is not None and tr_pr.find(qn("w:cantSplit")) is not None
            for c_idx, cell in enumerate(row.cells):
                assert cell.vertical_alignment == WD_ALIGN_VERTICAL.CENTER
                assert cell.paragraphs[0].alignment == WD_ALIGN_PARAGRAPH.CENTER
                assert all(r.bold is True for r in cell.paragraphs[0].runs)

                tc_pr = cell._tc.find(qn("w:tcPr"))
                assert tc_pr is not None
                tc_w = tc_pr.find(qn("w:tcW"))
                assert int(tc_w.get(qn("w:w"))) == (dxa_nhan if c_idx == 0 else dxa_cau)

                tc_mar = tc_pr.find(qn("w:tcMar"))
                assert tc_mar is not None
                assert tc_mar.find(qn("w:top")).get(qn("w:w")) == "90"
                assert tc_mar.find(qn("w:bottom")).get(qn("w:w")) == "90"

                shd = tc_pr.find(qn("w:shd"))
                if r_idx == 0 or c_idx == 0:
                    assert shd is not None and shd.get(qn("w:fill")) == "F3F4F6"
                else:
                    assert shd is None


def test_xuat_dap_an_mcq_diem_khong_deu_hien_hang_diem() -> None:
    from docx.oxml.ns import qn

    cac_cau = [
        {
            "thu_tu": 1,
            "loai_cau": "MCQ",
            "noi_dung": "Câu 1",
            "lua_chon": {"A": "1", "B": "2", "C": "3", "D": "4"},
            "dap_an_dung": "A",
            "diem": 0.5,
        },
        {
            "thu_tu": 2,
            "loai_cau": "MCQ",
            "noi_dung": "Câu 2",
            "lua_chon": {"A": "1", "B": "2", "C": "3", "D": "4"},
            "dap_an_dung": "B",
            "diem": 1.0,
        },
        {
            "thu_tu": 3,
            "loai_cau": "MCQ",
            "noi_dung": "Câu 3",
            "lua_chon": {"A": "1", "B": "2", "C": "3", "D": "4"},
            "dap_an_dung": "C",
            "diem": 1.5,
        },
        {
            "thu_tu": 4,
            "loai_cau": "MCQ",
            "noi_dung": "Câu 4",
            "lua_chon": {"A": "1", "B": "2", "C": "3", "D": "4"},
            "dap_an_dung": "D",
            "diem": 2.0,
        },
    ]

    raw_da = exam_export.xuat_dap_an_docx(
        cac_cau, tieu_de="Đề MCQ lệch điểm", ma_mon_hoc="DSA", ma_de="102"
    )
    doc_da = Document(io.BytesIO(raw_da))

    toan_van = "\n".join(p.text for p in doc_da.paragraphs)
    assert "Mỗi câu trắc nghiệm đúng được" not in toan_van
    p_muc = next(p for p in doc_da.paragraphs if p.text.strip() == "I. BẢNG ĐÁP ÁN TRẮC NGHIỆM")
    assert p_muc.paragraph_format.keep_with_next is True

    bang_mcq = doc_da.tables[1]
    assert len(bang_mcq.rows) == 3 and len(bang_mcq.columns) == 5
    assert [c.text.strip() for c in bang_mcq.rows[0].cells] == ["Câu", "1", "2", "3", "4"]
    assert [c.text.strip() for c in bang_mcq.rows[1].cells] == ["Đáp án", "A", "B", "C", "D"]
    assert [c.text.strip() for c in bang_mcq.rows[2].cells] == ["Điểm", "0,5", "1", "1,5", "2"]

    for r_idx, row in enumerate(bang_mcq.rows):
        assert row._tr.find(qn("w:trPr")).find(qn("w:cantSplit")) is not None
        o_nhan = row.cells[0]
        shd_nhan = o_nhan._tc.find(qn("w:tcPr")).find(qn("w:shd"))
        assert shd_nhan is not None and shd_nhan.get(qn("w:fill")) == "F3F4F6"
        assert all(r.bold is True for r in o_nhan.paragraphs[0].runs)
        if r_idx == 2:
            for cell in row.cells[1:]:
                assert cell._tc.find(qn("w:tcPr")).find(qn("w:shd")) is None
                assert all(not r.bold for r in cell.paragraphs[0].runs)


def test_db_get_exam_candidates_loai_tru_ca_khoi_va_nhom_nguyen_ven(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from collections.abc import Iterator
    from contextlib import contextmanager

    from core import db

    calls: list[tuple[str, Any]] = []

    class _Cur:
        def execute(self, sql: str, params: Any = None) -> None:
            calls.append((sql, params))

        def fetchall(self) -> list[Any]:
            return []

    @contextmanager
    def _ctx() -> Iterator[_Cur]:
        yield _Cur()

    monkeypatch.setattr(db, "_db_cursor", _ctx)

    db.get_exam_candidates("DSA", exclude_last_n_exams=2)
    sql, params = calls[0]
    assert "(ch.ma_cau_cha IS NULL OR cha.trang_thai = TRUE)" in sql
    assert "ch_dung.ma_cau_cha = ch.ma_cau_cha" in sql
    assert "con_all.ma_cau_cha = uv.ma_cau_cha" in sql
    assert "con_all.trang_thai = TRUE" in sql
    assert params == ["DSA", "DSA", 2]


def test_xuat_dap_an_dong_bo_group_mcq_xen_ke_la_chum_va_bo_hop_rong() -> None:
    # GROUP_MCQ (cha=700) gửi vào không liền kề và ngược thu_tu_y (ý 2 đứng đầu, câu đơn ở giữa, ý 1 ở cuối)
    cac_cau_lech_mcq = [
        {
            "thu_tu": 1,
            "ma_cau_hoi": 702,
            "loai_cau": "MCQ",
            "noi_dung": "Câu con 2 của chùm 700",
            "lua_chon": {"A": "A2", "B": "B2", "C": "C2", "D": "D2"},
            "dap_an_dung": "C",
            "diem": 2.0,
            "ma_cau_cha": 700,
            "thu_tu_y": 2,
            "noi_dung_cha": "Ngữ liệu chùm MCQ 700.",
            "loai_nhom": "GROUP_MCQ",
        },
        {
            "thu_tu": 2,
            "ma_cau_hoi": 800,
            "loai_cau": "MCQ",
            "noi_dung": "Câu MCQ đơn xen giữa",
            "lua_chon": {"A": "A0", "B": "B0", "C": "C0", "D": "D0"},
            "dap_an_dung": "D",
            "diem": 3.0,
        },
        {
            "thu_tu": 3,
            "ma_cau_hoi": 701,
            "loai_cau": "MCQ",
            "noi_dung": "Câu con 1 của chùm 700",
            "lua_chon": {"A": "A1", "B": "B1", "C": "C1", "D": "D1"},
            "dap_an_dung": "A",
            "diem": 1.0,
            "ma_cau_cha": 700,
            "thu_tu_y": 1,
            "noi_dung_cha": "Ngữ liệu chùm MCQ 700.",
            "loai_nhom": "GROUP_MCQ",
        },
        # GROUP_ESSAY có noi_dung_cha rỗng và kieu_hien_thi='chum' chỉ nằm ở ý thứ 2 -> không vẽ hộp rỗng
        {
            "thu_tu": 4,
            "ma_cau_hoi": 901,
            "loai_cau": "ESSAY",
            "noi_dung": "Câu tự luận chùm ý 1",
            "dap_an_dung": "HD chùm 1",
            "diem": 2.0,
            "ma_cau_cha": 900,
            "thu_tu_y": 1,
            "noi_dung_cha": "   ",
            "kieu_hien_thi": "",
        },
        {
            "thu_tu": 5,
            "ma_cau_hoi": 902,
            "loai_cau": "ESSAY",
            "noi_dung": "Câu tự luận chùm ý 2",
            "dap_an_dung": "HD chùm 2",
            "diem": 2.0,
            "ma_cau_cha": 900,
            "thu_tu_y": 2,
            "noi_dung_cha": "   ",
            "kieu_hien_thi": "chum",
        },
    ]

    doc_de = Document(io.BytesIO(exam_export.xuat_de_thi_docx(cac_cau_lech_mcq, ma_mon_hoc="DSA")))
    text_de = _trich_van_ban_doc_va_bang(doc_de)
    # Tờ đề gom nhóm 700 về đầu và sắp ý 1 (Câu 1) -> ý 2 (Câu 2) -> câu đơn 800 (Câu 3)
    assert "Câu 1 (1 điểm): Câu con 1 của chùm 700" in text_de
    assert "Câu 2 (2 điểm): Câu con 2 của chùm 700" in text_de
    assert "Câu 3 (3 điểm): Câu MCQ đơn xen giữa" in text_de
    # Nhóm 900 nhận diện là tự luận chùm (Câu 4, Câu 5) nhưng bỏ qua hộp ngữ liệu rỗng -> chỉ có 1 hộp 1x1 của nhóm 700
    assert "Câu 4 (2 điểm): Câu tự luận chùm ý 1" in text_de
    assert "Câu 5 (2 điểm): Câu tự luận chùm ý 2" in text_de
    khung_1x1 = [t for t in doc_de.tables if len(t.rows) == 1 and len(t.columns) == 1]
    assert len(khung_1x1) == 1

    doc_da = Document(io.BytesIO(exam_export.xuat_dap_an_docx(cac_cau_lech_mcq, ma_mon_hoc="DSA")))
    bang_mcq = doc_da.tables[1]
    # Bảng đáp án MCQ phải khớp chính xác thứ tự Câu 1 -> A (1đ), Câu 2 -> C (2đ), Câu 3 -> D (3đ)
    assert [c.text.strip() for c in bang_mcq.rows[0].cells] == ["Câu", "1", "2", "3"]
    assert [c.text.strip() for c in bang_mcq.rows[1].cells] == ["Đáp án", "A", "C", "D"]
    assert [c.text.strip() for c in bang_mcq.rows[2].cells] == ["Điểm", "1", "2", "3"]


def test_xuat_de_truoc_schema_zip_khong_can_cac_cau_va_chan_cac_ma_de_sai() -> None:
    from pydantic import ValidationError

    # Tái sử dụng hằng số mặc định từ exam_export
    req_zip = XuatDeTruocRequest.model_validate(
        {
            "loai": "zip",
            "ma_mon_hoc": "DSA",
            "cac_ma_de": [
                {
                    "ma_de": "101",
                    "cac_cau": [
                        {
                            "thu_tu": 1,
                            "loai_cau": "ESSAY",
                            "noi_dung": "Stack là gì?",
                            "dap_an_dung": "LIFO",
                            "diem": 10.0,
                        }
                    ],
                }
            ],
        }
    )
    assert req_zip.cac_cau == []
    assert req_zip.ten_truong == exam_export.TEN_TRUONG_MAC_DINH
    assert req_zip.ten_khoa == exam_export.TEN_KHOA_MAC_DINH

    res = routes_m3.xuat_de_xem_truoc(req_zip)
    with zipfile.ZipFile(io.BytesIO(res.body)) as zf:
        assert len(zf.namelist()) == 2

    # Chặn cấu trúc cac_ma_de sai kiểu (trước đây gây TypeError -> 500) hoặc rỗng hoặc > 20 mã
    with pytest.raises(ValidationError):
        XuatDeTruocRequest.model_validate(
            {"loai": "zip", "cac_ma_de": [{"ma_de": "101", "cac_cau": 123}]}
        )
    with pytest.raises(ValidationError):
        XuatDeTruocRequest.model_validate(
            {"loai": "zip", "cac_ma_de": [{"ma_de": "101", "cac_cau": []}]}
        )
    with pytest.raises(ValidationError):
        XuatDeTruocRequest.model_validate(
            {
                "loai": "zip",
                "cac_ma_de": [
                    {"ma_de": str(100 + i), "cac_cau": [{"noi_dung": "Q"}]}
                    for i in range(21)
                ],
            }
        )





