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


def test_schema_va_migration_cau_hoi_nhieu_y() -> None:
    from pathlib import Path

    root = Path(__file__).resolve().parent.parent
    init_sql = (root / "database" / "init_db.sql").read_text(encoding="utf-8")
    assert "ma_cau_cha" in init_sql
    assert "thu_tu_y" in init_sql
    assert "REFERENCES cau_hoi(ma_cau_hoi) ON DELETE CASCADE" in init_sql
    assert "idx_cau_hoi_cha" in init_sql

    mig_path = root / "database" / "migrate_multi_part.sql"
    assert mig_path.exists()
    mig_sql = mig_path.read_text(encoding="utf-8")
    assert "ALTER TABLE cau_hoi" in mig_sql
    assert "ADD COLUMN IF NOT EXISTS ma_cau_cha" in mig_sql
    assert "ADD COLUMN IF NOT EXISTS thu_tu_y" in mig_sql
    assert "CREATE INDEX IF NOT EXISTS idx_cau_hoi_cha" in mig_sql


def test_db_insert_question_ho_tro_cha_khong_vector_va_y_con(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    cur = _FakeCursor(fetchone_values=[(100,), (101,)])
    _patch_cursor(monkeypatch, cur)

    ma_cha = db.insert_question(
        1,
        1,
        "Cho mảng A = [5, 2, 9]. Thực hiện:",
        "a" * 64,
        None,
        None,
        dap_an={"loai_cau": "GROUP_ESSAY"},
    )
    assert ma_cha == 100
    sql_cha, params_cha = cur.calls[0]
    assert "ma_cau_cha" in sql_cha and "thu_tu_y" in sql_cha
    assert params_cha[5] is None  # vector_noi_dung
    assert params_cha[6] is None  # ten_model
    assert params_cha[7] is None  # ma_cau_cha
    assert params_cha[8] is None  # thu_tu_y

    vec = np.ones(db.VECTOR_DIM, dtype=np.float32)
    ma_con = db.insert_question(
        1,
        2,
        "Mô phỏng QuickSort.",
        "b" * 64,
        vec,
        "test-model",
        dap_an={"loai_cau": "ESSAY"},
        ma_cau_cha=100,
        thu_tu_y=1,
    )
    assert ma_con == 101
    _, params_con = cur.calls[1]
    assert params_con[7] == 100
    assert params_con[8] == 1

    with pytest.raises(ValueError):
        db.insert_question(
            1,
            1,
            "Câu đơn thiếu vector",
            "c" * 64,
            None,
            None,
            dap_an={"loai_cau": "ESSAY"},
        )


def test_db_truy_van_loc_dong_cha_va_left_join_ngu_canh_cha(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    vec = np.ones(db.VECTOR_DIM, dtype=np.float32)

    cur_sts = _FakeCursor(
        fetchall_values=[
            [
                (
                    11,
                    2,
                    "DSA",
                    "Chương 2",
                    2,
                    "Thông hiểu",
                    "CLO2",
                    "Ý con a",
                    {"loai_cau": "ESSAY"},
                    0.91,
                    10,
                    1,
                    "Đề dẫn cha",
                    "GROUP_ESSAY",
                )
            ]
        ]
    )
    _patch_cursor(monkeypatch, cur_sts)
    res_sts = db.search_top_k(vec, "DSA", top_k=5)
    assert "GROUP_ESSAY" in cur_sts.calls[1][0] and "LEFT JOIN cau_hoi cha" in cur_sts.calls[1][0]
    assert res_sts[0]["ma_cau_hoi"] == 11
    assert res_sts[0]["ma_cau_cha"] == 10
    assert res_sts[0]["thu_tu_y"] == 1
    assert res_sts[0]["noi_dung_cha"] == "Đề dẫn cha"
    assert res_sts[0]["loai_nhom"] == "GROUP_ESSAY"

    cur_str = _FakeCursor(
        fetchall_values=[
            [
                (
                    11,
                    "DSA",
                    "Cấu trúc dữ liệu",
                    2,
                    "Chương 2",
                    2,
                    "Thông hiểu",
                    "CLO2",
                    "ESSAY",
                    "Ý con a",
                    {"loai_cau": "ESSAY"},
                    0.88,
                    10,
                    1,
                    "Đề dẫn cha",
                    "GROUP_ESSAY",
                )
            ]
        ]
    )
    _patch_cursor(monkeypatch, cur_str)
    res_str = db.search_str_candidates(vec, "DSA", top_k=10)
    assert "GROUP_ESSAY" in cur_str.calls[1][0] and "LEFT JOIN cau_hoi cha" in cur_str.calls[1][0]
    assert res_str[0]["ma_cau_cha"] == 10
    assert res_str[0]["noi_dung_cha"] == "Đề dẫn cha"
    assert res_str[0]["loai_nhom"] == "GROUP_ESSAY"

    cur_cand = _FakeCursor(
        fetchall_values=[
            [
                (
                    11,
                    "DSA",
                    "Cấu trúc dữ liệu",
                    2,
                    2,
                    "Chương 2",
                    2,
                    "Thông hiểu",
                    "CLO2",
                    "ESSAY",
                    "Ý con a",
                    {"loai_cau": "ESSAY"},
                    0,
                    10,
                    1,
                    "Đề dẫn cha",
                    "GROUP_ESSAY",
                )
            ]
        ]
    )
    _patch_cursor(monkeypatch, cur_cand)
    res_cand = db.get_exam_candidates("DSA")
    assert "GROUP_ESSAY" in cur_cand.calls[0][0] and "LEFT JOIN cau_hoi cha" in cur_cand.calls[0][0]
    assert res_cand[0]["ma_cau_cha"] == 10
    assert res_cand[0]["thu_tu_y"] == 1
    assert res_cand[0]["noi_dung_cha"] == "Đề dẫn cha"
    assert res_cand[0]["loai_nhom"] == "GROUP_ESSAY"

    cur_det = _FakeCursor(
        fetchone_values=[("DE1", "DSA", "CTDL", "Đề 1", 60, 1, "2026-01-01")],
        fetchall_values=[
            [
                (
                    1,
                    2.5,
                    11,
                    2,
                    2,
                    "Chương 2",
                    2,
                    "Thông hiểu",
                    "CLO2",
                    "ESSAY",
                    "Ý con a",
                    {"loai_cau": "ESSAY"},
                    10,
                    1,
                    "Đề dẫn cha",
                    "GROUP_ESSAY",
                )
            ]
        ],
    )
    _patch_cursor(monkeypatch, cur_det)
    res_det = db.get_exam_detail("DE1")
    assert res_det is not None
    assert "LEFT JOIN cau_hoi cha" in cur_det.calls[1][0]
    assert res_det["cac_cau"][0]["ma_cau_cha"] == 10
    assert res_det["cac_cau"][0]["thu_tu_y"] == 1
    assert res_det["cac_cau"][0]["noi_dung_cha"] == "Đề dẫn cha"
    assert res_det["cac_cau"][0]["loai_nhom"] == "GROUP_ESSAY"

    cur_max = _FakeCursor(fetchone_values=[None])
    _patch_cursor(monkeypatch, cur_max)
    db.get_max_pair_similarity([11, 12])
    assert "a.ma_cau_cha <> b.ma_cau_cha" in cur_max.calls[0][0]

    cur_ov = _FakeCursor(fetchone_values=[(10,), (2,)])
    _patch_cursor(monkeypatch, cur_ov)
    db.get_overview()
    assert "GROUP_ESSAY" in cur_ov.calls[0][0]


def _tao_excel_bytes(hang_du_lieu: list[list[Any]]) -> bytes:
    import io

    import openpyxl

    wb = openpyxl.Workbook()
    ws = wb.active
    assert ws is not None
    for hang in hang_du_lieu:
        ws.append(hang)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def test_reader_excel_nhom_cha_con_va_tuong_thich_nguoc() -> None:
    from core.ingestion import reader

    # 1. File Excel cũ (không có cột MaNhom / ThuTuY) vẫn đọc bình thường 100%
    raw_cu = _tao_excel_bytes(
        [
            ["NoiDung", "A", "B", "C", "D", "DapAn", "Chuong", "Bloom", "CLO"],
            ["Stack hoạt động theo nguyên tắc nào?", "FIFO", "LIFO", "LILO", "Ngẫu nhiên", "B", 1, 1, "CLO1"],
        ]
    )
    ds_cu, loi_cu = reader.doc_excel_upload(raw_cu)
    assert not loi_cu and len(ds_cu) == 1
    assert ds_cu[0]["loai_cau"] == "MCQ"
    assert "ma_nhom" not in ds_cu[0]

    # 2. File Excel mới gồm câu đơn + GROUP_ESSAY + GROUP_MCQ (ThuTuY dạng số và chữ a/b)
    raw_moi = _tao_excel_bytes(
        [
            ["MaNhom", "ThuTuY", "LoaiCau", "NoiDung", "A", "B", "C", "D", "DapAn", "Chuong", "Bloom", "CLO", "TrongSo"],
            ["", "", "MCQ", "Hàng đợi hoạt động theo nguyên tắc nào?", "FIFO", "LIFO", "Tree", "Heap", "A", 1, 1, "CLO1", ""],
            ["TL01", "", "GROUP_ESSAY", "Cho mảng A = [5, 2, 9, 1]. Thực hiện:", "", "", "", "", "", 2, "", "", ""],
            ["TL01", "a", "ESSAY", "Mô phỏng từng bước QuickSort.", "", "", "", "", "Phân hoạch...", 2, 2, "CLO2", "1.5"],
            ["TL01", "b", "ESSAY", "Đánh giá độ phức tạp xấu nhất.", "", "", "", "", "O(n^2)", 2, 4, "CLO3", "1.0"],
            ["MCQ01", "", "GROUP_MCQ", "Cho cây BST chèn lần lượt 8, 3, 10.", "", "", "", "", "", 3, "", "", ""],
            ["MCQ01", 1, "MCQ", "Nút gốc là giá trị nào?", "3", "8", "10", "1", "B", 3, 1, "CLO1", ""],
            ["MCQ01", 2, "MCQ", "Duyệt LNR cho dãy nào?", "3,8,10", "8,3,10", "10,8,3", "3,10,8", "A", 3, 2, "CLO2", ""],
        ]
    )
    ds_moi, loi_moi = reader.doc_excel_upload(raw_moi)
    assert not loi_moi
    assert len(ds_moi) == 7

    cha_tl = next(x for x in ds_moi if x.get("ma_nhom") == "TL01" and x["loai_cau"] == "GROUP_ESSAY")
    con_tl = [x for x in ds_moi if x.get("ma_nhom") == "TL01" and x["loai_cau"] == "ESSAY"]
    assert len(con_tl) == 2
    assert [c["thu_tu_y"] for c in con_tl] == [1, 2]
    assert [c["trong_so"] for c in con_tl] == [1.5, 1.0]
    assert all(c["noi_dung_cha"] == cha_tl["noi_dung"] for c in con_tl)
    assert all(c["loai_nhom"] == "GROUP_ESSAY" for c in con_tl)

    con_mcq = [x for x in ds_moi if x.get("ma_nhom") == "MCQ01" and x["loai_cau"] == "MCQ"]
    assert len(con_mcq) == 2
    assert [c["thu_tu_y"] for c in con_mcq] == [1, 2]
    assert all(c["loai_nhom"] == "GROUP_MCQ" for c in con_mcq)


def test_reader_excel_bao_loi_nhom_khong_hop_le() -> None:
    from core.ingestion import reader

    raw_loi = _tao_excel_bytes(
        [
            ["MaNhom", "ThuTuY", "LoaiCau", "NoiDung", "A", "B", "C", "D", "DapAn", "Chuong", "Bloom"],
            # Con mồ côi (thiếu Cha)
            ["ORPHAN", 1, "ESSAY", "Ý con không có cha", "", "", "", "", "DA", 1, 1],
            # Cha không có con
            ["EMPTY", "", "GROUP_ESSAY", "Đề dẫn không có ý con", "", "", "", "", "", 1, 1],
            # Trộn MCQ và ESSAY
            ["MIX", "", "GROUP_MCQ", "Ngữ liệu trộn", "", "", "", "", "", 1, 1],
            ["MIX", 1, "MCQ", "Câu MCQ", "a", "b", "c", "d", "A", 1, 1],
            ["MIX", 2, "ESSAY", "Câu tự luận lạc loài", "", "", "", "", "DA", 1, 2],
        ]
    )
    ds, loi = reader.doc_excel_upload(raw_loi)
    assert ds == []
    assert len(loi) >= 3
    noi_loi = " | ".join(loi)
    assert "ORPHAN" in noi_loi
    assert "EMPTY" in noi_loi
    assert "MIX" in noi_loi


def test_luu_nhieu_cau_nhom_cha_con_embed_ngu_canh_va_hash_khong_dung(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from core.clean import clean_question
    from core.ingestion import import_data

    embedded_texts: list[str] = []
    inserted_calls: list[dict[str, Any]] = []
    next_id = 100

    def _fake_embed_many(texts: list[str]) -> np.ndarray:
        embedded_texts.extend(texts)
        return np.ones((len(texts), db.VECTOR_DIM), dtype=np.float32)

    def _fake_insert(
        ma_chuong: int,
        ma_muc_do: int,
        noi_dung: str,
        ma_bam: str,
        vector: np.ndarray | None,
        ten_model: str | None,
        dap_an: dict[str, Any] | None = None,
        *,
        ma_cau_cha: int | None = None,
        thu_tu_y: int | None = None,
    ) -> int:
        nonlocal next_id
        next_id += 1
        inserted_calls.append(
            {
                "id": next_id,
                "ma_chuong": ma_chuong,
                "ma_muc_do": ma_muc_do,
                "noi_dung": noi_dung,
                "ma_bam": ma_bam,
                "vector": vector,
                "ten_model": ten_model,
                "dap_an": dap_an,
                "ma_cau_cha": ma_cau_cha,
                "thu_tu_y": thu_tu_y,
            }
        )
        return next_id

    monkeypatch.setattr(import_data, "subject_exists", lambda _: True)
    monkeypatch.setattr(import_data, "find_by_hash", lambda *a, **k: None)
    monkeypatch.setattr(import_data, "find_or_create_chapter", lambda _m, ch: int(ch))
    monkeypatch.setattr(import_data, "embed_many", _fake_embed_many)
    monkeypatch.setattr(import_data, "insert_question", _fake_insert)

    danh_sach = [
        # Câu đơn: giữ nguyên hash cũ
        {"noi_dung": "Stack là gì?", "chuong": 1, "bloom": 1, "loai_cau": "ESSAY", "dap_an": "LIFO"},
        # Nhóm 1
        {"ma_nhom": "G1", "loai_cau": "GROUP_ESSAY", "noi_dung": "Cho thuật toán QuickSort."},
        {"ma_nhom": "G1", "thu_tu_y": 1, "loai_cau": "ESSAY", "noi_dung": "Đánh giá độ phức tạp.", "chuong": 2, "bloom": 3, "clo": "CLO2", "trong_so": 1.5, "dap_an": "O(n log n)"},
        # Nhóm 2: cùng câu chữ ý con nhưng khác đề dẫn Cha -> không được trùng hash!
        {"ma_nhom": "G2", "loai_cau": "GROUP_ESSAY", "noi_dung": "Cho thuật toán MergeSort."},
        {"ma_nhom": "G2", "thu_tu_y": 1, "loai_cau": "ESSAY", "noi_dung": "Đánh giá độ phức tạp.", "chuong": 2, "bloom": 3, "clo": "CLO2", "dap_an": "O(n log n)"},
    ]

    kq = import_data.luu_nhieu_cau(danh_sach, "DSA")
    assert kq["loi"] == []
    assert kq["tong"] == 3  # 1 câu đơn + 2 ý con (không đếm 2 dòng Cha)
    assert kq["da_luu"] == 3
    assert kq["trung_hash"] == 0

    # Không embed dòng Cha; chỉ embed câu đơn và chuỗi ngữ cảnh của 2 ý con
    assert embedded_texts == [
        "Stack là gì?",
        "Cho thuật toán QuickSort.\nĐánh giá độ phức tạp.",
        "Cho thuật toán MergeSort.\nĐánh giá độ phức tạp.",
    ]

    # Câu đơn giữ nguyên ma_bam cũ
    don = next(x for x in inserted_calls if x["noi_dung"] == "Stack là gì?")
    assert don["ma_bam"] == clean_question("Stack là gì?")["content_hash"]
    assert don["ma_cau_cha"] is None

    # 2 dòng Cha có vector=None, ten_model=None; 2 ý con lưu nguyên văn riêng & gắn đúng ma_cau_cha
    cac_cha = [x for x in inserted_calls if x["dap_an"]["loai_cau"] == "GROUP_ESSAY"]
    cac_con = [x for x in inserted_calls if x["ma_cau_cha"] is not None]
    assert len(cac_cha) == 2 and len(cac_con) == 2
    assert all(c["vector"] is None and c["ten_model"] is None for c in cac_cha)
    assert all(c["noi_dung"] == "Đánh giá độ phức tạp." for c in cac_con)
    assert cac_con[0]["ma_bam"] != cac_con[1]["ma_bam"]
    assert cac_con[0]["ma_cau_cha"] == cac_cha[0]["id"]
    assert cac_con[1]["ma_cau_cha"] == cac_cha[1]["id"]
    assert cac_con[0]["dap_an"]["trong_so"] == 1.5


def test_routes_m1_xem_truoc_excel_nhom_cha_con_truyen_ngu_canh_sts(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import io

    from fastapi import UploadFile

    from api import routes_m1
    from core.sts_processing import sts

    raw = _tao_excel_bytes(
        [
            ["MaNhom", "ThuTuY", "LoaiCau", "NoiDung", "DapAn", "Chuong", "Bloom"],
            ["TL01", "", "GROUP_ESSAY", "Cho thuật toán QuickSort.", "", 2, ""],
            ["TL01", 1, "ESSAY", "Đánh giá độ phức tạp.", "O(n log n)", 2, 3],
        ]
    )
    sts_calls: list[tuple[str, str]] = []

    def _fake_sts(noi_dung: str, *_a: Any, **kw: Any) -> sts.KetQuaKiemTra:
        sts_calls.append((noi_dung, str(kw.get("noi_dung_cha") or "")))
        return sts.KetQuaKiemTra(
            ket_luan=sts.MOI,
            trung_hash=False,
            thuat_toan=sts.THUAT_TOAN_COSINE,
            diem_cao_nhat=0.1,
            ung_vien=[],
            noi_dung_da_lam_sach=noi_dung,
        )

    monkeypatch.setattr(routes_m1.sts, "kiem_tra_trung", _fake_sts)
    upload = UploadFile(filename="nhom.xlsx", file=io.BytesIO(raw))
    res = routes_m1.xem_truoc_file_import(upload, ma_mon_hoc="DSA", kiem_tra_sts=True)
    assert res["loi_doc_file"] == []
    assert sts_calls == [("Đánh giá độ phức tạp.", "Cho thuật toán QuickSort.")]
    assert len(res["danh_sach"]) == 2
    assert res["danh_sach"][0]["cau_hoi"]["loai_cau"] == "GROUP_ESSAY"
    assert res["danh_sach"][0]["kiem_tra_sts"] is None
    assert res["danh_sach"][1]["kiem_tra_sts"]["ket_luan"] == sts.MOI






