from __future__ import annotations
from contextlib import contextmanager
import math
import os
import numpy as np
import psycopg2
from dotenv import load_dotenv
from pgvector.psycopg2 import register_vector
from psycopg2.extras import Json

load_dotenv()

VECTOR_DIM = 768
HASH_LEN = 64


def _validate_vector(vec) -> np.ndarray:
    """Kiểm tra tính hợp lệ của vector trước khi truy vấn pgvector."""
    arr = np.asarray(vec, dtype=np.float32)
    if arr.ndim != 1 or arr.shape[0] != VECTOR_DIM:
        raise ValueError(
            f"Vector phải là mảng 1 chiều {VECTOR_DIM} phần tử, nhận shape {arr.shape}."
        )
    if not np.isfinite(arr).all():
        raise ValueError("Vector chứa giá trị không hợp lệ (NaN hoặc Inf).")
    if np.linalg.norm(arr) <= 0:
        raise ValueError("Vector không được có độ dài bằng 0.")
    return arr


def _validate_hash(ma_bam: str) -> None:
    """Kiểm tra định dạng chuỗi mã băm SHA-256."""
    if not isinstance(ma_bam, str) or len(ma_bam) != HASH_LEN:
        raise ValueError(f"ma_bam phải là chuỗi gồm {HASH_LEN} ký tự.")


def _validate_cosine_score(diem_tuong_dong: float) -> float:
    """Kiểm tra biên điểm tương đồng và kẹp về đoạn [-1.0, 1.0]."""
    try:
        diem = float(diem_tuong_dong)
    except (TypeError, ValueError) as exc:
        raise ValueError(
            f"diem_tuong_dong phải là số thực, nhận: {diem_tuong_dong}"
        ) from exc

    if not math.isfinite(diem) or not (-1.0001 <= diem <= 1.0001):
        raise ValueError(f"diem_tuong_dong nằm ngoài khoảng [-1, 1]: {diem}")

    return max(-1.0, min(1.0, diem))


def get_connection():
    """Khởi tạo kết nối tới PostgreSQL và đăng ký kiểu dữ liệu pgvector."""
    password = os.getenv("DB_PASSWORD")
    if not password:
        raise RuntimeError("Thiếu biến môi trường DB_PASSWORD trong file .env.")

    conn = psycopg2.connect(
        host=os.getenv("DB_HOST", "localhost"),
        port=os.getenv("DB_PORT", "5432"),
        dbname=os.getenv("DB_NAME", "smart_question_bank"),
        user=os.getenv("DB_USER", "postgres"),
        password=password,
    )
    try:
        register_vector(conn)
    except Exception:
        conn.close()
        raise
    return conn


@contextmanager
def _db_cursor():
    """Quản lý vòng đời transaction và tự động đóng kết nối sau khi truy vấn."""
    conn = get_connection()
    try:
        with conn:
            with conn.cursor() as cur:
                yield cur
    finally:
        conn.close()


def find_by_hash(ma_bam: str) -> dict | None:
    """Tìm câu hỏi đang hoạt động trùng mã băm SHA-256, kèm metadata học thuật."""
    if not isinstance(ma_bam, str) or len(ma_bam) != 64:
        raise ValueError("ma_bam phải là chuỗi SHA-256 đúng 64 ký tự.")

    sql = """
        SELECT
            ch.ma_cau_hoi,
            ch.ma_chuong,
            c.ma_mon_hoc,
            COALESCE(c.ten_chuong, '') AS ten_chuong,
            ch.ma_muc_do,
            COALESCE(b.ten_muc_do, '') AS ten_muc_do,
            COALESCE(ch.dap_an->>'clo', '') AS clo,
            ch.noi_dung,
            ch.ma_bam,
            ch.dap_an
        FROM cau_hoi ch
        LEFT JOIN chuong c ON ch.ma_chuong = c.ma_chuong
        LEFT JOIN muc_do_bloom b ON ch.ma_muc_do = b.ma_muc_do
        WHERE ch.ma_bam = %s AND ch.trang_thai = TRUE
        LIMIT 1
    """
    with _db_cursor() as cur:
        cur.execute(sql, (ma_bam,))
        row = cur.fetchone()

    if row is None:
        return None

    return {
        "ma_cau_hoi": int(row[0]),
        "ma_chuong": int(row[1]),
        "ma_mon_hoc": row[2] or "",
        "ten_chuong": row[3] or "",
        "ma_muc_do": int(row[4]) if row[4] is not None else None,
        "ten_muc_do": row[5] or "",
        "clo": row[6] or "",
        "noi_dung": row[7],
        "ma_bam": row[8],
        "dap_an": row[9] if isinstance(row[9], dict) else {},
    }


