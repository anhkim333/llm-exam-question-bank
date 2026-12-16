from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

import numpy as np
import psycopg2
import pytest

from core import db


class _FakeIntegrityError(psycopg2.IntegrityError):
    def __init__(self, code: str) -> None:
        super().__init__(f"fake integrity error {code}")
        self._code = code

    @property
    def pgcode(self) -> str:
        return self._code


class _FakeCursor:
    def __init__(
        self,
        *,
        fetchone_values: list[Any] | None = None,
        fetchall_values: list[list[Any]] | None = None,
        raise_on_execute: BaseException | None = None,
    ) -> None:
        self.calls: list[tuple[str, Any]] = []
        self._fetchone_values = list(fetchone_values or [])
        self._fetchall_values = list(fetchall_values or [])
        self._raise_on_execute = raise_on_execute

    def execute(self, sql: str, params: Any = None) -> None:
        self.calls.append((sql, params))
        if self._raise_on_execute is not None:
            raise self._raise_on_execute

    def fetchone(self) -> Any:
        return self._fetchone_values.pop(0) if self._fetchone_values else None

    def fetchall(self) -> list[Any]:
        return self._fetchall_values.pop(0) if self._fetchall_values else []


def _patch_cursor(monkeypatch: pytest.MonkeyPatch, cur: _FakeCursor) -> None:
    @contextmanager
    def _fake_ctx() -> Iterator[_FakeCursor]:
        yield cur

    monkeypatch.setattr(db, "_db_cursor", _fake_ctx)


