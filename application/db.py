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
        raise ValueError(f"Vector phải là mảng 1 chiều {VECTOR_DIM} phần tử, nhận shape {arr.shape}.")
    if not np.isfinite(arr).all():
        raise ValueError("Vector chứa giá trị không hợp lệ (NaN hoặc Inf).")
    if np.linalg.norm(arr) <= 0:
        raise ValueError("Vector không được có độ dài bằng 0.")
    return arr


def _validate_hash(ma_bam: str) -> None:
    """Kiểm tra định dạng chuỗi mã băm SHA-256."""
    if not isinstance(ma_bam, str) or len(ma_bam) != HASH_LEN:
        raise ValueError(f"ma_bam phải là chuỗi gồm {HASH_LEN} ký tự.")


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
    """Tìm câu hỏi đang hoạt động theo mã băm nội dung."""
    _validate_hash(ma_bam)
    sql = """
        SELECT ma_cau_hoi, ma_chuong, noi_dung, ma_bam
        FROM cau_hoi
        WHERE ma_bam = %s AND trang_thai = TRUE
    """
    with _db_cursor() as cur:
        cur.execute(sql, (ma_bam,))
        row = cur.fetchone()

    if not row:
        return None
    return {
        "ma_cau_hoi": row[0],
        "ma_chuong": row[1],
        "noi_dung": row[2],
        "ma_bam": row[3],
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
    """Tìm top_k câu hỏi có độ tương đồng cosine cao nhất trong cùng môn học."""
    vec = _validate_vector(query_vector)
    if top_k < 1:
        raise ValueError("top_k phải lớn hơn hoặc bằng 1.")

    where_clauses = [
        "chuong.ma_mon_hoc = %s",
        "cau_hoi.trang_thai = TRUE",
        "cau_hoi.vector_noi_dung IS NOT NULL",
    ]
    where_params: list = [ma_mon_hoc]

    if ten_model is not None:
        where_clauses.append("cau_hoi.ten_model = %s")
        where_params.append(ten_model)

    sql = f"""
        SELECT
            cau_hoi.ma_cau_hoi,
            cau_hoi.ma_chuong,
            cau_hoi.ma_muc_do,
            cau_hoi.noi_dung,
            1 - (cau_hoi.vector_noi_dung <=> %s) AS diem_tuong_dong
        FROM cau_hoi
        JOIN chuong ON cau_hoi.ma_chuong = chuong.ma_chuong
        WHERE {' AND '.join(where_clauses)}
        ORDER BY cau_hoi.vector_noi_dung <=> %s ASC
        LIMIT %s
    """
    params = [vec, *where_params, vec, top_k]

    with _db_cursor() as cur:
        cur.execute(sql, params)
        rows = cur.fetchall()

    return [
        {
            "ma_cau_hoi": r[0],
            "ma_chuong": r[1],
            "ma_muc_do": r[2],
            "noi_dung": r[3],
            "diem_tuong_dong": float(r[4]),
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
    try:
        diem = float(diem_tuong_dong)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"diem_tuong_dong phải là số thực, nhận: {diem_tuong_dong}") from exc

    if not math.isfinite(diem) or not (-1.0001 <= diem <= 1.0001):
        raise ValueError(f"diem_tuong_dong nằm ngoài khoảng [-1, 1]: {diem}")

    diem = max(-1.0, min(1.0, diem))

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