def insert_question(
    ma_chuong: int,
    ma_muc_do: int,
    noi_dung: str,
    ma_bam: str,
    vector: np.ndarray,
    ten_model: str,
    dap_an: dict | None = None,
) -> int:
    """Thêm câu hỏi mới vào database và trả về ma_cau_hoi vừa tạo."""
    _validate_hash(ma_bam)
    vec = _validate_vector(vector)
    dap_an_json = Json(dap_an) if dap_an is not None else None

    sql = """
        INSERT INTO cau_hoi (
            ma_chuong, ma_muc_do, noi_dung, dap_an,
            ma_bam, vector_noi_dung, ten_model, trang_thai
        )
        VALUES (%s, %s, %s, %s, %s, %s, %s, TRUE)
        RETURNING ma_cau_hoi
    """
    with _db_cursor() as cur:
        cur.execute(
            sql,
            (ma_chuong, ma_muc_do, noi_dung, dap_an_json, ma_bam, vec, ten_model),
        )
        return int(cur.fetchone()[0])


def search_top_k(
    query_vector: np.ndarray,
    ma_mon_hoc: str,
    top_k: int = 10,
    ten_model: str | None = None,
) -> list[dict]:
    """Tìm Top-k câu hỏi gần nghĩa nhất trong cùng môn học (dùng cho STS)."""
    vec = _validate_vector(query_vector)
    if top_k < 1:
        raise ValueError("top_k phải lớn hơn hoặc bằng 1.")

    where_clauses = [
        "c.ma_mon_hoc = %s",
        "ch.trang_thai = TRUE",
        "ch.vector_noi_dung IS NOT NULL",
    ]
    where_params: list = [ma_mon_hoc]

    if ten_model is not None:
        where_clauses.append("ch.ten_model = %s")
        where_params.append(ten_model)

    sql = f"""
        SELECT
            ch.ma_cau_hoi,
            ch.ma_chuong,
            c.ma_mon_hoc,
            COALESCE(c.ten_chuong, '') AS ten_chuong,
            ch.ma_muc_do,
            COALESCE(b.ten_muc_do, '') AS ten_muc_do,
            COALESCE(ch.dap_an->>'clo', '') AS clo,
            ch.noi_dung,
            ch.dap_an,
            1 - (ch.vector_noi_dung <=> %s) AS diem_tuong_dong
        FROM cau_hoi ch
        JOIN chuong c ON ch.ma_chuong = c.ma_chuong
        LEFT JOIN muc_do_bloom b ON ch.ma_muc_do = b.ma_muc_do
        WHERE {' AND '.join(where_clauses)}
        ORDER BY ch.vector_noi_dung <=> %s ASC
        LIMIT %s
    """
    params = [vec, *where_params, vec, top_k]

    with _db_cursor() as cur:
        cur.execute(sql, params)
        rows = cur.fetchall()

    return [
        {
            "ma_cau_hoi": int(r[0]),
            "ma_chuong": int(r[1]),
            "ma_mon_hoc": r[2] or ma_mon_hoc,
            "ten_chuong": r[3] or "",
            "ma_muc_do": int(r[4]) if r[4] is not None else None,
            "ten_muc_do": r[5] or "",
            "clo": r[6] or "",
            "noi_dung": r[7],
            "dap_an": r[8] if isinstance(r[8], dict) else {},
            "diem_tuong_dong": float(r[9]),
        }
        for r in rows
    ]


def search_str_candidates(
    query_vector: np.ndarray,
    ma_mon_hoc: str | None = None,
    *,
    top_k: int = 50,
    ma_chuong: int | None = None,
    loai_cau: str | None = None,
    ten_model: str | None = None,
) -> list[dict]:
    """Lọc thô Top-k ứng viên cho Module 2 (STR), hỗ trợ 1 môn hoặc tất cả môn."""
    vec = _validate_vector(query_vector)
    if top_k < 1:
        raise ValueError("top_k phải lớn hơn hoặc bằng 1.")

    where_clauses = [
        "ch.trang_thai = TRUE",
        "ch.vector_noi_dung IS NOT NULL",
    ]
    where_params: list = []

    if ma_mon_hoc:
        where_clauses.append("c.ma_mon_hoc = %s")
        where_params.append(ma_mon_hoc.strip())

    if ma_chuong is not None:
        where_clauses.append("ch.ma_chuong = %s")
        where_params.append(int(ma_chuong))

    if loai_cau:
        where_clauses.append("UPPER(COALESCE(ch.dap_an->>'loai_cau', '')) = %s")
        where_params.append(loai_cau.strip().upper())

    if ten_model is not None:
        where_clauses.append("ch.ten_model = %s")
        where_params.append(ten_model)

    sql = f"""
        SELECT
            ch.ma_cau_hoi,
            c.ma_mon_hoc,
            COALESCE(m.ten_mon_hoc, c.ma_mon_hoc) AS ten_mon_hoc,
            ch.ma_chuong,
            c.ten_chuong,
            ch.ma_muc_do,
            b.ten_muc_do,
            COALESCE(ch.dap_an->>'clo', '') AS clo,
            COALESCE(ch.dap_an->>'loai_cau', 'ESSAY') AS loai_cau,
            ch.noi_dung,
            ch.dap_an,
            1 - (ch.vector_noi_dung <=> %s) AS diem_tuong_dong
        FROM cau_hoi ch
        JOIN chuong c ON ch.ma_chuong = c.ma_chuong
        LEFT JOIN mon_hoc m ON c.ma_mon_hoc = m.ma_mon_hoc
        JOIN muc_do_bloom b ON ch.ma_muc_do = b.ma_muc_do
        WHERE {' AND '.join(where_clauses)}
        ORDER BY ch.vector_noi_dung <=> %s ASC
        LIMIT %s
    """
    params = [vec, *where_params, vec, top_k]

    with _db_cursor() as cur:
        cur.execute(sql, params)
        rows = cur.fetchall()

    return [
        {
            "ma_cau_hoi": int(r[0]),
            "ma_mon_hoc": r[1],
            "ten_mon_hoc": r[2],
            "ma_chuong": int(r[3]),
            "ten_chuong": r[4],
            "ma_muc_do": int(r[5]),
            "ten_muc_do": r[6],
            "clo": r[7] or "",
            "loai_cau": (r[8] or "ESSAY").upper(),
            "noi_dung": r[9],
            "dap_an": r[10] if isinstance(r[10], dict) else {},
            "diem_tuong_dong": float(r[11]),
        }
        for r in rows
    ]