def test_db_chuan_ma_mon_va_find_by_hash_exclude_id(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    cur = _FakeCursor(fetchone_values=[None])
    _patch_cursor(monkeypatch, cur)

    kq = db.find_by_hash("a" * 64, "  dsa ", exclude_id=42)
    assert kq is None
    assert len(cur.calls) == 1
    sql, params = cur.calls[0]
    assert "ch.ma_cau_hoi <> %s" in sql
    assert params == ["a" * 64, "DSA", 42]


def test_db_find_or_create_chapter_lower_va_gioi_han_200(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    cur = _FakeCursor()
    _patch_cursor(monkeypatch, cur)

    with pytest.raises(ValueError, match="200"):
        db.find_or_create_chapter("dsa", "A" * 201)
    assert cur.calls == []

    cur2 = _FakeCursor(fetchone_values=[(1,), (3,), (15,)])
    _patch_cursor(monkeypatch, cur2)
    ma_chuong = db.find_or_create_chapter("  dsa ", "100% C_1")
    assert ma_chuong == 15
    assert cur2.calls[0][1] == ("DSA",)
    select_ten_sql, select_ten_params = cur2.calls[2]
    assert "ILIKE" not in select_ten_sql.upper()
    assert "LOWER(ten_chuong) = LOWER(%s)" in select_ten_sql
    assert select_ten_params == ("DSA", "100% C_1")


def test_db_search_dat_hnsw_ef_search_bang_set_config(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    vec = np.ones(db.VECTOR_DIM, dtype=np.float32)

    cur_sts = _FakeCursor(fetchall_values=[[]])
    _patch_cursor(monkeypatch, cur_sts)
    assert db.search_top_k(vec, " dsa ", top_k=10) == []
    assert len(cur_sts.calls) == 2
    assert "set_config('hnsw.ef_search', %s, true)" in cur_sts.calls[0][0]
    assert "SET LOCAL" not in cur_sts.calls[0][0].upper()
    assert int(cur_sts.calls[0][1][0]) >= 40
    assert any(isinstance(p, str) and p == "DSA" for p in cur_sts.calls[1][1])

    cur_str = _FakeCursor(fetchall_values=[[]])
    _patch_cursor(monkeypatch, cur_str)
    assert db.search_str_candidates(vec, " dsa ", top_k=50) == []
    assert len(cur_str.calls) == 2
    assert "set_config('hnsw.ef_search', %s, true)" in cur_str.calls[0][0]
    assert "SET LOCAL" not in cur_str.calls[0][0].upper()
    assert int(cur_str.calls[0][1][0]) >= 200
    assert any(isinstance(p, str) and p == "DSA" for p in cur_str.calls[1][1])


def test_db_insert_duplicate_log_bat_fk_23503(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    cur_fk = _FakeCursor(raise_on_execute=_FakeIntegrityError("23503"))
    _patch_cursor(monkeypatch, cur_fk)
    with pytest.raises(ValueError):
        db.insert_duplicate_log("Stack là gì?", 999, 0.92, "COSINE")

    cur_khac = _FakeCursor(raise_on_execute=_FakeIntegrityError("23505"))
    _patch_cursor(monkeypatch, cur_khac)
    with pytest.raises(psycopg2.IntegrityError):
        db.insert_duplicate_log("Stack là gì?", 999, 0.92, "COSINE")


def test_import_bloom_0_khong_bi_de_mac_dinh() -> None:
    from core.ingestion import import_data

    with pytest.raises(ValueError, match="Bloom"):
        import_data.chuan_hoa_du_lieu_cau_hoi(
            {"noi_dung": "Stack là gì?", "chuong": 1, "bloom": 0},
            bloom_mac_dinh=2,
        )

    bg_rong = import_data.chuan_hoa_du_lieu_cau_hoi(
        {"noi_dung": "Stack là gì?", "chuong": 1, "bloom": ""},
        bloom_mac_dinh=2,
    )
    bg_none = import_data.chuan_hoa_du_lieu_cau_hoi(
        {"noi_dung": "Stack là gì?", "chuong": 1, "bloom": None},
        bloom_mac_dinh=2,
    )
    assert bg_rong["ma_muc_do"] == 2
    assert bg_none["ma_muc_do"] == 2


def test_luu_nhieu_cau_kiem_tra_mon_hoc_ngay_dau(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from core.ingestion import import_data

    da_goi_hash = False
    da_goi_embed = False

    def _cam_hash(*_a: Any, **_k: Any) -> Any:
        nonlocal da_goi_hash
        da_goi_hash = True
        return None

    def _cam_embed(_texts: list[str]) -> np.ndarray:
        nonlocal da_goi_embed
        da_goi_embed = True
        return np.ones((1, db.VECTOR_DIM), dtype=np.float32)

    monkeypatch.setattr(import_data, "subject_exists", lambda _: False, raising=False)
    monkeypatch.setattr(import_data, "find_by_hash", _cam_hash)
    monkeypatch.setattr(import_data, "embed_many", _cam_embed)

    with pytest.raises(ValueError, match="chưa tồn tại"):
        import_data.luu_nhieu_cau(
            [{"noi_dung": "Stack là gì?", "chuong": 1, "bloom": 1}],
            "KHONG_TON_TAI",
        )
    assert da_goi_hash is False
    assert da_goi_embed is False


def test_luu_nhieu_cau_embed_truoc_find_or_create_chapter(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from core.ingestion import import_data

    so_lan_tao_chuong = 0

    def _dem_tao_chuong(*_a: Any, **_k: Any) -> int:
        nonlocal so_lan_tao_chuong
        so_lan_tao_chuong += 1
        return 1

    def _loi_embed(_texts: list[str]) -> np.ndarray:
        raise RuntimeError("embed lỗi")

    monkeypatch.setattr(import_data, "subject_exists", lambda _: True, raising=False)
    monkeypatch.setattr(import_data, "find_by_hash", lambda *a, **k: None)
    monkeypatch.setattr(import_data, "find_or_create_chapter", _dem_tao_chuong)
    monkeypatch.setattr(import_data, "embed_many", _loi_embed)

    with pytest.raises(RuntimeError, match="embed lỗi"):
        import_data.luu_nhieu_cau(
            [{"noi_dung": "Stack là gì?", "chuong": "Chương mới", "bloom": 1}],
            "DSA",
        )
    assert so_lan_tao_chuong == 0


def test_luu_nhieu_cau_reraise_operational_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from core.ingestion import import_data

    def _loi_ket_noi(*_a: Any, **_k: Any) -> int:
        raise psycopg2.OperationalError("connection lost")

    monkeypatch.setattr(import_data, "subject_exists", lambda _: True, raising=False)
    monkeypatch.setattr(import_data, "find_by_hash", lambda *a, **k: None)
    monkeypatch.setattr(import_data, "find_or_create_chapter", lambda *a, **k: 1)
    monkeypatch.setattr(
        import_data,
        "embed_many",
        lambda texts: np.ones((len(texts), db.VECTOR_DIM), dtype=np.float32),
    )
    monkeypatch.setattr(import_data, "insert_question", _loi_ket_noi)

    with pytest.raises(psycopg2.OperationalError):
        import_data.luu_nhieu_cau(
            [{"noi_dung": "Stack là gì?", "chuong": 1, "bloom": 1}],
            "DSA",
        )


def test_schemas_cau_hoi_va_luu_danh_sach_validation() -> None:
    from pydantic import ValidationError

    from api.schemas import CauHoiPayload, LuuDanhSachRequest

    with pytest.raises(ValidationError):
        CauHoiPayload(ma_mon_hoc="   ", noi_dung="Stack?", chuong=1, bloom=1)

    with pytest.raises(ValidationError):
        CauHoiPayload(
            ma_mon_hoc="DSA",
            noi_dung="Stack?",
            chuong=1,
            bloom=1,
            loai_cau="TU_LUAN",
        )

    hop_le = CauHoiPayload(
        ma_mon_hoc=" dsa ",
        noi_dung="Stack?",
        chuong=1,
        bloom=1,
        loai_cau="mcq",
    )
    assert hop_le.ma_mon_hoc == "dsa"
    assert hop_le.loai_cau == "MCQ"

    with pytest.raises(ValidationError):
        LuuDanhSachRequest(ma_mon_hoc="   ", danh_sach=[])


def test_routes_m1_xem_truoc_day_value_error_va_trung_noi_bo(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import io

    from docx import Document
    from fastapi import UploadFile

    from api import routes_m1
    from core.sts_processing import sts

    doc = Document()
    for dong in (
        "Câu 1: Stack hoạt động theo nguyên tắc nào?",
        "Câu 2: ???",
        "Câu 3: Stack hoạt động theo nguyên tắc nào?",
    ):
        doc.add_paragraph(dong)
    buf = io.BytesIO()
    doc.save(buf)
    buf.seek(0)

    so_lan_sts = 0

    def _fake_sts(noi_dung: str, *_a: Any, **_k: Any) -> sts.KetQuaKiemTra:
        nonlocal so_lan_sts
        so_lan_sts += 1
        return sts.KetQuaKiemTra(
            ket_luan=sts.MOI,
            trung_hash=False,
            thuat_toan=sts.THUAT_TOAN_COSINE,
            diem_cao_nhat=0.2,
            ung_vien=[],
            noi_dung_da_lam_sach=noi_dung,
        )

    monkeypatch.setattr(routes_m1.sts, "kiem_tra_trung", _fake_sts)

    upload = UploadFile(filename="mau.docx", file=buf)
    res = routes_m1.xem_truoc_file_import(upload, ma_mon_hoc="DSA", kiem_tra_sts=True)

    assert len(res["loi_doc_file"]) == 1
    assert res["tong_doc_duoc"] == 2
    assert len(res["danh_sach"]) == 2
    assert res["danh_sach"][0]["kiem_tra_sts"]["ket_luan"] == sts.MOI
    assert res["danh_sach"][1]["kiem_tra_sts"]["ket_luan"] == sts.TRUNG
    assert res["danh_sach"][1]["kiem_tra_sts"]["trung_hash"] is True
    assert res["danh_sach"][1]["kiem_tra_sts"]["thuat_toan"] == "HASH_NOI_BO"
    assert so_lan_sts == 1


def test_routes_m1_post_cau_hoi_giu_status_201() -> None:
    from api import routes_m1

    route = next(
        r
        for r in routes_m1.router.routes
        if getattr(r, "path", None) == "/api/cau-hoi"
        and "POST" in getattr(r, "methods", set())
    )
    assert getattr(route, "status_code", None) == 201


def test_main_cors_expose_content_disposition_va_giu_cors_khi_loi(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from fastapi.testclient import TestClient

    from api import main as main_mod
    from api import routes_m1

    # Không dùng context manager để không kích hoạt lifespan nạp model AI offline
    client = TestClient(main_mod.app, raise_server_exceptions=False)
    origin = {"Origin": "http://localhost:5500"}

    r_health = client.get("/api/health", headers=origin)
    assert r_health.status_code == 200
    assert r_health.headers.get("access-control-allow-origin") == "*"
    exposed = r_health.headers.get("access-control-expose-headers", "")
    assert "content-disposition" in exposed.lower()

    def _loi_op() -> Any:
        raise psycopg2.OperationalError("connection refused")

    monkeypatch.setattr(routes_m1.db, "get_overview", _loi_op)
    r_503 = client.get("/api/tong-quan", headers=origin)
    assert r_503.status_code == 503
    assert r_503.headers.get("access-control-allow-origin") == "*"
    assert "PostgreSQL" in r_503.json()["detail"]

    def _loi_iface() -> Any:
        raise psycopg2.InterfaceError("connection already closed")

    monkeypatch.setattr(routes_m1.db, "get_overview", _loi_iface)
    r_503_if = client.get("/api/tong-quan", headers=origin)
    assert r_503_if.status_code == 503
    assert r_503_if.headers.get("access-control-allow-origin") == "*"

    def _loi_runtime() -> Any:
        raise RuntimeError("secret internal failure")

    monkeypatch.setattr(routes_m1.db, "get_overview", _loi_runtime)
    r_500 = client.get("/api/tong-quan", headers=origin)
    assert r_500.status_code == 500
    assert r_500.headers.get("access-control-allow-origin") == "*"
    detail_500 = r_500.json()["detail"]
    assert isinstance(detail_500, str) and detail_500
    assert "secret internal failure" not in detail_500



