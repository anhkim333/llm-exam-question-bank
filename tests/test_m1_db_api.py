from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any, Self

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
        rowcount: int = 1,
    ) -> None:
        self.calls: list[tuple[str, Any]] = []
        self._fetchone_values = list(fetchone_values or [])
        self._fetchall_values = list(fetchall_values or [])
        self._raise_on_execute = raise_on_execute
        self.rowcount = rowcount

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

    monkeypatch.setattr(routes_m1.db, "subject_exists", lambda _: True)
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


def test_schema_cau_hoi_nhieu_y_trong_init_db() -> None:
    from pathlib import Path

    root = Path(__file__).resolve().parent.parent
    init_sql = (root / "database" / "init_db.sql").read_text(encoding="utf-8")
    assert "ma_cau_cha" in init_sql
    assert "thu_tu_y" in init_sql
    assert "REFERENCES cau_hoi(ma_cau_hoi) ON DELETE CASCADE" in init_sql
    assert "CREATE INDEX IF NOT EXISTS idx_cau_hoi_cha" in init_sql
    assert "WHERE ma_cau_cha IS NOT NULL" in init_sql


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

    def _fake_insert_group(
        ma_mon_hoc: str,
        ban_ghi_cha: dict[str, Any],
        ds_con: list[dict[str, Any]],
    ) -> dict[str, Any]:
        nonlocal next_id
        next_id += 1
        ma_cha = next_id
        ma_ch_cha = int(ban_ghi_cha["chuong"])
        inserted_calls.append(
            {
                "id": ma_cha,
                "ma_chuong": ma_ch_cha,
                "ma_muc_do": ban_ghi_cha["ma_muc_do"],
                "noi_dung": ban_ghi_cha["noi_dung"],
                "ma_bam": ban_ghi_cha["ma_bam"],
                "vector": None,
                "ten_model": None,
                "dap_an": ban_ghi_cha["dap_an"],
                "ma_cau_cha": None,
                "thu_tu_y": None,
            }
        )
        cac_ma_con: list[int] = []
        for idx_c, con in enumerate(ds_con, start=1):
            next_id += 1
            ma_con = next_id
            cac_ma_con.append(ma_con)
            inserted_calls.append(
                {
                    "id": ma_con,
                    "ma_chuong": int(con["chuong"]),
                    "ma_muc_do": con["ma_muc_do"],
                    "noi_dung": con["noi_dung"],
                    "ma_bam": con["ma_bam"],
                    "vector": con["vector"],
                    "ten_model": con.get("ten_model"),
                    "dap_an": con["dap_an"],
                    "ma_cau_cha": ma_cha,
                    "thu_tu_y": con.get("thu_tu_y", idx_c),
                }
            )
        return {"ma_cau_cha": ma_cha, "cac_ma_con": cac_ma_con}

    monkeypatch.setattr(import_data, "subject_exists", lambda _: True)
    monkeypatch.setattr(import_data, "find_by_hash", lambda *a, **k: None)
    monkeypatch.setattr(import_data, "find_or_create_chapter", lambda _m, ch: int(ch))
    monkeypatch.setattr(import_data, "embed_many", _fake_embed_many)
    monkeypatch.setattr(import_data, "insert_question", _fake_insert)
    monkeypatch.setattr(import_data, "insert_question_group", _fake_insert_group)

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

    # Không embed dòng Cha; chỉ embed câu đơn và chuỗi ngữ cảnh (Con | Cha, 1 dòng) của 2 ý con
    assert embedded_texts == [
        "Stack là gì?",
        "Đánh giá độ phức tạp. | Cho thuật toán QuickSort.",
        "Đánh giá độ phức tạp. | Cho thuật toán MergeSort.",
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

    monkeypatch.setattr(routes_m1.db, "subject_exists", lambda _: True)
    monkeypatch.setattr(routes_m1.sts, "kiem_tra_trung", _fake_sts)
    upload = UploadFile(filename="nhom.xlsx", file=io.BytesIO(raw))
    res = routes_m1.xem_truoc_file_import(upload, ma_mon_hoc="DSA", kiem_tra_sts=True)
    assert res["loi_doc_file"] == []
    assert sts_calls == [("Đánh giá độ phức tạp.", "Cho thuật toán QuickSort.")]
    assert len(res["danh_sach"]) == 2
    assert res["danh_sach"][0]["cau_hoi"]["loai_cau"] == "GROUP_ESSAY"
    assert res["danh_sach"][0]["kiem_tra_sts"] is None
    assert res["danh_sach"][1]["kiem_tra_sts"]["ket_luan"] == sts.MOI


def test_routes_m1_kiem_tra_trung_truyen_noi_dung_cha_va_ma_cau_cha_bo_qua(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from api import routes_m1
    from api.schemas import KiemTraTrungRequest
    from core.sts_processing import sts

    ghi_nhan: dict[str, Any] = {}

    def _fake_sts(noi_dung: str, ma_mon: str, **kw: Any) -> sts.KetQuaKiemTra:
        ghi_nhan.update({"noi_dung": noi_dung, "ma_mon": ma_mon, **kw})
        return sts.KetQuaKiemTra(
            ket_luan=sts.MOI,
            trung_hash=False,
            thuat_toan=sts.THUAT_TOAN_COSINE,
            diem_cao_nhat=0.2,
            ung_vien=[],
            noi_dung_da_lam_sach=noi_dung,
        )

    monkeypatch.setattr(routes_m1.sts, "kiem_tra_trung", _fake_sts)
    req = KiemTraTrungRequest(
        ma_mon_hoc="DSA",
        noi_dung="Đánh giá độ phức tạp không gian.",
        noi_dung_cha="Cho thuật toán QuickSort.",
        ma_cau_cha_bo_qua=20,
    )
    res = routes_m1.kiem_tra_trung_cau_hoi(req)
    assert res["ket_luan"] == sts.MOI
    assert ghi_nhan["noi_dung_cha"] == "Cho thuật toán QuickSort."
    assert ghi_nhan["ma_cau_cha_bo_qua"] == 20


def test_api_nhap_tay_ho_tro_nhom_group_essay_nhieu_y_chum_va_group_mcq(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from pydantic import ValidationError

    from api import routes_m1
    from api.schemas import CauHoiPayload
    from core.ingestion import import_data

    # 1. Schema validation: chấp nhận GROUP_ESSAY (nhiều ý / chùm) & GROUP_MCQ, vẫn chặn sai
    payload_chum = CauHoiPayload.model_validate(
        {
            "ma_mon_hoc": "DSA",
            "noi_dung": "Cho tình huống hệ thống quản lý thư viện số.",
            "chuong": 2,
            "bloom": 3,
            "loai_cau": "GROUP_ESSAY",
            "kieu_hien_thi": "chum",
            "cac_y_con": [
                {"noi_dung": "Thiết kế cấu trúc dữ liệu phù hợp.", "dap_an": "Dùng B-Tree.", "trong_so": 1.5},
                {"noi_dung": "Phân tích độ phức tạp tìm kiếm.", "bloom": 4, "dap_an": "O(log n).", "trong_so": 1.0},
            ],
        }
    )
    assert payload_chum.loai_cau == "GROUP_ESSAY"
    assert payload_chum.kieu_hien_thi == "chum"
    assert len(payload_chum.cac_y_con) == 2

    with pytest.raises(ValidationError):
        CauHoiPayload.model_validate(
            {
                "ma_mon_hoc": "DSA",
                "noi_dung": "Đề dẫn không có ý con",
                "chuong": 1,
                "bloom": 1,
                "loai_cau": "GROUP_ESSAY",
                "cac_y_con": [],
            }
        )

    # 2. luu_mot_cau câu đơn: embed chuỗi 1 dòng, giữ nguyên JSON trả về cũ
    embedded_single: list[str] = []
    monkeypatch.setattr(import_data, "find_by_hash", lambda *a, **k: None)
    monkeypatch.setattr(import_data, "find_or_create_chapter", lambda *a, **k: 1)
    monkeypatch.setattr(
        import_data,
        "embed_one",
        lambda t: (embedded_single.append(t), np.ones(db.VECTOR_DIM, dtype=np.float32))[1],
    )
    monkeypatch.setattr(import_data, "insert_question", lambda *a, **k: 77)

    kq_don = routes_m1.them_mot_cau_hoi(
        CauHoiPayload(
            ma_mon_hoc="DSA",
            noi_dung="Cho đoạn mã:\nint x = 1;\nGiá trị x là?",
            chuong=1,
            bloom=1,
            loai_cau="ESSAY",
            dap_an="1",
        )
    )
    assert kq_don == {"trang_thai": "DA_LUU", "ma_cau_hoi": 77}
    assert embedded_single == ["Cho đoạn mã: int x = 1; Giá trị x là?"]

    # 3. luu_mot_cau nhóm GROUP_ESSAY (kieu_hien_thi='chum'): gọi insert_question_group trong 1 transaction
    group_calls: list[dict[str, Any]] = []

    def _fake_insert_group(
        ma_mon: str,
        ban_ghi_cha: dict[str, Any],
        ds_con: list[dict[str, Any]],
    ) -> dict[str, Any]:
        group_calls.append({"ma_mon": ma_mon, "cha": ban_ghi_cha, "con": ds_con})
        return {"ma_cau_cha": 200, "cac_ma_con": [201, 202]}

    monkeypatch.setattr(import_data, "subject_exists", lambda _: True)
    monkeypatch.setattr(
        import_data,
        "embed_many",
        lambda texts: np.ones((len(texts), db.VECTOR_DIM), dtype=np.float32),
    )
    monkeypatch.setattr(import_data, "insert_question_group", _fake_insert_group)

    kq_chum = routes_m1.them_mot_cau_hoi(payload_chum)
    assert kq_chum["trang_thai"] == "DA_LUU"
    assert kq_chum["ma_cau_hoi"] == 200
    assert kq_chum["ma_cau_cha"] == 200
    assert kq_chum["cac_ma_con"] == [201, 202]
    assert len(group_calls) == 1
    assert group_calls[0]["cha"]["dap_an"] == {
        "loai_cau": "GROUP_ESSAY",
        "kieu_hien_thi": "chum",
    }
    assert [c["thu_tu_y"] for c in group_calls[0]["con"]] == [1, 2]

    # 4. db.insert_question_group rollback toàn bộ transaction nếu ý con thứ 2 bị lỗi
    class _FakeTxConn:
        def __init__(self) -> None:
            self.committed = False
            self.rolled_back = False
            self._insert_count = 0

        def __enter__(self) -> Self:
            return self

        def __exit__(self, exc_type: type[BaseException] | None, *_a: object) -> None:
            if exc_type is None:
                self.committed = True
            else:
                self.rolled_back = True

        def cursor(self) -> Any:
            conn_ref = self

            class _Cur:
                def __init__(self) -> None:
                    self._last_sql = ""

                def __enter__(self) -> Self:
                    return self

                def __exit__(self, *_a: object) -> None:
                    return None

                def execute(self, sql: str, params: Any = None) -> None:
                    self._last_sql = sql
                    if "INSERT INTO cau_hoi" in sql:
                        conn_ref._insert_count += 1
                        if conn_ref._insert_count == 3:
                            raise psycopg2.IntegrityError("child 2 failed")

                def fetchone(self) -> Any:
                    if "SELECT ch.ma_cau_hoi" in self._last_sql:
                        return None
                    return (100 + conn_ref._insert_count,)

            return _Cur()

        def close(self) -> None:
            return None

    fake_conn = _FakeTxConn()
    monkeypatch.setattr(db, "get_connection", lambda: fake_conn)
    vec = np.ones(db.VECTOR_DIM, dtype=np.float32)
    with pytest.raises(psycopg2.IntegrityError):
        db.insert_question_group(
            "DSA",
            {
                "chuong": "1",
                "ma_muc_do": 1,
                "noi_dung": "Đề dẫn cha",
                "ma_bam": "a" * 64,
                "dap_an": {"loai_cau": "GROUP_ESSAY", "kieu_hien_thi": "chum"},
            },
            [
                {
                    "chuong": "1",
                    "ma_muc_do": 2,
                    "noi_dung": "Ý con 1",
                    "ma_bam": "b" * 64,
                    "vector": vec,
                    "ten_model": "m",
                    "dap_an": {"loai_cau": "ESSAY"},
                    "thu_tu_y": 1,
                },
                {
                    "chuong": "1",
                    "ma_muc_do": 3,
                    "noi_dung": "Ý con 2 lỗi",
                    "ma_bam": "c" * 64,
                    "vector": vec,
                    "ten_model": "m",
                    "dap_an": {"loai_cau": "ESSAY"},
                    "thu_tu_y": 2,
                },
            ],
        )
    assert fake_conn.rolled_back is True
    assert fake_conn.committed is False


def test_import_excel_kieu_hien_thi_chum_va_luu_ca_hai_truong_hop_co_va_khong_co_dong_cha(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from core.ingestion import import_data, reader

    # 1. Đọc Excel có cột KieuHienThi='chum' và LoaiCau='TULUAN_CHUM'
    raw = _tao_excel_bytes(
        [
            ["MaNhom", "ThuTuY", "LoaiCau", "KieuHienThi", "NoiDung", "DapAn", "Chuong", "Bloom", "CLO"],
            ["CHUM1", "", "GROUP_ESSAY", "chum", "Cho tình huống mạng LAN công ty A.", "", 2, "", ""],
            ["CHUM1", 1, "ESSAY", "", "Phân chia địa chỉ IP theo từng phòng ban.", "HD 1", 2, 3, "CLO2"],
            ["CHUM1", 2, "ESSAY", "", "Đề xuất giải pháp bảo mật VLAN.", "HD 2", 2, 4, "CLO3"],
            ["CHUM2", "", "TULUAN_CHUM", "", "Cho lược đồ CSDL bán hàng.", "", 3, "", ""],
            ["CHUM2", 1, "ESSAY", "", "Viết câu truy vấn SQL tìm khách hàng VIP.", "SELECT...", 3, 3, "CLO2"],
        ]
    )
    ds, loi = reader.doc_excel_upload(raw)
    assert not loi
    cha1 = next(x for x in ds if x.get("ma_nhom") == "CHUM1" and x["loai_cau"] == "GROUP_ESSAY")
    con1 = [x for x in ds if x.get("ma_nhom") == "CHUM1" and x["loai_cau"] == "ESSAY"]
    assert cha1["kieu_hien_thi"] == "chum"
    assert all(c["kieu_hien_thi"] == "chum" for c in con1)
    cha2 = next(x for x in ds if x.get("ma_nhom") == "CHUM2" and x["loai_cau"] == "GROUP_ESSAY")
    assert cha2["kieu_hien_thi"] == "chum"

    # 2. luu_nhieu_cau nguyên tử qua insert_question_group:
    #    (a) gửi đủ Cha + Con -> lưu trọn khối;
    #    (b) chỉ gửi đủ các Con kèm metadata noi_dung_cha ở chương khác -> dựng Cha ảo độc lập, KHÔNG nối vào Cha cũ;
    #    (c) trùng Đề dẫn Cha ở cùng chương -> từ chối trọn khối, không nối thêm ý con vào Cha cũ.
    kho_theo_hash: dict[str, dict[str, Any]] = {}
    kho_cha_theo_chuong_hash: dict[tuple[int, str], int] = {}
    cha_tao_moi: list[dict[str, Any]] = []
    con_tao_moi: list[dict[str, Any]] = []
    next_id = 300

    def _fake_find_hash(ma_bam: str, *_a: Any) -> dict[str, Any] | None:
        return kho_theo_hash.get(ma_bam)

    def _fake_insert_group(
        _ma_mon: str,
        ban_ghi_cha: dict[str, Any],
        ds_con: list[dict[str, Any]],
    ) -> dict[str, Any]:
        nonlocal next_id
        ma_ch_cha = int(ban_ghi_cha["chuong"])
        khoa_cha = (ma_ch_cha, ban_ghi_cha["ma_bam"])
        if khoa_cha in kho_cha_theo_chuong_hash:
            raise ValueError(
                f"Đề dẫn Cha bị trùng mã băm với một nhóm câu hỏi đang hoạt động trong cùng chương (#{kho_cha_theo_chuong_hash[khoa_cha]})."
            )
        next_id += 1
        ma_cha = next_id
        rec_cha = {
            "ma_cau_hoi": ma_cha,
            "ma_chuong": ma_ch_cha,
            "noi_dung": ban_ghi_cha["noi_dung"],
            "ma_bam": ban_ghi_cha["ma_bam"],
            "dap_an": ban_ghi_cha["dap_an"],
            "ma_cau_cha": None,
            "thu_tu_y": None,
        }
        kho_cha_theo_chuong_hash[khoa_cha] = ma_cha
        cha_tao_moi.append(rec_cha)

        cac_ma_con: list[int] = []
        for con in ds_con:
            next_id += 1
            rec_con = {
                "ma_cau_hoi": next_id,
                "ma_chuong": int(con["chuong"]),
                "noi_dung": con["noi_dung"],
                "ma_bam": con["ma_bam"],
                "dap_an": con["dap_an"],
                "ma_cau_cha": ma_cha,
                "thu_tu_y": con.get("thu_tu_y"),
            }
            kho_theo_hash[con["ma_bam"]] = rec_con
            con_tao_moi.append(rec_con)
            cac_ma_con.append(next_id)
        return {"ma_cau_cha": ma_cha, "cac_ma_con": cac_ma_con}

    monkeypatch.setattr(import_data, "subject_exists", lambda _: True)
    monkeypatch.setattr(import_data, "find_by_hash", _fake_find_hash)
    monkeypatch.setattr(import_data, "find_or_create_chapter", lambda _m, ch: int(ch))
    monkeypatch.setattr(
        import_data,
        "embed_many",
        lambda texts: np.ones((len(texts), db.VECTOR_DIM), dtype=np.float32),
    )
    monkeypatch.setattr(import_data, "insert_question_group", _fake_insert_group)

    # (a) Gửi trọn gói dòng Cha + 2 ý con của CHUM1 ở chương 2
    kq_a = import_data.luu_nhieu_cau([cha1, *con1], "DSA")
    assert kq_a["loi"] == [] and kq_a["da_luu"] == 2
    assert len(cha_tao_moi) == 1 and len(con_tao_moi) == 2
    assert cha_tao_moi[0]["dap_an"] == {"loai_cau": "GROUP_ESSAY", "kieu_hien_thi": "chum"}

    # (b) Cùng Đề dẫn Cha trong cùng chương 2 nhưng ý con mới -> từ chối, KHÔNG nối thêm vào Cha cũ
    con_moi_cung_chuong = {
        **con1[0],
        "noi_dung": "Thiết kế chính sách tường lửa cho mạng LAN trên.",
    }
    kq_cung_ch = import_data.luu_nhieu_cau([cha1, con_moi_cung_chuong], "DSA")
    assert kq_cung_ch["da_luu"] == 0 and len(kq_cung_ch["loi"]) == 1
    assert len(cha_tao_moi) == 1 and len(con_tao_moi) == 2

    # (c) Chỉ gửi ý con kèm metadata noi_dung_cha ở chương khác (chương 4) -> tạo nhóm Cha mới độc lập
    con_khac_chuong = {
        **con1[0],
        "chuong": "4",
        "noi_dung": "Phân tích thông lượng định tuyến liên VLAN.",
    }
    kq_khac_ch = import_data.luu_nhieu_cau([con_khac_chuong], "DSA")
    assert kq_khac_ch["loi"] == [] and kq_khac_ch["da_luu"] == 1
    assert len(cha_tao_moi) == 2 and len(con_tao_moi) == 3
    assert cha_tao_moi[1]["ma_cau_hoi"] != cha_tao_moi[0]["ma_cau_hoi"]
    assert con_tao_moi[2]["ma_cau_cha"] == cha_tao_moi[1]["ma_cau_hoi"]


def test_db_list_questions_phan_trang_don_vi_goc_va_nap_du_y_con(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    cur = _FakeCursor(
        fetchone_values=[(5, 7)],
        fetchall_values=[
            [
                (
                    20,
                    "DSA",
                    1,
                    1,
                    "Chương 1",
                    2,
                    "Thông hiểu",
                    "CLO1",
                    "MCQ",
                    "",
                    "Cho các nhận định:\nI. A\nII. B\nChọn đáp án đúng?",
                    {
                        "loai_cau": "MCQ",
                        "clo": "CLO1",
                        "dap_an_dung": "B",
                        "lua_chon": {"A": "I", "B": "II", "C": "I và II", "D": "Không có"},
                    },
                    "2026-01-02T00:00:00+00:00",
                ),
                (
                    10,
                    "DSA",
                    2,
                    2,
                    "Chương 2",
                    1,
                    "Nhận biết",
                    "",
                    "GROUP_ESSAY",
                    "chum",
                    "Cho lược đồ CSDL thư viện UNETI:",
                    {"loai_cau": "GROUP_ESSAY", "kieu_hien_thi": "chum"},
                    "2026-01-01T00:00:00+00:00",
                ),
            ],
            [
                (
                    11,
                    10,
                    1,
                    "DSA",
                    2,
                    2,
                    "Chương 2",
                    3,
                    "Vận dụng",
                    "CLO2",
                    "ESSAY",
                    "Viết truy vấn đại số quan hệ dùng ⋈.",
                    {"loai_cau": "ESSAY", "clo": "CLO2", "dap_an_dung": "R ⋈ S", "trong_so": 1.5},
                ),
                (
                    12,
                    10,
                    2,
                    "DSA",
                    2,
                    2,
                    "Chương 2",
                    4,
                    "Vận dụng cao",
                    "CLO3",
                    "ESSAY",
                    "Tối ưu câu truy vấn trên.",
                    {"loai_cau": "ESSAY", "clo": "CLO3", "dap_an_dung": "Tạo chỉ mục"},
                ),
            ],
        ],
    )
    _patch_cursor(monkeypatch, cur)

    kq = db.list_questions("  dsa ", trang=2, kich_thuoc_trang=2)
    assert len(cur.calls) == 3

    sql_count, params_count = cur.calls[0]
    assert "ch.ma_cau_cha IS NULL" in sql_count
    assert params_count == ["DSA"]

    sql_page, params_page = cur.calls[1]
    assert "ch.ma_cau_cha IS NULL" in sql_page
    assert "ORDER BY ch.ma_cau_hoi DESC" in sql_page
    assert "LIMIT %s OFFSET %s" in sql_page
    assert params_page == ["DSA", 2, 2]

    sql_children, params_children = cur.calls[2]
    assert "con.ma_cau_cha = ANY(%s)" in sql_children
    assert "thu_tu_y" in sql_children
    assert params_children == ([10],)

    assert kq["tong_don_vi"] == 5
    assert kq["tong_cau_hoi"] == 7
    assert kq["trang"] == 2
    assert kq["kich_thuoc_trang"] == 2
    assert kq["tong_trang"] == 3
    assert len(kq["danh_sach"]) == 2

    don = kq["danh_sach"][0]
    assert don["ma_cau_hoi"] == 20
    assert don["la_nhom"] is False
    assert don["noi_dung"] == "Cho các nhận định:\nI. A\nII. B\nChọn đáp án đúng?"
    assert don["cac_y_con"] == []

    nhom = kq["danh_sach"][1]
    assert nhom["ma_cau_hoi"] == 10
    assert nhom["la_nhom"] is True
    assert nhom["loai_cau"] == "GROUP_ESSAY"
    assert nhom["kieu_hien_thi"] == "chum"
    assert [c["ma_cau_hoi"] for c in nhom["cac_y_con"]] == [11, 12]
    assert [c["thu_tu_y"] for c in nhom["cac_y_con"]] == [1, 2]

    cur_rong = _FakeCursor(fetchone_values=[(0, 0)])
    _patch_cursor(monkeypatch, cur_rong)
    kq_rong = db.list_questions("DSA")
    assert len(cur_rong.calls) == 1
    assert kq_rong["tong_don_vi"] == 0
    assert kq_rong["tong_cau_hoi"] == 0
    assert kq_rong["tong_trang"] == 0
    assert kq_rong["danh_sach"] == []


def test_db_list_questions_loc_loai_cau_tach_group_essay_nhieu_y_va_chum(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    cac_loai = [
        ("mcq", "= 'MCQ'", None),
        ("ESSAY", "= 'ESSAY'", None),
        ("GROUP_MCQ", "= 'GROUP_MCQ'", None),
        ("GROUP_ESSAY", "= 'GROUP_ESSAY'", None),
        ("GROUP_ESSAY_NHIEU_Y", "= 'GROUP_ESSAY'", "<> 'chum'"),
        ("group_essay_chum", "= 'GROUP_ESSAY'", "= 'chum'"),
    ]
    for loai_vao, ky_vong_loai, ky_vong_kieu in cac_loai:
        cur = _FakeCursor(fetchone_values=[(0, 0)])
        _patch_cursor(monkeypatch, cur)
        db.list_questions("DSA", loai_cau=loai_vao)
        sql_count = cur.calls[0][0]
        assert ky_vong_loai in sql_count
        if ky_vong_kieu is None:
            assert "kieu_hien_thi" not in sql_count
        else:
            assert "kieu_hien_thi" in sql_count
            assert ky_vong_kieu in sql_count

    cur_loi = _FakeCursor()
    _patch_cursor(monkeypatch, cur_loi)
    with pytest.raises(ValueError, match="loai_cau"):
        db.list_questions("DSA", loai_cau="KHONG_HOP_LE")
    assert cur_loi.calls == []


def test_db_list_questions_loc_bloom_chuong_va_tu_khoa_ky_hieu_tran_escape_ilike(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    cur_sym = _FakeCursor(fetchone_values=[(0, 0)])
    _patch_cursor(monkeypatch, cur_sym)
    db.list_questions("DSA", ma_chuong=2, bloom=3, tu_khoa="⋈")

    sql_sym, params_sym = cur_sym.calls[0]
    # Quy tắc Bloom chuẩn trên khối Cha-Con:
    # Câu đơn lọc ch.ma_muc_do = %s; dòng Cha CHỈ lọc qua EXISTS trên ý con (không lấy ch.ma_muc_do của dòng Cha)
    assert "NOT IN ('GROUP_ESSAY', 'GROUP_MCQ') AND ch.ma_muc_do = %s" in sql_sym
    assert "IN ('GROUP_ESSAY', 'GROUP_MCQ') AND EXISTS" in sql_sym
    assert "con.ma_muc_do = %s" in sql_sym
    assert "ch.ma_chuong = %s" in sql_sym
    assert "con.ma_chuong = %s" in sql_sym
    assert "ILIKE %s ESCAPE '\\'" in sql_sym
    assert "con.noi_dung ILIKE %s ESCAPE '\\'" in sql_sym
    assert params_sym == ["DSA", 2, 2, 3, 3, "%⋈%", "%⋈%"]

    cur_esc = _FakeCursor(fetchone_values=[(0, 0)])
    _patch_cursor(monkeypatch, cur_esc)
    db.list_questions("DSA", tu_khoa="100% O(n_1)\\x")
    _, params_esc = cur_esc.calls[0]
    assert params_esc == ["DSA", "%100\\% O(n\\_1)\\\\x%", "%100\\% O(n\\_1)\\\\x%"]


def test_api_get_cau_hoi_tra_json_chuan_va_kiem_tra_bien_tham_so(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from fastapi.testclient import TestClient

    from api import main as main_mod
    from api import routes_m1

    client = TestClient(main_mod.app, raise_server_exceptions=False)

    assert client.get("/api/cau-hoi").status_code == 422
    assert client.get("/api/cau-hoi?ma_mon_hoc=DSA&kich_thuoc_trang=51").status_code == 422
    assert client.get("/api/cau-hoi?ma_mon_hoc=DSA&trang=0").status_code == 422
    assert client.get("/api/cau-hoi?ma_mon_hoc=DSA&bloom=7").status_code == 422
    assert client.get("/api/cau-hoi?ma_mon_hoc=%20%20%20").status_code == 400

    ghi_nhan: dict[str, Any] = {}

    def _fake_list_questions(ma_mon_hoc: str, **kw: Any) -> dict[str, Any]:
        ghi_nhan.update({"ma_mon_hoc": ma_mon_hoc, **kw})
        if kw.get("loai_cau") == "SAI":
            raise ValueError("loai_cau không hợp lệ.")
        return {
            "tong_don_vi": 2,
            "tong_cau_hoi": 3,
            "trang": 1,
            "kich_thuoc_trang": 20,
            "tong_trang": 1,
            "danh_sach": [
                {
                    "ma_cau_hoi": 20,
                    "la_nhom": False,
                    "ma_mon_hoc": "DSA",
                    "ma_chuong": 1,
                    "thu_tu_chuong": 1,
                    "ten_chuong": "Chương 1",
                    "ma_muc_do": 2,
                    "ten_muc_do": "Thông hiểu",
                    "clo": "CLO1",
                    "loai_cau": "MCQ",
                    "kieu_hien_thi": "",
                    "noi_dung": "Dòng 1\nDòng 2",
                    "dap_an": {
                        "loai_cau": "MCQ",
                        "clo": "CLO1",
                        "dap_an_dung": "A",
                        "lua_chon": {"A": "Đúng", "B": "Sai", "C": "Khác", "D": "Cả hai"},
                        "trong_so": 1.0,
                    },
                    "ngay_tao": "2026-01-02T00:00:00+00:00",
                    "cac_y_con": [],
                },
                {
                    "ma_cau_hoi": 10,
                    "la_nhom": True,
                    "ma_mon_hoc": "DSA",
                    "ma_chuong": 2,
                    "thu_tu_chuong": 2,
                    "ten_chuong": "Chương 2",
                    "ma_muc_do": 1,
                    "ten_muc_do": "Nhận biết",
                    "clo": "",
                    "loai_cau": "GROUP_ESSAY",
                    "kieu_hien_thi": "chum",
                    "noi_dung": "Đề dẫn chùm",
                    "dap_an": {"loai_cau": "GROUP_ESSAY", "kieu_hien_thi": "chum"},
                    "ngay_tao": "2026-01-01T00:00:00+00:00",
                    "cac_y_con": [
                        {
                            "ma_cau_hoi": 11,
                            "ma_cau_cha": 10,
                            "thu_tu_y": 1,
                            "ma_mon_hoc": "DSA",
                            "ma_chuong": 2,
                            "thu_tu_chuong": 2,
                            "ten_chuong": "Chương 2",
                            "ma_muc_do": 3,
                            "ten_muc_do": "Vận dụng",
                            "clo": "CLO2",
                            "loai_cau": "ESSAY",
                            "noi_dung": "Ý 1 dùng ∧",
                            "dap_an": {"loai_cau": "ESSAY", "dap_an_dung": "HD 1", "ma_cau_hoi_excel": "EX-01"},
                        },
                        {
                            "ma_cau_hoi": 12,
                            "ma_cau_cha": 10,
                            "thu_tu_y": 2,
                            "ma_mon_hoc": "DSA",
                            "ma_chuong": 2,
                            "thu_tu_chuong": 2,
                            "ten_chuong": "Chương 2",
                            "ma_muc_do": 4,
                            "ten_muc_do": "Vận dụng cao",
                            "clo": "CLO3",
                            "loai_cau": "ESSAY",
                            "noi_dung": "Ý 2",
                            "dap_an": {"loai_cau": "ESSAY", "dap_an_dung": "HD 2"},
                        },
                    ],
                },
            ],
        }

    monkeypatch.setattr(routes_m1.db, "list_questions", _fake_list_questions, raising=False)

    r_bad = client.get("/api/cau-hoi?ma_mon_hoc=DSA&loai_cau=SAI")
    assert r_bad.status_code == 400

    r_ok = client.get("/api/cau-hoi?ma_mon_hoc=DSA&chuong=2&bloom=3&loai_cau=GROUP_ESSAY_CHUM&tu_khoa=%E2%88%A7")
    assert r_ok.status_code == 200
    assert ghi_nhan["ma_chuong"] == 2
    assert ghi_nhan["bloom"] == 3
    assert ghi_nhan["loai_cau"] == "GROUP_ESSAY_CHUM"
    assert ghi_nhan["tu_khoa"] == "∧"

    data = r_ok.json()
    assert data["tong_don_vi"] == 2
    assert data["tong_cau_hoi"] == 3
    assert data["tong_trang"] == 1
    assert data["danh_sach"][0]["ma_hien_thi"] == "DSA-0020"
    assert data["danh_sach"][0]["lua_chon"]["A"] == "Đúng"
    assert data["danh_sach"][0]["dap_an_dung"] == "A"
    assert data["danh_sach"][1]["kieu_hien_thi"] == "chum"
    assert data["danh_sach"][1]["cac_y_con"][0]["ma_hien_thi"] == "EX-01"
    assert data["danh_sach"][1]["cac_y_con"][1]["ma_hien_thi"] == "DSA-0012"


def test_db_list_questions_tra_so_de_dang_dung_va_tuong_thich_fake_cursor(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    cur = _FakeCursor(
        fetchone_values=[(2, 3)],
        fetchall_values=[
            [
                (
                    20,
                    "DSA",
                    1,
                    1,
                    "Chương 1",
                    2,
                    "Thông hiểu",
                    "CLO1",
                    "MCQ",
                    "",
                    "Stack là gì?",
                    {"loai_cau": "MCQ", "dap_an_dung": "A", "lua_chon": {"A": "1", "B": "2", "C": "3", "D": "4"}},
                    "2026-01-02T00:00:00+00:00",
                    2,
                ),
                (
                    10,
                    "DSA",
                    2,
                    2,
                    "Chương 2",
                    1,
                    "Nhận biết",
                    "",
                    "GROUP_ESSAY",
                    "",
                    "Đề dẫn nhóm",
                    {"loai_cau": "GROUP_ESSAY"},
                    "2026-01-01T00:00:00+00:00",
                    3,
                ),
            ],
            [
                (
                    11,
                    10,
                    1,
                    "DSA",
                    2,
                    2,
                    "Chương 2",
                    2,
                    "Thông hiểu",
                    "CLO2",
                    "ESSAY",
                    "Ý 1",
                    {"loai_cau": "ESSAY", "dap_an_dung": "HD 1"},
                ),
            ],
        ],
    )
    _patch_cursor(monkeypatch, cur)

    kq = db.list_questions("DSA", trang=1, kich_thuoc_trang=20)
    assert len(cur.calls) == 3
    assert "chi_tiet_de_thi" in cur.calls[1][0]
    assert kq["danh_sach"][0]["so_de_dang_dung"] == 2
    assert kq["danh_sach"][1]["so_de_dang_dung"] == 3


def test_db_va_api_delete_cau_hoi_xoa_mem_don_nhom_va_chan_y_con(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from fastapi.testclient import TestClient

    from api import main as main_mod

    # 1. Xóa mềm câu đơn
    cur_don = _FakeCursor(fetchone_values=[(20, None, "MCQ", True)], rowcount=1)
    _patch_cursor(monkeypatch, cur_don)
    kq_don = db.soft_delete_question(20)
    assert kq_don == {"da_xoa": True, "ma_cau_hoi": 20, "la_nhom": False, "so_ban_ghi_an": 1}
    assert "UPDATE cau_hoi" in cur_don.calls[1][0]
    assert "DELETE FROM" not in cur_don.calls[1][0].upper()

    # 2. Xóa mềm khối nhóm (ẩn cả Cha và các ý con trong 1 lệnh UPDATE)
    cur_nhom = _FakeCursor(fetchone_values=[(10, None, "GROUP_ESSAY", True)], rowcount=3)
    _patch_cursor(monkeypatch, cur_nhom)
    kq_nhom = db.soft_delete_question(10)
    assert kq_nhom == {"da_xoa": True, "ma_cau_hoi": 10, "la_nhom": True, "so_ban_ghi_an": 3}
    assert "ma_cau_cha = %s" in cur_nhom.calls[1][0]

    # 3. Từ chối xóa lẻ ý con -> ValueError (API trả 400)
    cur_con = _FakeCursor(fetchone_values=[(11, 10, "ESSAY", True)])
    _patch_cursor(monkeypatch, cur_con)
    with pytest.raises(ValueError, match="nhóm gốc"):
        db.soft_delete_question(11)

    # 4. Không tồn tại hoặc đã xóa mềm trước đó -> None (API trả 404)
    cur_404 = _FakeCursor(fetchone_values=[(99, None, "MCQ", False)])
    _patch_cursor(monkeypatch, cur_404)
    assert db.soft_delete_question(99) is None

    # 5. Qua HTTP API
    client = TestClient(main_mod.app, raise_server_exceptions=False)
    _patch_cursor(monkeypatch, _FakeCursor(fetchone_values=[None]))
    assert client.delete("/api/cau-hoi/999").status_code == 404

    _patch_cursor(monkeypatch, _FakeCursor(fetchone_values=[(11, 10, "ESSAY", True)]))
    assert client.delete("/api/cau-hoi/11").status_code == 400

    _patch_cursor(monkeypatch, _FakeCursor(fetchone_values=[(10, None, "GROUP_MCQ", True)], rowcount=3))
    res_ok = client.delete("/api/cau-hoi/10")
    assert res_ok.status_code == 200
    assert res_ok.json()["so_ban_ghi_an"] == 3


def test_put_cau_hoi_don_rehash_reembed_va_bao_toan_metadata(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from fastapi.testclient import TestClient

    from api import main as main_mod
    from core.clean import clean_question
    from core.ingestion import import_data

    don_goc = {
        "ma_cau_hoi": 20,
        "ma_cau_cha": None,
        "la_nhom": False,
        "ma_mon_hoc": "DSA",
        "ma_chuong": 1,
        "thu_tu_chuong": 1,
        "ten_chuong": "Chương 1",
        "ma_muc_do": 1,
        "ten_muc_do": "Nhận biết",
        "clo": "CLO1",
        "loai_cau": "MCQ",
        "kieu_hien_thi": "",
        "noi_dung": "Stack hoạt động theo nguyên tắc nào?",
        "dap_an": {
            "loai_cau": "MCQ",
            "clo": "CLO1",
            "dap_an_dung": "B",
            "lua_chon": {"A": "FIFO", "B": "LIFO", "C": "Tree", "D": "Heap"},
            "ma_cau_hoi_excel": "EX-020",
            "muc_do_van_dung": "Cơ bản",
        },
        "co_vector": True,
        "so_de_dang_dung": 1,
        "ngay_tao": "2026-01-01T00:00:00+00:00",
        "cac_y_con": [],
    }

    embedded: list[str] = []
    saved_updates: list[dict[str, Any]] = []

    monkeypatch.setattr(import_data, "get_question_unit_for_edit", lambda mid: don_goc if mid == 20 else None)
    monkeypatch.setattr(import_data, "chapter_belongs_to_subject", lambda ch, mon: ch == 2 and mon == "DSA")
    monkeypatch.setattr(import_data, "find_by_hash_excluding_ids", lambda *a, **k: None)
    monkeypatch.setattr(
        import_data,
        "embed_one",
        lambda t: (embedded.append(t), np.ones(db.VECTOR_DIM, dtype=np.float32))[1],
    )

    def _fake_update_unit(
        ma_cau_hoi: int,
        cap_nhat_cha: dict[str, Any],
        ds_con: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        saved_updates.append({"id": ma_cau_hoi, "cha": cap_nhat_cha, "con": ds_con})
        return {
            **don_goc,
            "ma_chuong": cap_nhat_cha["ma_chuong"],
            "ma_muc_do": cap_nhat_cha["ma_muc_do"],
            "noi_dung": cap_nhat_cha["noi_dung"],
            "dap_an": cap_nhat_cha["dap_an"],
            "clo": cap_nhat_cha["dap_an"].get("clo", ""),
        }

    monkeypatch.setattr(import_data, "update_question_unit", _fake_update_unit)

    client = TestClient(main_mod.app, raise_server_exceptions=False)
    res = client.put(
        "/api/cau-hoi/20",
        json={
            "noi_dung": "Ngăn xếp (Stack)\nhoạt động theo nguyên lý nào?",
            "ma_chuong": 2,
            "bloom": 2,
            "clo": "CLO2",
            "trong_so": 1.5,
            "lua_chon": {"A": "FIFO", "B": "LIFO (Vào sau ra trước)", "C": "LILO", "D": "Ngẫu nhiên"},
            "dap_an": "B",
        },
    )
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["trang_thai"] == "DA_CAP_NHAT"
    assert body["da_tinh_lai_vector"] is True
    assert embedded == ["Ngăn xếp (Stack) hoạt động theo nguyên lý nào?"]
    assert saved_updates[0]["cha"]["ma_bam"] == clean_question(
        "Ngăn xếp (Stack)\nhoạt động theo nguyên lý nào?",
        "LIFO (Vào sau ra trước)",
    )["content_hash"]
    assert saved_updates[0]["cha"]["dap_an"]["ma_cau_hoi_excel"] == "EX-020"
    assert saved_updates[0]["cha"]["dap_an"]["trong_so"] == 1.5
    assert body["don_vi"]["ma_hien_thi"] == "EX-020"
    assert body["don_vi"]["so_de_dang_dung"] == 1

    # Chương không thuộc học phần -> 400
    res_bad_ch = client.put(
        "/api/cau-hoi/20",
        json={
            "noi_dung": "Stack là gì?",
            "ma_chuong": 99,
            "bloom": 1,
            "lua_chon": {"A": "1", "B": "2", "C": "3", "D": "4"},
            "dap_an": "A",
        },
    )
    assert res_bad_ch.status_code == 400

    # Không tồn tại -> 404
    assert client.put(
        "/api/cau-hoi/999",
        json={"noi_dung": "Test", "ma_chuong": 2, "bloom": 1},
    ).status_code == 404


def test_put_cau_hoi_nhom_cascade_reembed_va_dong_bo_chuong_bloom(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from fastapi.testclient import TestClient

    from api import main as main_mod
    from core.ingestion import import_data

    nhom_goc = {
        "ma_cau_hoi": 100,
        "ma_cau_cha": None,
        "la_nhom": True,
        "ma_mon_hoc": "DSA",
        "ma_chuong": 2,
        "thu_tu_chuong": 2,
        "ten_chuong": "Chương 2",
        "ma_muc_do": 2,
        "ten_muc_do": "Thông hiểu",
        "clo": "",
        "loai_cau": "GROUP_ESSAY",
        "kieu_hien_thi": "chum",
        "noi_dung": "Ngữ liệu cũ về hàng đợi.",
        "dap_an": {"loai_cau": "GROUP_ESSAY", "kieu_hien_thi": "chum"},
        "co_vector": False,
        "so_de_dang_dung": 2,
        "ngay_tao": "2026-01-01T00:00:00+00:00",
        "cac_y_con": [
            {
                "ma_cau_hoi": 101,
                "ma_cau_cha": 100,
                "thu_tu_y": 1,
                "ma_mon_hoc": "DSA",
                "ma_chuong": 2,
                "thu_tu_chuong": 2,
                "ten_chuong": "Chương 2",
                "ma_muc_do": 2,
                "ten_muc_do": "Thông hiểu",
                "clo": "CLO2",
                "loai_cau": "ESSAY",
                "noi_dung": "Mô tả thao tác enqueue.",
                "dap_an": {"loai_cau": "ESSAY", "clo": "CLO2", "dap_an_dung": "HD 1"},
                "co_vector": True,
            },
            {
                "ma_cau_hoi": 102,
                "ma_cau_cha": 100,
                "thu_tu_y": 2,
                "ma_mon_hoc": "DSA",
                "ma_chuong": 2,
                "thu_tu_chuong": 2,
                "ten_chuong": "Chương 2",
                "ma_muc_do": 3,
                "ten_muc_do": "Vận dụng",
                "clo": "CLO3",
                "loai_cau": "ESSAY",
                "noi_dung": "Phân tích độ phức tạp.",
                "dap_an": {"loai_cau": "ESSAY", "clo": "CLO3", "dap_an_dung": "HD 2"},
                "co_vector": True,
            },
        ],
    }

    embed_batch: list[list[str]] = []
    captured: dict[str, Any] = {}

    monkeypatch.setattr(import_data, "get_question_unit_for_edit", lambda mid: nhom_goc if mid == 100 else None)
    monkeypatch.setattr(import_data, "chapter_belongs_to_subject", lambda ch, mon: ch in (2, 3) and mon == "DSA")
    monkeypatch.setattr(import_data, "find_by_hash_excluding_ids", lambda *a, **k: None)
    monkeypatch.setattr(
        import_data,
        "embed_many",
        lambda texts: (
            embed_batch.append(list(texts)),
            np.ones((len(texts), db.VECTOR_DIM), dtype=np.float32),
        )[1],
    )

    def _fake_update_unit(
        ma_cau_hoi: int,
        cap_nhat_cha: dict[str, Any],
        ds_con: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        captured.update({"id": ma_cau_hoi, "cha": cap_nhat_cha, "con": ds_con or []})
        return {
            **nhom_goc,
            "ma_chuong": cap_nhat_cha["ma_chuong"],
            "ma_muc_do": cap_nhat_cha["ma_muc_do"],
            "noi_dung": cap_nhat_cha["noi_dung"],
            "cac_y_con": [
                {
                    **nhom_goc["cac_y_con"][i],
                    "ma_chuong": c["ma_chuong"],
                    "ma_muc_do": c["ma_muc_do"],
                    "noi_dung": c["noi_dung"],
                    "dap_an": c["dap_an"],
                }
                for i, c in enumerate(ds_con or [])
            ],
        }

    monkeypatch.setattr(import_data, "update_question_unit", _fake_update_unit)

    client = TestClient(main_mod.app, raise_server_exceptions=False)

    # Sửa Đề dẫn Cha + chuyển Chương sang 3 + đổi Bloom ý con 1 sang 4 -> cascade embed_many cả 2 ý con
    res = client.put(
        "/api/cau-hoi/100",
        json={
            "noi_dung": "Ngữ liệu mới về hàng đợi vòng (Circular Queue).",
            "ma_chuong": 3,
            "cac_y_con": [
                {
                    "ma_cau_hoi": 101,
                    "noi_dung": "Mô tả thao tác enqueue.",
                    "bloom": 4,
                    "clo": "CLO2",
                    "trong_so": 2.0,
                    "dap_an": "HD mới 1",
                },
                {
                    "ma_cau_hoi": 102,
                    "noi_dung": "Phân tích độ phức tạp.",
                    "bloom": 3,
                    "clo": "CLO3",
                    "dap_an": "HD mới 2",
                },
            ],
        },
    )
    assert res.status_code == 200, res.text
    assert res.json()["da_tinh_lai_vector"] is True
    assert embed_batch == [
        [
            "Mô tả thao tác enqueue. | Ngữ liệu mới về hàng đợi vòng (Circular Queue).",
            "Phân tích độ phức tạp. | Ngữ liệu mới về hàng đợi vòng (Circular Queue).",
        ]
    ]
    # Dòng Cha luôn giữ vector=None, đồng bộ ma_chuong=3 và ma_muc_do=4 (theo ý con đầu tiên)
    assert captured["cha"]["vector"] is None
    assert captured["cha"]["ten_model"] is None
    assert captured["cha"]["ma_chuong"] == 3
    assert captured["cha"]["ma_muc_do"] == 4
    # Toàn bộ ý con đồng bộ ma_chuong=3 và có vector mới
    assert [c["ma_chuong"] for c in captured["con"]] == [3, 3]
    assert all(c["vector"] is not None for c in captured["con"])

    # Lệch tập ID ý con (thiếu 102) -> 400
    res_bad_children = client.put(
        "/api/cau-hoi/100",
        json={
            "noi_dung": "Ngữ liệu mới",
            "ma_chuong": 3,
            "cac_y_con": [
                {"ma_cau_hoi": 101, "noi_dung": "Mô tả thao tác enqueue.", "bloom": 2, "dap_an": "HD"},
            ],
        },
    )
    assert res_bad_children.status_code == 400


def test_api_kiem_tra_trung_truyen_ghi_log_false_khong_ghi_lich_su(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from fastapi.testclient import TestClient

    from api import main as main_mod
    from core.sts_processing import sts

    captured_flags: list[bool] = []
    log_calls: list[dict[str, Any]] = []

    def _fake_ghi_log(**kw: Any) -> int:
        log_calls.append(kw)
        return 555

    pt = sts.PhuThuoc(
        tim_theo_hash=lambda *_: None,
        ma_hoa=lambda _: [1.0],
        tim_top_k=lambda *a, **k: [
            {
                "ma_cau_hoi": 30,
                "noi_dung": "Ngăn xếp (Stack) hoạt động theo cơ chế nào?",
                "diem_tuong_dong": 0.92,
            }
        ],
        ghi_log_trung=_fake_ghi_log,
    )
    orig_kiem_tra = sts.kiem_tra_trung

    def _spy_kiem_tra(*args: Any, **kwargs: Any) -> sts.KetQuaKiemTra:
        captured_flags.append(bool(kwargs.get("ghi_log")))
        kwargs["phu_thuoc"] = pt
        return orig_kiem_tra(*args, **kwargs)

    monkeypatch.setattr(sts, "kiem_tra_trung", _spy_kiem_tra)
    client = TestClient(main_mod.app, raise_server_exceptions=False)

    res_silent = client.post(
        "/api/cau-hoi/kiem-tra-trung",
        json={
            "ma_mon_hoc": "DSA",
            "noi_dung": "Cơ chế hoạt động của ngăn xếp (Stack) là gì?",
            "ghi_log": False,
        },
    )
    assert res_silent.status_code == 200, res_silent.text
    assert res_silent.json()["ma_lich_su"] is None
    assert captured_flags == [False]
    assert log_calls == []

    # Mặc định không truyền ghi_log -> True (tương thích ngược)
    res_default = client.post(
        "/api/cau-hoi/kiem-tra-trung",
        json={
            "ma_mon_hoc": "DSA",
            "noi_dung": "Cơ chế hoạt động của ngăn xếp (Stack) là gì?",
        },
    )
    assert res_default.status_code == 200, res_default.text
    assert res_default.json()["ma_lich_su"] == 555
    assert captured_flags == [False, True]
    assert len(log_calls) == 1


def test_nhom_cha_con_nguyen_tu_tu_choi_khuyet_y_ke_thua_cha_va_db_group(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from core.ingestion import import_data

    # 1. db.insert_question_group: từ chối nếu Đề dẫn Cha trùng ma_bam trong cùng chương;
    #    tạo mới độc lập nếu khác chương.
    vec = np.ones(db.VECTOR_DIM, dtype=np.float32)
    cur_trung_cha = _FakeCursor(fetchone_values=[(1,), (2,), (555,)])
    _patch_cursor(monkeypatch, cur_trung_cha)
    with pytest.raises(ValueError, match="#555"):
        db.insert_question_group(
            "DSA",
            {
                "chuong": "2",
                "ma_muc_do": 2,
                "noi_dung": "Đề dẫn trùng cùng chương",
                "ma_bam": "a" * 64,
                "dap_an": {"loai_cau": "GROUP_ESSAY"},
            },
            [
                {
                    "chuong": "2",
                    "ma_muc_do": 2,
                    "noi_dung": "Ý con mới",
                    "ma_bam": "b" * 64,
                    "vector": vec,
                    "ten_model": "m",
                    "dap_an": {"loai_cau": "ESSAY"},
                    "thu_tu_y": 1,
                }
            ],
        )
    # Câu kiểm tra Cha phải lọc theo ch.ma_chuong = %s (không lọc toàn môn)
    sql_check_cha, params_check_cha = cur_trung_cha.calls[2]
    assert "ch.ma_chuong = %s" in sql_check_cha
    assert params_check_cha == (2, "a" * 64)

    # 2. _luu_nhom_mot_cau: chỉ 1 trong 2 ý con bị trùng hash -> từ chối trọn khối, không embed/lưu lẻ
    da_embed = False
    da_goi_group = False
    monkeypatch.setattr(import_data, "subject_exists", lambda _: True)
    monkeypatch.setattr(
        import_data,
        "embed_many",
        lambda _t: (
            globals().update(),  # no-op
            np.ones((1, db.VECTOR_DIM), dtype=np.float32),
        )[1],
    )

    def _spy_embed(_texts: list[str]) -> np.ndarray:
        nonlocal da_embed
        da_embed = True
        return np.ones((len(_texts), db.VECTOR_DIM), dtype=np.float32)

    def _spy_group(*_a: Any, **_k: Any) -> dict[str, Any]:
        nonlocal da_goi_group
        da_goi_group = True
        return {"ma_cau_cha": 1, "cac_ma_con": [2]}

    so_lan_tim = 0

    def _tim_hash_con_2_trung(*_a: Any) -> dict[str, Any] | None:
        nonlocal so_lan_tim
        so_lan_tim += 1
        return {"ma_cau_hoi": 88} if so_lan_tim == 2 else None

    monkeypatch.setattr(import_data, "embed_many", _spy_embed)
    monkeypatch.setattr(import_data, "insert_question_group", _spy_group)
    monkeypatch.setattr(import_data, "find_by_hash", _tim_hash_con_2_trung)

    kq_manual = import_data.luu_mot_cau(
        {
            "noi_dung": "Cho cây nhị phân tìm kiếm.",
            "chuong": 3,
            "bloom": 2,
            "clo": "CLO2",
            "loai_cau": "GROUP_ESSAY",
            "cac_y_con": [
                {"noi_dung": "Ý 1 hoàn toàn mới.", "dap_an": "HD1"},
                {"noi_dung": "Ý 2 đã tồn tại trong kho.", "dap_an": "HD2"},
            ],
        },
        "DSA",
    )
    assert kq_manual == {"trang_thai": "TRUNG_HASH", "ma_cau_hoi": 88}
    assert da_embed is False and da_goi_group is False

    # 3. luu_nhieu_cau: (a) ý con để trống Chuong/Bloom/CLO kế thừa từ dòng Cha;
    #    (b) nhóm có 1 ý trùng hash và 1 ý mới -> từ chối trọn khối vào loi, không lưu khuyết ý.
    luu_groups: list[tuple[dict[str, Any], list[dict[str, Any]]]] = []
    hash_da_co: set[str] = set()

    def _mock_group(
        _mon: str, cha_bg: dict[str, Any], ds_con_bg: list[dict[str, Any]]
    ) -> dict[str, Any]:
        luu_groups.append((cha_bg, ds_con_bg))
        for c in ds_con_bg:
            hash_da_co.add(c["ma_bam"])
        return {"ma_cau_cha": 500, "cac_ma_con": [501, 502]}

    monkeypatch.setattr(
        import_data,
        "find_by_hash",
        lambda h, *_a: {"ma_cau_hoi": 501} if h in hash_da_co else None,
    )
    monkeypatch.setattr(import_data, "insert_question_group", _mock_group)

    ds_ke_thua = [
        {
            "ma_nhom": "KT1",
            "loai_cau": "GROUP_ESSAY",
            "noi_dung": "Ngữ liệu kế thừa từ Cha.",
            "chuong": "3",
            "bloom": "2",
            "clo": "clo 2",
        },
        {
            "ma_nhom": "KT1",
            "thu_tu_y": 1,
            "loai_cau": "ESSAY",
            "noi_dung": "Ý con 1 không ghi chương/bloom/clo.",
            "dap_an": "HD1",
        },
        {
            "ma_nhom": "KT1",
            "thu_tu_y": 2,
            "loai_cau": "ESSAY",
            "noi_dung": "Ý con 2 cũng kế thừa từ Cha.",
            "dap_an": "HD2",
        },
    ]
    kq_kt = import_data.luu_nhieu_cau(ds_ke_thua, "DSA")
    assert kq_kt["loi"] == [] and kq_kt["da_luu"] == 2
    assert len(luu_groups) == 1
    assert [c["chuong"] for c in luu_groups[0][1]] == ["3", "3"]
    assert [c["ma_muc_do"] for c in luu_groups[0][1]] == [2, 2]
    assert [c["dap_an"]["clo"] for c in luu_groups[0][1]] == ["CLO2", "CLO2"]

    # Gửi lại nhóm có ý 1 trùng với nhóm vừa lưu và ý 2 đổi mới -> từ chối trọn khối
    ds_trung_mot_phan = [
        ds_ke_thua[0],
        ds_ke_thua[1],
        {
            "ma_nhom": "KT1",
            "thu_tu_y": 2,
            "loai_cau": "ESSAY",
            "noi_dung": "Ý con 2 đã bị sửa khác đi.",
            "dap_an": "HD2 mới",
        },
    ]
    kq_partial = import_data.luu_nhieu_cau(ds_trung_mot_phan, "DSA")
    assert kq_partial["da_luu"] == 0
    assert len(kq_partial["loi"]) == 1
    assert "KT1" in kq_partial["loi"][0]
    assert len(luu_groups) == 1


def test_db_update_question_unit_swap_hash_rowcount_va_so_de_dang_dung(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    vec = np.ones(db.VECTOR_DIM, dtype=np.float32)

    # 1. Cập nhật nhóm >= 2 ý con phải có bước gán tạm '__swap_' || ma_cau_hoi trước khi ghi hash thật
    cur_ok = _FakeCursor(
        fetchone_values=[
            (
                100,
                None,
                "DSA",
                2,
                2,
                "Chương 2",
                2,
                "Thông hiểu",
                "",
                "GROUP_ESSAY",
                "",
                "Đề dẫn nhóm",
                {"loai_cau": "GROUP_ESSAY"},
                "2026-01-01T00:00:00+00:00",
                False,
                1,
            )
        ],
        fetchall_values=[
            [
                (101, 100, 1, "DSA", 2, 2, "Chương 2", 2, "Thông hiểu", "CLO1", "ESSAY", "Ý 2 cũ", {"loai_cau": "ESSAY"}, True),
                (102, 100, 2, "DSA", 2, 2, "Chương 2", 2, "Thông hiểu", "CLO1", "ESSAY", "Ý 1 cũ", {"loai_cau": "ESSAY"}, True),
            ]
        ],
        rowcount=1,
    )
    _patch_cursor(monkeypatch, cur_ok)

    kq = db.update_question_unit(
        100,
        {
            "ma_chuong": 2,
            "ma_muc_do": 2,
            "noi_dung": "Đề dẫn nhóm",
            "dap_an": {"loai_cau": "GROUP_ESSAY"},
            "ma_bam": "a" * 64,
            "vector": None,
            "ten_model": None,
        },
        [
            {
                "ma_cau_hoi": 101,
                "ma_chuong": 2,
                "ma_muc_do": 2,
                "noi_dung": "Ý 2 cũ",
                "dap_an": {"loai_cau": "ESSAY"},
                "ma_bam": "b" * 64,
                "vector": vec,
                "ten_model": "m",
            },
            {
                "ma_cau_hoi": 102,
                "ma_chuong": 2,
                "ma_muc_do": 2,
                "noi_dung": "Ý 1 cũ",
                "dap_an": {"loai_cau": "ESSAY"},
                "ma_bam": "c" * 64,
                "vector": vec,
                "ten_model": "m",
            },
        ],
    )
    assert kq["ma_cau_hoi"] == 100
    assert "'__swap_' || ma_cau_hoi" in cur_ok.calls[1][0]
    assert cur_ok.calls[1][1] == (100, [101, 102])
    # Subquery so_de_dang_dung không còn lọc thừa con_ct.trang_thai = TRUE
    assert "con_ct.trang_thai" not in cur_ok.calls[4][0]

    # 2. rowcount == 0 khi UPDATE -> ném ValueError để rollback transaction
    cur_zero = _FakeCursor(rowcount=0)
    _patch_cursor(monkeypatch, cur_zero)
    with pytest.raises(ValueError, match="Không thể cập nhật"):
        db.update_question_unit(
            999,
            {
                "ma_chuong": 1,
                "ma_muc_do": 1,
                "noi_dung": "Câu đã bị xóa",
                "dap_an": {"loai_cau": "ESSAY"},
                "ma_bam": "d" * 64,
                "vector": None,
                "ten_model": None,
            },
        )


def test_api_siet_bien_bloom_so_nguyen_nul_va_xem_truoc_batch_embed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import io

    from fastapi import UploadFile
    from fastapi.testclient import TestClient
    from pydantic import ValidationError

    from api import main as main_mod
    from api import routes_m1
    from api.schemas import (
        CapNhatCauHoiRequest,
        ChiTietCauDePayload,
        YConPayload,
    )

    # 1. Cận trên SMALLINT / INT32 / BIGINT / trong_so
    with pytest.raises(ValidationError):
        YConPayload(noi_dung="Ý 1", thu_tu_y=32768)
    with pytest.raises(ValidationError):
        YConPayload(noi_dung="Ý 1", trong_so=1000.1)
    with pytest.raises(ValidationError):
        CapNhatCauHoiRequest(noi_dung="Câu 1", ma_chuong=2_147_483_648, bloom=1)
    with pytest.raises(ValidationError):
        ChiTietCauDePayload(ma_cau_hoi=9_223_372_036_854_775_808, thu_tu=1, diem=1.0)

    # 2. Biên bloom 1..4 đồng bộ ở GET /api/cau-hoi & db.list_questions; chặn ký tự NUL -> 400
    with pytest.raises(ValueError, match="1..4"):
        db.list_questions("DSA", bloom=5)

    client = TestClient(main_mod.app, raise_server_exceptions=False)
    assert client.get("/api/cau-hoi?ma_mon_hoc=DSA&bloom=5").status_code == 422
    assert client.get("/api/danh-muc?ma_mon_hoc=DSA%00").status_code == 400
    assert client.get("/api/cau-hoi?ma_mon_hoc=DSA&tu_khoa=abc%00").status_code == 400
    assert client.get("/api/de-thi?ma_mon_hoc=DSA%00").status_code == 400
    assert client.get("/api/de-thi/DE%00").status_code == 400
    assert client.delete("/api/de-thi/DE%00").status_code == 400

    # 3. xem_truoc_file_import: chặn môn không tồn tại ngay từ đầu & gom embed_many 1 lần cho nhiều câu
    raw = _tao_excel_bytes(
        [
            ["NoiDung", "DapAn", "Chuong", "Bloom"],
            ["Trình bày thuật toán QuickSort.", "Chia để trị", 1, 2],
            ["Trình bày thuật toán MergeSort.", "Trộn hai nửa", 1, 2],
            ["Trình bày thuật toán HeapSort.", "Vun đống", 1, 2],
        ]
    )
    monkeypatch.setattr(routes_m1.db, "subject_exists", lambda _: False)
    with pytest.raises(routes_m1.HTTPException) as exc_mon:
        routes_m1.xem_truoc_file_import(
            UploadFile(filename="3cau.xlsx", file=io.BytesIO(raw)),
            ma_mon_hoc="MON_AO",
            kiem_tra_sts=True,
        )
    assert exc_mon.value.status_code == 400

    batch_calls: list[list[str]] = []
    monkeypatch.setattr(routes_m1.db, "subject_exists", lambda _: True)
    monkeypatch.setattr(routes_m1.db, "find_by_hash", lambda *_a, **_k: None)
    monkeypatch.setattr(routes_m1.db, "search_top_k", lambda *_a, **_k: [])
    monkeypatch.setattr(
        routes_m1.embed,
        "embed_many",
        lambda texts: (
            batch_calls.append(list(texts)),
            np.ones((len(texts), db.VECTOR_DIM), dtype=np.float32),
        )[1],
    )
    monkeypatch.setattr(
        routes_m1.embed,
        "embed_one",
        lambda _t: (_ for _ in ()).throw(AssertionError("Không được gọi lẻ embed_one")),
    )

    res = routes_m1.xem_truoc_file_import(
        UploadFile(filename="3cau.xlsx", file=io.BytesIO(raw)),
        ma_mon_hoc="DSA",
        kiem_tra_sts=True,
    )
    assert res["tong_doc_duoc"] == 3
    assert len(batch_calls) == 1
    assert len(batch_calls[0]) == 3