def insert_duplicate_log(
    noi_dung_kiem_tra: str,
    ma_cau_hoi_trung: int,
    diem_tuong_dong: float,
    thuat_toan_su_dung: str,
    ma_cau_hoi_goc: int | None = None,
) -> int:
    """Ghi nhận lịch sử phát hiện câu hỏi trùng lặp vào database."""
    diem = _validate_cosine_score(diem_tuong_dong)

    sql = """
        INSERT INTO lich_su_kiem_tra_trung (
            ma_cau_hoi_goc, noi_dung_kiem_tra, ma_cau_hoi_trung,
            diem_tuong_dong, thuat_toan_su_dung
        )
        VALUES (%s, %s, %s, %s, %s)
        RETURNING ma_lich_su
    """
    with _db_cursor() as cur:
        cur.execute(
            sql,
            (ma_cau_hoi_goc, noi_dung_kiem_tra, ma_cau_hoi_trung, diem, thuat_toan_su_dung),
        )
        return int(cur.fetchone()[0])


def _get_or_insert_chapter(
    cur,
    ma_mon: str,
    ten_chuong: str,
    thu_tu: int,
    *,
    khop_theo_thu_tu: bool,
) -> int:
    if khop_theo_thu_tu:
        cur.execute(
            "SELECT ma_chuong FROM chuong WHERE ma_mon_hoc = %s AND thu_tu = %s LIMIT 1",
            (ma_mon, thu_tu),
        )
    else:
        cur.execute(
            "SELECT ma_chuong FROM chuong WHERE ma_mon_hoc = %s AND ten_chuong ILIKE %s LIMIT 1",
            (ma_mon, ten_chuong),
        )
    row = cur.fetchone()
    if row:
        return int(row[0])

    cur.execute(
        "INSERT INTO chuong (ma_mon_hoc, ten_chuong, thu_tu) VALUES (%s, %s, %s) "
        "RETURNING ma_chuong",
        (ma_mon, ten_chuong, thu_tu),
    )
    return int(cur.fetchone()[0])


def find_or_create_chapter(ma_mon_hoc: str, chuong: str | int) -> int:
    """Tìm ma_chuong theo số thứ tự hoặc tên; nếu chưa có thì tự tạo mới trong học phần."""
    ma_mon = str(ma_mon_hoc or "").strip()
    if not ma_mon:
        raise ValueError("Thiếu mã học phần.")

    if isinstance(chuong, float) and chuong.is_integer():
        gt = str(int(chuong))
    else:
        gt = str(chuong or "").strip()
    if not gt:
        raise ValueError("Thiếu thông tin chương / chủ đề.")

    with _db_cursor() as cur:
        cur.execute("SELECT 1 FROM mon_hoc WHERE ma_mon_hoc = %s", (ma_mon,))
        if cur.fetchone() is None:
            raise ValueError(
                f"Học phần '{ma_mon}' chưa tồn tại trong cơ sở dữ liệu. Hãy tạo học phần trước."
            )

        if gt.isdigit():
            thu_tu = int(gt)
            return _get_or_insert_chapter(
                cur, ma_mon, f"Chương {thu_tu}", thu_tu, khop_theo_thu_tu=True
            )

        cur.execute(
            "SELECT COALESCE(MAX(thu_tu), 0) + 1 FROM chuong WHERE ma_mon_hoc = %s",
            (ma_mon,),
        )
        thu_tu_moi = int(cur.fetchone()[0])
        return _get_or_insert_chapter(
            cur, ma_mon, gt, thu_tu_moi, khop_theo_thu_tu=False
        )