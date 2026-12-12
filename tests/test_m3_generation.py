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
    MaTranDeThi,
    PhuThuocSinhDe,
    co_the_dao_lua_chon,
    kiem_tra_kha_thi,
    kiem_tra_ma_tran,
    phan_bo_diem,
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

    with pytest.raises(HTTPException) as exc_400:
        routes_m3.xuat_de_xem_truoc(XuatDeTruocRequest(loai="de", cac_cau=[]))
    assert exc_400.value.status_code == 400