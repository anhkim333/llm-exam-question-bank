from __future__ import annotations

import math
import os
from contextlib import contextmanager

import numpy as np
import psycopg2
from dotenv import load_dotenv
from pgvector.psycopg2 import register_vector
from psycopg2.extras import Json

load_dotenv()

VECTOR_DIM = 768
HASH_LEN = 64
MAX_TEN_CHUONG = 200
DEFAULT_HNSW_EF_SEARCH = 100
MAX_HNSW_EF_SEARCH = 1000
_LOAI_CAU_CHA = ("GROUP_ESSAY", "GROUP_MCQ")
_LOAI_CAU_LOC_HOP_LE = {
    "MCQ",
    "ESSAY",
    "GROUP_MCQ",
    "GROUP_ESSAY",
    "GROUP_ESSAY_NHIEU_Y",
    "GROUP_ESSAY_CHUM",
}
_DIEU_KIEN_KHONG_PHAI_CHA = (
    "UPPER(COALESCE(ch.dap_an->>'loai_cau', 'ESSAY')) NOT IN ('GROUP_ESSAY', 'GROUP_MCQ')"
)


def _escape_ilike(tu_khoa: str) -> str:
    """Escape các ký tự đại diện của SQL ILIKE (\\, %, _) trước khi bọc %...%."""
    da_thoat = tu_khoa.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{da_thoat}%"


def _chuan_ma_mon(ma_mon_hoc: str | None) -> str:
    """Chuẩn hóa mã học phần (bỏ khoảng trắng hai đầu, viết hoa)."""
    return str(ma_mon_hoc or "").strip().upper()


def _dat_hnsw_ef_search(cur, top_k: int, ef_search: int | None = None) -> int:
    """Đặt hnsw.ef_search an toàn cho transaction hiện tại bằng set_config."""
    gia_tri = ef_search if ef_search is not None else max(DEFAULT_HNSW_EF_SEARCH, top_k * 4)
    gia_tri = max(1, min(MAX_HNSW_EF_SEARCH, int(gia_tri)))
    cur.execute("SELECT set_config('hnsw.ef_search', %s, true)", (str(gia_tri),))
    return gia_tri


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
        dbname=os.getenv("DB_NAME", "question_manager"),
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
        with conn, conn.cursor() as cur:
            yield cur
    finally:
        conn.close()


def subject_exists(ma_mon_hoc: str) -> bool:
    """Kiểm tra học phần có tồn tại trong bảng mon_hoc hay không."""
    ma_mon = _chuan_ma_mon(ma_mon_hoc)
    if not ma_mon:
        return False
    with _db_cursor() as cur:
        cur.execute("SELECT 1 FROM mon_hoc WHERE ma_mon_hoc = %s", (ma_mon,))
        return cur.fetchone() is not None


def question_exists(ma_cau_hoi: int) -> bool:
    """Kiểm tra ma_cau_hoi có tồn tại trong bảng cau_hoi hay không (phục vụ FK log STS)."""
    ma_id = int(ma_cau_hoi)
    if ma_id < 1:
        return False
    with _db_cursor() as cur:
        cur.execute("SELECT 1 FROM cau_hoi WHERE ma_cau_hoi = %s", (ma_id,))
        return cur.fetchone() is not None


def find_by_hash(
    ma_bam: str,
    ma_mon_hoc: str | None = None,
    exclude_id: int | None = None,
    exclude_parent_id: int | None = None,
) -> dict | None:
    """Tìm câu hỏi đang hoạt động trùng mã băm SHA-256 (lọc theo học phần nếu truyền)."""
    _validate_hash(ma_bam)

    where_clauses = ["ch.ma_bam = %s", "ch.trang_thai = TRUE"]
    params: list = [ma_bam]
    ma_mon = _chuan_ma_mon(ma_mon_hoc)
    if ma_mon:
        where_clauses.append("c.ma_mon_hoc = %s")
        params.append(ma_mon)
    if exclude_id is not None:
        where_clauses.append("ch.ma_cau_hoi <> %s")
        params.append(int(exclude_id))
    if exclude_parent_id is not None:
        where_clauses.append("(ch.ma_cau_cha IS NULL OR ch.ma_cau_cha <> %s)")
        params.append(int(exclude_parent_id))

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
            ch.ma_bam,
            ch.dap_an
        FROM cau_hoi ch
        LEFT JOIN chuong c ON ch.ma_chuong = c.ma_chuong
        LEFT JOIN muc_do_bloom b ON ch.ma_muc_do = b.ma_muc_do
        WHERE {' AND '.join(where_clauses)}
        LIMIT 1
    """
    with _db_cursor() as cur:
        cur.execute(sql, params)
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
    vector: np.ndarray | None,
    ten_model: str | None,
    dap_an: dict | None = None,
    *,
    ma_cau_cha: int | None = None,
    thu_tu_y: int | None = None,
) -> int:
    """Thêm câu hỏi mới (đơn, đề dẫn Cha hoặc ý Con) vào database và trả về ma_cau_hoi."""
    _validate_hash(ma_bam)
    loai_cau = str((dap_an or {}).get("loai_cau") or "").strip().upper()
    la_dong_cha = loai_cau in _LOAI_CAU_CHA

    if la_dong_cha:
        if ma_cau_cha is not None or thu_tu_y is not None:
            raise ValueError("Dòng đề dẫn Cha không được có ma_cau_cha hoặc thu_tu_y.")
        vec = _validate_vector(vector) if vector is not None else None
        model_luu = ten_model if vec is not None else None
    else:
        if vector is None:
            raise ValueError("Câu hỏi đơn hoặc ý con bắt buộc phải có vector_noi_dung.")
        vec = _validate_vector(vector)
        model_luu = ten_model
        if thu_tu_y is not None and int(thu_tu_y) < 1:
            raise ValueError("thu_tu_y phải lớn hơn hoặc bằng 1.")

    dap_an_json = Json(dap_an) if dap_an is not None else None
    cha_id = int(ma_cau_cha) if ma_cau_cha is not None else None
    thu_tu_con = int(thu_tu_y) if thu_tu_y is not None else None

    sql = """
        INSERT INTO cau_hoi (
            ma_chuong, ma_muc_do, noi_dung, dap_an,
            ma_bam, vector_noi_dung, ten_model, ma_cau_cha, thu_tu_y, trang_thai
        )
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, TRUE)
        RETURNING ma_cau_hoi
    """
    with _db_cursor() as cur:
        cur.execute(
            sql,
            (
                ma_chuong,
                ma_muc_do,
                noi_dung,
                dap_an_json,
                ma_bam,
                vec,
                model_luu,
                cha_id,
                thu_tu_con,
            ),
        )
        return int(cur.fetchone()[0])


def search_top_k(
    query_vector: np.ndarray,
    ma_mon_hoc: str,
    top_k: int = 10,
    ten_model: str | None = None,
    ef_search: int | None = None,
) -> list[dict]:
    """Tìm Top-k câu hỏi gần nghĩa nhất trong cùng môn học (dùng cho STS)."""
    vec = _validate_vector(query_vector)
    if top_k < 1:
        raise ValueError("top_k phải lớn hơn hoặc bằng 1.")
    ma_mon = _chuan_ma_mon(ma_mon_hoc)
    if not ma_mon:
        raise ValueError("Thiếu mã học phần.")

    where_clauses = [
        "c.ma_mon_hoc = %s",
        "ch.trang_thai = TRUE",
        "ch.vector_noi_dung IS NOT NULL",
        _DIEU_KIEN_KHONG_PHAI_CHA,
    ]
    where_params: list = [ma_mon]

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
            1 - (ch.vector_noi_dung <=> %s) AS diem_tuong_dong,
            ch.ma_cau_cha,
            ch.thu_tu_y,
            COALESCE(cha.noi_dung, '') AS noi_dung_cha,
            UPPER(COALESCE(cha.dap_an->>'loai_cau', '')) AS loai_nhom,
            LOWER(COALESCE(cha.dap_an->>'kieu_hien_thi', '')) AS kieu_hien_thi
        FROM cau_hoi ch
        JOIN chuong c ON ch.ma_chuong = c.ma_chuong
        LEFT JOIN muc_do_bloom b ON ch.ma_muc_do = b.ma_muc_do
        LEFT JOIN cau_hoi cha ON ch.ma_cau_cha = cha.ma_cau_hoi
        WHERE {' AND '.join(where_clauses)}
        ORDER BY ch.vector_noi_dung <=> %s ASC
        LIMIT %s
    """
    params = [vec, *where_params, vec, top_k]

    with _db_cursor() as cur:
        _dat_hnsw_ef_search(cur, top_k, ef_search)
        cur.execute(sql, params)
        rows = cur.fetchall()

    return [
        {
            "ma_cau_hoi": int(r[0]),
            "ma_chuong": int(r[1]),
            "ma_mon_hoc": r[2] or ma_mon,
            "ten_chuong": r[3] or "",
            "ma_muc_do": int(r[4]) if r[4] is not None else None,
            "ten_muc_do": r[5] or "",
            "clo": r[6] or "",
            "noi_dung": r[7],
            "dap_an": r[8] if isinstance(r[8], dict) else {},
            "diem_tuong_dong": float(r[9]),
            "ma_cau_cha": int(r[10]) if len(r) > 10 and r[10] is not None else None,
            "thu_tu_y": int(r[11]) if len(r) > 11 and r[11] is not None else None,
            "noi_dung_cha": (r[12] or "") if len(r) > 12 else "",
            "loai_nhom": (r[13] or "") if len(r) > 13 else "",
            "kieu_hien_thi": (r[14] or "") if len(r) > 14 else "",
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
    ef_search: int | None = None,
) -> list[dict]:
    """Lọc thô Top-k ứng viên cho Module 2 (STR), hỗ trợ 1 môn hoặc tất cả môn."""
    vec = _validate_vector(query_vector)
    if top_k < 1:
        raise ValueError("top_k phải lớn hơn hoặc bằng 1.")

    where_clauses = [
        "ch.trang_thai = TRUE",
        "ch.vector_noi_dung IS NOT NULL",
        _DIEU_KIEN_KHONG_PHAI_CHA,
    ]
    where_params: list = []

    ma_mon = _chuan_ma_mon(ma_mon_hoc)
    if ma_mon:
        where_clauses.append("c.ma_mon_hoc = %s")
        where_params.append(ma_mon)

    if ma_chuong is not None:
        where_clauses.append("ch.ma_chuong = %s")
        where_params.append(int(ma_chuong))

    if loai_cau:
        where_clauses.append("UPPER(COALESCE(ch.dap_an->>'loai_cau', 'ESSAY')) = %s")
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
            1 - (ch.vector_noi_dung <=> %s) AS diem_tuong_dong,
            ch.ma_cau_cha,
            ch.thu_tu_y,
            COALESCE(cha.noi_dung, '') AS noi_dung_cha,
            UPPER(COALESCE(cha.dap_an->>'loai_cau', '')) AS loai_nhom,
            LOWER(COALESCE(cha.dap_an->>'kieu_hien_thi', '')) AS kieu_hien_thi
        FROM cau_hoi ch
        JOIN chuong c ON ch.ma_chuong = c.ma_chuong
        LEFT JOIN mon_hoc m ON c.ma_mon_hoc = m.ma_mon_hoc
        JOIN muc_do_bloom b ON ch.ma_muc_do = b.ma_muc_do
        LEFT JOIN cau_hoi cha ON ch.ma_cau_cha = cha.ma_cau_hoi
        WHERE {' AND '.join(where_clauses)}
        ORDER BY ch.vector_noi_dung <=> %s ASC
        LIMIT %s
    """
    params = [vec, *where_params, vec, top_k]

    with _db_cursor() as cur:
        _dat_hnsw_ef_search(cur, top_k, ef_search)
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
            "ma_cau_cha": int(r[12]) if len(r) > 12 and r[12] is not None else None,
            "thu_tu_y": int(r[13]) if len(r) > 13 and r[13] is not None else None,
            "noi_dung_cha": (r[14] or "") if len(r) > 14 else "",
            "loai_nhom": (r[15] or "") if len(r) > 15 else "",
            "kieu_hien_thi": (r[16] or "") if len(r) > 16 else "",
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
    try:
        with _db_cursor() as cur:
            cur.execute(
                sql,
                (ma_cau_hoi_goc, noi_dung_kiem_tra, ma_cau_hoi_trung, diem, thuat_toan_su_dung),
            )
            return int(cur.fetchone()[0])
    except psycopg2.IntegrityError as err:
        if err.pgcode == "23503":
            raise ValueError(
                "Không thể ghi log trùng lặp: ma_cau_hoi_trung hoặc ma_cau_hoi_goc không tồn tại."
            ) from err
        raise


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
            "SELECT ma_chuong FROM chuong WHERE ma_mon_hoc = %s AND LOWER(ten_chuong) = LOWER(%s) LIMIT 1",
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


def _chuan_ten_chuong_dau_vao(chuong: str | int) -> str:
    if isinstance(chuong, float) and chuong.is_integer():
        gt = str(int(chuong))
    else:
        gt = str(chuong or "").strip()
    if not gt:
        raise ValueError("Thiếu thông tin chương / chủ đề.")
    if len(gt) > MAX_TEN_CHUONG:
        raise ValueError(
            f"Tên chương vượt quá giới hạn {MAX_TEN_CHUONG} ký tự (nhận {len(gt)} ký tự)."
        )
    return gt


def _find_or_create_chapter_on_cursor(cur, ma_mon: str, chuong: str | int) -> int:
    gt = _chuan_ten_chuong_dau_vao(chuong)
    if gt.isascii() and gt.isdigit():
        thu_tu = int(gt)
        if not (1 <= thu_tu <= 2_147_483_647):
            raise ValueError("Số thứ tự chương nằm ngoài giới hạn cho phép.")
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


def find_or_create_chapter(ma_mon_hoc: str, chuong: str | int) -> int:
    """Tìm ma_chuong theo số thứ tự hoặc tên; nếu chưa có thì tự tạo mới trong học phần."""
    ma_mon = _chuan_ma_mon(ma_mon_hoc)
    if not ma_mon:
        raise ValueError("Thiếu mã học phần.")

    gt = _chuan_ten_chuong_dau_vao(chuong)
    with _db_cursor() as cur:
        cur.execute("SELECT 1 FROM mon_hoc WHERE ma_mon_hoc = %s", (ma_mon,))
        if cur.fetchone() is None:
            raise ValueError(
                f"Học phần '{ma_mon}' chưa tồn tại trong cơ sở dữ liệu. Hãy tạo học phần trước."
            )
        return _find_or_create_chapter_on_cursor(cur, ma_mon, gt)


def insert_question_group(
    ma_mon_hoc: str,
    ban_ghi_cha: dict,
    ds_con: list[dict],
) -> dict:
    """Lưu trọn gói dòng Cha và các ý Con trong 1 transaction PostgreSQL duy nhất (lỗi ý con -> rollback cả Cha)."""
    ma_mon = _chuan_ma_mon(ma_mon_hoc)
    if not ma_mon:
        raise ValueError("Thiếu mã học phần.")
    if not ds_con:
        raise ValueError("Nhóm câu hỏi phải có ít nhất 1 ý con.")

    _validate_hash(ban_ghi_cha["ma_bam"])
    vecs_con: list[np.ndarray] = []
    for con in ds_con:
        _validate_hash(con["ma_bam"])
        vecs_con.append(_validate_vector(con["vector"]))
        if con.get("thu_tu_y") is not None and int(con["thu_tu_y"]) < 1:
            raise ValueError("thu_tu_y phải lớn hơn hoặc bằng 1.")

    sql_insert = """
        INSERT INTO cau_hoi (
            ma_chuong, ma_muc_do, noi_dung, dap_an,
            ma_bam, vector_noi_dung, ten_model, ma_cau_cha, thu_tu_y, trang_thai
        )
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, TRUE)
        RETURNING ma_cau_hoi
    """

    with _db_cursor() as cur:
        cur.execute("SELECT 1 FROM mon_hoc WHERE ma_mon_hoc = %s", (ma_mon,))
        if cur.fetchone() is None:
            raise ValueError(
                f"Học phần '{ma_mon}' chưa tồn tại trong cơ sở dữ liệu. Hãy tạo học phần trước."
            )

        cache_chuong: dict[str, int] = {}

        def _chuong_id(chuong_val: str | int) -> int:
            khoa = str(chuong_val).strip().casefold()
            if khoa not in cache_chuong:
                cache_chuong[khoa] = _find_or_create_chapter_on_cursor(cur, ma_mon, chuong_val)
            return cache_chuong[khoa]

        ma_ch_cha = _chuong_id(ban_ghi_cha["chuong"])
        cur.execute(
            """
            SELECT ch.ma_cau_hoi
            FROM cau_hoi ch
            WHERE ch.ma_chuong = %s AND ch.ma_bam = %s AND ch.trang_thai = TRUE
            LIMIT 1
            """,
            (ma_ch_cha, ban_ghi_cha["ma_bam"]),
        )
        row_cha = cur.fetchone()
        if row_cha is not None:
            raise ValueError(
                f"Đề dẫn Cha bị trùng mã băm với một nhóm câu hỏi đang hoạt động trong cùng chương (#{int(row_cha[0])})."
            )

        cur.execute(
            sql_insert,
            (
                ma_ch_cha,
                int(ban_ghi_cha["ma_muc_do"]),
                ban_ghi_cha["noi_dung"],
                Json(ban_ghi_cha["dap_an"]),
                ban_ghi_cha["ma_bam"],
                None,
                None,
                None,
                None,
            ),
        )
        ma_cau_cha = int(cur.fetchone()[0])

        cac_ma_con: list[int] = []
        for idx, (con, vec) in enumerate(zip(ds_con, vecs_con), start=1):
            ma_ch_con = _chuong_id(con["chuong"])
            thu_tu = int(con["thu_tu_y"]) if con.get("thu_tu_y") is not None else idx
            cur.execute(
                sql_insert,
                (
                    ma_ch_con,
                    int(con["ma_muc_do"]),
                    con["noi_dung"],
                    Json(con["dap_an"]),
                    con["ma_bam"],
                    vec,
                    con.get("ten_model"),
                    ma_cau_cha,
                    thu_tu,
                ),
            )
            cac_ma_con.append(int(cur.fetchone()[0]))

    return {"ma_cau_cha": ma_cau_cha, "cac_ma_con": cac_ma_con}
    
def get_exam_candidates(
    ma_mon_hoc: str,
    *,
    loai_cau: str | None = None,
    exclude_last_n_exams: int = 0,
) -> list[dict]:
    """Lấy toàn bộ bể câu hỏi hợp lệ của môn học, kèm số lần đã dùng và lọc câu trong N đề gần nhất."""
    ma_mon = _chuan_ma_mon(ma_mon_hoc)
    if not ma_mon:
        raise ValueError("Thiếu mã học phần.")
    if exclude_last_n_exams < 0:
        raise ValueError("exclude_last_n_exams không được âm.")

    where_clauses = [
        "c.ma_mon_hoc = %s",
        "ch.trang_thai = TRUE",
        "ch.vector_noi_dung IS NOT NULL",
        _DIEU_KIEN_KHONG_PHAI_CHA,
        "(ch.ma_cau_cha IS NULL OR cha.trang_thai = TRUE)",
    ]
    params: list = [ma_mon]

    if loai_cau:
        where_clauses.append("UPPER(COALESCE(ch.dap_an->>'loai_cau', 'ESSAY')) = %s")
        params.append(loai_cau.strip().upper())

    if exclude_last_n_exams > 0:
        where_clauses.append(
            """
            NOT EXISTS (
                SELECT 1
                FROM chi_tiet_de_thi ct
                JOIN (
                    SELECT ma_de_thi
                    FROM de_thi
                    WHERE ma_mon_hoc = %s
                    ORDER BY ngay_tao DESC, ma_de_thi DESC
                    LIMIT %s
                ) de_gan ON ct.ma_de_thi = de_gan.ma_de_thi
                LEFT JOIN cau_hoi ch_dung ON ch_dung.ma_cau_hoi = ct.ma_cau_hoi
                WHERE ct.ma_cau_hoi = ch.ma_cau_hoi
                   OR (ch.ma_cau_cha IS NOT NULL AND ch_dung.ma_cau_cha = ch.ma_cau_cha)
            )
            """
        )
        params.extend([ma_mon, int(exclude_last_n_exams)])

    sql = f"""
        WITH ung_vien_hop_le AS (
            SELECT
                ch.ma_cau_hoi,
                c.ma_mon_hoc,
                COALESCE(m.ten_mon_hoc, c.ma_mon_hoc) AS ten_mon_hoc,
                ch.ma_chuong,
                c.thu_tu AS thu_tu_chuong,
                c.ten_chuong,
                ch.ma_muc_do,
                b.ten_muc_do,
                COALESCE(ch.dap_an->>'clo', '') AS clo,
                UPPER(COALESCE(ch.dap_an->>'loai_cau', 'ESSAY')) AS loai_cau,
                ch.noi_dung,
                ch.dap_an,
                COALESCE(td.so_lan_da_dung, 0) AS so_lan_da_dung,
                ch.ma_cau_cha,
                ch.thu_tu_y,
                COALESCE(cha.noi_dung, '') AS noi_dung_cha,
                UPPER(COALESCE(cha.dap_an->>'loai_cau', '')) AS loai_nhom,
                LOWER(COALESCE(cha.dap_an->>'kieu_hien_thi', '')) AS kieu_hien_thi
            FROM cau_hoi ch
            JOIN chuong c ON ch.ma_chuong = c.ma_chuong
            JOIN mon_hoc m ON c.ma_mon_hoc = m.ma_mon_hoc
            JOIN muc_do_bloom b ON ch.ma_muc_do = b.ma_muc_do
            LEFT JOIN cau_hoi cha ON ch.ma_cau_cha = cha.ma_cau_hoi
            LEFT JOIN (
                SELECT ma_cau_hoi, COUNT(*) AS so_lan_da_dung
                FROM chi_tiet_de_thi
                GROUP BY ma_cau_hoi
            ) td ON td.ma_cau_hoi = ch.ma_cau_hoi
            WHERE {' AND '.join(where_clauses)}
        )
        SELECT
            uv.ma_cau_hoi,
            uv.ma_mon_hoc,
            uv.ten_mon_hoc,
            uv.ma_chuong,
            uv.thu_tu_chuong,
            uv.ten_chuong,
            uv.ma_muc_do,
            uv.ten_muc_do,
            uv.clo,
            uv.loai_cau,
            uv.noi_dung,
            uv.dap_an,
            uv.so_lan_da_dung,
            uv.ma_cau_cha,
            uv.thu_tu_y,
            uv.noi_dung_cha,
            uv.loai_nhom,
            uv.kieu_hien_thi
        FROM ung_vien_hop_le uv
        WHERE uv.ma_cau_cha IS NULL
           OR (
               SELECT COUNT(*)
               FROM ung_vien_hop_le uv2
               WHERE uv2.ma_cau_cha = uv.ma_cau_cha
           ) = (
               SELECT COUNT(*)
               FROM cau_hoi con_all
               WHERE con_all.ma_cau_cha = uv.ma_cau_cha
                 AND con_all.trang_thai = TRUE
           )
        ORDER BY uv.ma_cau_hoi ASC
    """

    with _db_cursor() as cur:
        cur.execute(sql, params)
        rows = cur.fetchall()

    return [
        {
            "ma_cau_hoi": int(r[0]),
            "ma_mon_hoc": r[1],
            "ten_mon_hoc": r[2],
            "ma_chuong": int(r[3]),
            "thu_tu_chuong": int(r[4]),
            "ten_chuong": r[5],
            "ma_muc_do": int(r[6]),
            "ten_muc_do": r[7],
            "clo": r[8] or "",
            "loai_cau": r[9] or "ESSAY",
            "noi_dung": r[10],
            "dap_an": r[11] if isinstance(r[11], dict) else {},
            "so_lan_da_dung": int(r[12]),
            "ma_cau_cha": int(r[13]) if len(r) > 13 and r[13] is not None else None,
            "thu_tu_y": int(r[14]) if len(r) > 14 and r[14] is not None else None,
            "noi_dung_cha": (r[15] or "") if len(r) > 15 else "",
            "loai_nhom": (r[16] or "") if len(r) > 16 else "",
            "kieu_hien_thi": (r[17] or "") if len(r) > 17 else "",
        }
        for r in rows
    ]


def get_conflict_pairs(
    question_ids: list[int],
    max_similarity: float,
) -> list[tuple[int, int, float]]:
    """Tìm tất cả cặp câu hỏi có độ tương đồng cosine vượt ngưỡng max_similarity trên pgvector."""
    ids = sorted({int(x) for x in question_ids})
    if len(ids) < 2:
        return []
    if not (0.0 < float(max_similarity) <= 1.0):
        raise ValueError("max_similarity phải nằm trong khoảng (0.0, 1.0].")

    sql = """
        SELECT
            a.ma_cau_hoi,
            b.ma_cau_hoi,
            1 - (a.vector_noi_dung <=> b.vector_noi_dung) AS diem_tuong_dong
        FROM cau_hoi a
        JOIN cau_hoi b ON a.ma_cau_hoi < b.ma_cau_hoi
        WHERE a.ma_cau_hoi = ANY(%s)
          AND b.ma_cau_hoi = ANY(%s)
          AND a.vector_noi_dung IS NOT NULL
          AND b.vector_noi_dung IS NOT NULL
          AND a.ten_model IS NOT DISTINCT FROM b.ten_model
          AND (a.ma_cau_cha IS NULL OR b.ma_cau_cha IS NULL OR a.ma_cau_cha <> b.ma_cau_cha)
          AND (1 - (a.vector_noi_dung <=> b.vector_noi_dung)) > %s
        ORDER BY diem_tuong_dong DESC
    """
    with _db_cursor() as cur:
        cur.execute(sql, (ids, ids, float(max_similarity)))
        rows = cur.fetchall()

    return [(int(r[0]), int(r[1]), float(r[2])) for r in rows]


def get_max_pair_similarity(question_ids: list[int]) -> dict | None:
    """Tìm cặp câu có độ tương đồng cosine cao nhất trong danh sách câu hỏi đã chọn của đề."""
    ids = sorted({int(x) for x in question_ids})
    if len(ids) < 2:
        return None

    sql = """
        SELECT
            a.ma_cau_hoi,
            b.ma_cau_hoi,
            1 - (a.vector_noi_dung <=> b.vector_noi_dung) AS diem_tuong_dong
        FROM cau_hoi a
        JOIN cau_hoi b ON a.ma_cau_hoi < b.ma_cau_hoi
        WHERE a.ma_cau_hoi = ANY(%s)
          AND b.ma_cau_hoi = ANY(%s)
          AND a.vector_noi_dung IS NOT NULL
          AND b.vector_noi_dung IS NOT NULL
          AND a.ten_model IS NOT DISTINCT FROM b.ten_model
          AND (a.ma_cau_cha IS NULL OR b.ma_cau_cha IS NULL OR a.ma_cau_cha <> b.ma_cau_cha)
        ORDER BY diem_tuong_dong DESC
        LIMIT 1
    """
    with _db_cursor() as cur:
        cur.execute(sql, (ids, ids))
        row = cur.fetchone()

    if row is None:
        return None
    return {
        "ma_cau_a": int(row[0]),
        "ma_cau_b": int(row[1]),
        "diem_tuong_dong": round(float(row[2]), 4),
    }


def save_exam(
    ma_de_thi: str,
    ma_mon_hoc: str,
    tieu_de: str,
    thoi_gian_lam_bai: int,
    chi_tiet: list[dict],
) -> dict:
    """Lưu đề thi gốc vào de_thi và chi_tiet_de_thi trong 1 Transaction duy nhất."""
    ma_de = str(ma_de_thi or "").strip()
    ma_mon = _chuan_ma_mon(ma_mon_hoc)
    td = str(tieu_de or "").strip()
    if not ma_de:
        raise ValueError("Thiếu mã đề thi (ma_de_thi).")
    if not ma_mon:
        raise ValueError("Thiếu mã học phần (ma_mon_hoc).")
    if not td:
        raise ValueError("Thiếu tiêu đề đề thi.")
    if int(thoi_gian_lam_bai) < 1:
        raise ValueError("thoi_gian_lam_bai phải lớn hơn hoặc bằng 1.")
    if not chi_tiet:
        raise ValueError("Đề thi phải có ít nhất 1 câu hỏi.")

    tong_so_cau = len(chi_tiet)
    cac_ma_cau = [int(item["ma_cau_hoi"]) for item in chi_tiet]
    if len(cac_ma_cau) != len(set(cac_ma_cau)):
        raise ValueError("Danh sách chi_tiet có ma_cau_hoi bị trùng lặp.")
    cac_thu_tu = [
        int(item.get("thu_tu", idx)) for idx, item in enumerate(chi_tiet, start=1)
    ]
    if len(cac_thu_tu) != len(set(cac_thu_tu)):
        raise ValueError("Danh sách chi_tiet có thu_tu bị trùng lặp.")

    with _db_cursor() as cur:
        cur.execute("SELECT 1 FROM mon_hoc WHERE ma_mon_hoc = %s", (ma_mon,))
        if cur.fetchone() is None:
            raise ValueError(f"Học phần '{ma_mon}' chưa tồn tại trong cơ sở dữ liệu.")

        cur.execute(
            f"""
            SELECT COUNT(*)
            FROM cau_hoi ch
            JOIN chuong c ON ch.ma_chuong = c.ma_chuong
            WHERE ch.ma_cau_hoi = ANY(%s)
              AND c.ma_mon_hoc = %s
              AND ch.trang_thai = TRUE
              AND {_DIEU_KIEN_KHONG_PHAI_CHA}
            """,
            (cac_ma_cau, ma_mon),
        )
        so_hop_le = int(cur.fetchone()[0])
        if so_hop_le != len(cac_ma_cau):
            raise ValueError(
                f"Có câu hỏi không tồn tại, đã ngừng hoạt động hoặc không thuộc học phần '{ma_mon}'."
            )

        cur.execute(
            """
            INSERT INTO de_thi (ma_de_thi, ma_mon_hoc, tieu_de, thoi_gian_lam_bai, tong_so_cau)
            VALUES (%s, %s, %s, %s, %s)
            RETURNING ngay_tao
            """,
            (ma_de, ma_mon, td, int(thoi_gian_lam_bai), tong_so_cau),
        )
        ngay_tao = cur.fetchone()[0]

        dong_chi_tiet = [
            (
                ma_de,
                int(item["ma_cau_hoi"]),
                int(item.get("thu_tu", idx)),
                round(float(item["diem"]), 2) if item.get("diem") is not None else None,
            )
            for idx, item in enumerate(chi_tiet, start=1)
        ]
        cur.executemany(
            """
            INSERT INTO chi_tiet_de_thi (ma_de_thi, ma_cau_hoi, thu_tu, diem)
            VALUES (%s, %s, %s, %s)
            """,
            dong_chi_tiet,
        )

    return {
        "ma_de_thi": ma_de,
        "ma_mon_hoc": ma_mon,
        "tieu_de": td,
        "thoi_gian_lam_bai": int(thoi_gian_lam_bai),
        "tong_so_cau": tong_so_cau,
        "ngay_tao": ngay_tao.isoformat() if hasattr(ngay_tao, "isoformat") else str(ngay_tao),
    }


def list_exams(ma_mon_hoc: str | None = None, limit: int = 50) -> list[dict]:
    """Liệt kê các đề thi đã lưu theo thứ tự mới nhất trước."""
    if limit < 1:
        raise ValueError("limit phải lớn hơn hoặc bằng 1.")

    where_sql = ""
    params: list = []
    ma_mon = _chuan_ma_mon(ma_mon_hoc)
    if ma_mon:
        where_sql = "WHERE d.ma_mon_hoc = %s"
        params.append(ma_mon)
    params.append(int(limit))

    sql = f"""
        SELECT
            d.ma_de_thi,
            d.ma_mon_hoc,
            COALESCE(m.ten_mon_hoc, d.ma_mon_hoc) AS ten_mon_hoc,
            d.tieu_de,
            d.thoi_gian_lam_bai,
            d.tong_so_cau,
            d.ngay_tao
        FROM de_thi d
        LEFT JOIN mon_hoc m ON d.ma_mon_hoc = m.ma_mon_hoc
        {where_sql}
        ORDER BY d.ngay_tao DESC, d.ma_de_thi DESC
        LIMIT %s
    """
    with _db_cursor() as cur:
        cur.execute(sql, params)
        rows = cur.fetchall()

    return [
        {
            "ma_de_thi": r[0],
            "ma_mon_hoc": r[1],
            "ten_mon_hoc": r[2],
            "tieu_de": r[3],
            "thoi_gian_lam_bai": int(r[4]),
            "tong_so_cau": int(r[5]),
            "ngay_tao": r[6].isoformat() if hasattr(r[6], "isoformat") else str(r[6]),
        }
        for r in rows
    ]


def get_exam_detail(ma_de_thi: str) -> dict | None:
    """Lấy đầy đủ thông tin đề thi và danh sách câu hỏi đã sắp thứ tự."""
    ma_de = str(ma_de_thi or "").strip()
    if not ma_de:
        return None

    with _db_cursor() as cur:
        cur.execute(
            """
            SELECT
                d.ma_de_thi,
                d.ma_mon_hoc,
                COALESCE(m.ten_mon_hoc, d.ma_mon_hoc) AS ten_mon_hoc,
                d.tieu_de,
                d.thoi_gian_lam_bai,
                d.tong_so_cau,
                d.ngay_tao
            FROM de_thi d
            LEFT JOIN mon_hoc m ON d.ma_mon_hoc = m.ma_mon_hoc
            WHERE d.ma_de_thi = %s
            """,
            (ma_de,),
        )
        head = cur.fetchone()
        if head is None:
            return None

        cur.execute(
            """
            SELECT
                ct.thu_tu,
                ct.diem,
                ch.ma_cau_hoi,
                ch.ma_chuong,
                c.thu_tu AS thu_tu_chuong,
                c.ten_chuong,
                ch.ma_muc_do,
                b.ten_muc_do,
                COALESCE(ch.dap_an->>'clo', '') AS clo,
                UPPER(COALESCE(ch.dap_an->>'loai_cau', 'ESSAY')) AS loai_cau,
                ch.noi_dung,
                ch.dap_an,
                ch.ma_cau_cha,
                ch.thu_tu_y,
                COALESCE(cha.noi_dung, '') AS noi_dung_cha,
                UPPER(COALESCE(cha.dap_an->>'loai_cau', '')) AS loai_nhom,
                LOWER(COALESCE(cha.dap_an->>'kieu_hien_thi', '')) AS kieu_hien_thi
            FROM chi_tiet_de_thi ct
            JOIN cau_hoi ch ON ct.ma_cau_hoi = ch.ma_cau_hoi
            JOIN chuong c ON ch.ma_chuong = c.ma_chuong
            JOIN muc_do_bloom b ON ch.ma_muc_do = b.ma_muc_do
            LEFT JOIN cau_hoi cha ON ch.ma_cau_cha = cha.ma_cau_hoi
            WHERE ct.ma_de_thi = %s
            ORDER BY ct.thu_tu ASC
            """,
            (ma_de,),
        )
        rows = cur.fetchall()

    return {
        "ma_de_thi": head[0],
        "ma_mon_hoc": head[1],
        "ten_mon_hoc": head[2],
        "tieu_de": head[3],
        "thoi_gian_lam_bai": int(head[4]),
        "tong_so_cau": int(head[5]),
        "ngay_tao": head[6].isoformat() if hasattr(head[6], "isoformat") else str(head[6]),
        "cac_cau": [
            {
                "thu_tu": int(r[0]),
                "diem": float(r[1]) if r[1] is not None else 0.0,
                "ma_cau_hoi": int(r[2]),
                "ma_chuong": int(r[3]),
                "thu_tu_chuong": int(r[4]),
                "ten_chuong": r[5],
                "ma_muc_do": int(r[6]),
                "ten_muc_do": r[7],
                "clo": r[8] or "",
                "loai_cau": r[9] or "ESSAY",
                "noi_dung": r[10],
                "dap_an": r[11] if isinstance(r[11], dict) else {},
                "ma_cau_cha": int(r[12]) if len(r) > 12 and r[12] is not None else None,
                "thu_tu_y": int(r[13]) if len(r) > 13 and r[13] is not None else None,
                "noi_dung_cha": (r[14] or "") if len(r) > 14 else "",
                "loai_nhom": (r[15] or "") if len(r) > 15 else "",
                "kieu_hien_thi": (r[16] or "") if len(r) > 16 else "",
            }
            for r in rows
        ],
    }


def delete_exam(ma_de_thi: str) -> bool:
    """Xóa đề thi (chi_tiet_de_thi tự động xóa theo ON DELETE CASCADE)."""
    ma_de = str(ma_de_thi or "").strip()
    if not ma_de:
        return False
    with _db_cursor() as cur:
        cur.execute("DELETE FROM de_thi WHERE ma_de_thi = %s", (ma_de,))
        return cur.rowcount > 0

def get_overview() -> dict[str, int]:
    """Đếm tổng số câu hỏi đang hoạt động (không tính dòng đề dẫn Cha) và tổng số học phần."""
    with _db_cursor() as cur:
        cur.execute(
            f"SELECT COUNT(*) FROM cau_hoi ch WHERE ch.trang_thai = TRUE AND {_DIEU_KIEN_KHONG_PHAI_CHA}"
        )
        tong_cau_hoi = int(cur.fetchone()[0])
        cur.execute("SELECT COUNT(*) FROM mon_hoc")
        tong_mon_hoc = int(cur.fetchone()[0])
    return {"tong_cau_hoi": tong_cau_hoi, "tong_mon_hoc": tong_mon_hoc}


def get_catalog(ma_mon_hoc: str | None = None) -> dict[str, list[dict]]:
    """Lấy danh sách học phần (kèm số câu), chương và 4 mức Bloom cho UI."""
    mon_loc = _chuan_ma_mon(ma_mon_hoc) or None
    with _db_cursor() as cur:
        cur.execute(
            f"""
            SELECT m.ma_mon_hoc, m.ten_mon_hoc, COUNT(ch.ma_cau_hoi) AS so_cau
            FROM mon_hoc m
            LEFT JOIN chuong c ON c.ma_mon_hoc = m.ma_mon_hoc
            LEFT JOIN cau_hoi ch
                ON ch.ma_chuong = c.ma_chuong
                AND ch.trang_thai = TRUE
                AND {_DIEU_KIEN_KHONG_PHAI_CHA}
            GROUP BY m.ma_mon_hoc, m.ten_mon_hoc
            ORDER BY m.ma_mon_hoc
            """
        )
        mon_hoc = [
            {"ma_mon_hoc": r[0], "ten_mon_hoc": r[1], "so_cau": int(r[2])}
            for r in cur.fetchall()
        ]

        if mon_loc:
            cur.execute(
                """
                SELECT ma_chuong, ma_mon_hoc, thu_tu, ten_chuong
                FROM chuong
                WHERE ma_mon_hoc = %s
                ORDER BY thu_tu, ma_chuong
                """,
                (mon_loc,),
            )
        else:
            cur.execute(
                """
                SELECT ma_chuong, ma_mon_hoc, thu_tu, ten_chuong
                FROM chuong
                ORDER BY ma_mon_hoc, thu_tu, ma_chuong
                """
            )
        chuong = [
            {
                "ma_chuong": int(r[0]),
                "ma_mon_hoc": r[1],
                "thu_tu": int(r[2]),
                "ten_chuong": r[3],
            }
            for r in cur.fetchall()
        ]

        cur.execute(
            "SELECT ma_muc_do, ten_muc_do FROM muc_do_bloom ORDER BY ma_muc_do"
        )
        bloom = [
            {"ma_muc_do": int(r[0]), "ten_muc_do": r[1]}
            for r in cur.fetchall()
        ]

    return {"mon_hoc": mon_hoc, "chuong": chuong, "bloom": bloom}


def create_subject(
    ma_mon_hoc: str,
    ten_mon_hoc: str,
    mo_ta: str | None = None,
) -> dict:
    """Thêm một học phần mới vào bảng mon_hoc."""
    ma = _chuan_ma_mon(ma_mon_hoc).replace(" ", "")
    ten = str(ten_mon_hoc or "").strip()
    if not ma or not ten:
        raise ValueError("Mã học phần và tên học phần không được để trống.")

    try:
        with _db_cursor() as cur:
            cur.execute("SELECT 1 FROM mon_hoc WHERE ma_mon_hoc = %s", (ma,))
            if cur.fetchone():
                raise ValueError(f"Mã học phần '{ma}' đã tồn tại.")
            cur.execute(
                "INSERT INTO mon_hoc (ma_mon_hoc, ten_mon_hoc, mo_ta) VALUES (%s, %s, %s)",
                (ma, ten, (mo_ta or "").strip() or None),
            )
    except psycopg2.IntegrityError as err:
        if err.pgcode == "23505":
            raise ValueError(f"Mã học phần '{ma}' đã tồn tại.") from err
        raise

    return {"ma_mon_hoc": ma, "ten_mon_hoc": ten, "so_cau": 0}


def list_questions(
    ma_mon_hoc: str,
    *,
    ma_chuong: int | None = None,
    bloom: int | None = None,
    loai_cau: str | None = None,
    tu_khoa: str | None = None,
    trang: int = 1,
    kich_thuoc_trang: int = 20,
) -> dict:
    """Liệt kê câu hỏi theo trang ở cấp đơn vị gốc (câu đơn + đề dẫn Cha), kèm đủ ý con."""
    ma_mon = _chuan_ma_mon(ma_mon_hoc)
    if not ma_mon:
        raise ValueError("Thiếu mã học phần.")

    so_trang = int(trang)
    if so_trang < 1:
        raise ValueError("trang phải lớn hơn hoặc bằng 1.")

    kich_thuoc = int(kich_thuoc_trang)
    if not (1 <= kich_thuoc <= 50):
        raise ValueError("kich_thuoc_trang phải nằm trong khoảng 1..50.")

    if ma_chuong is not None and int(ma_chuong) < 1:
        raise ValueError("ma_chuong phải lớn hơn hoặc bằng 1.")
    if bloom is not None and not (1 <= int(bloom) <= 4):
        raise ValueError("bloom phải nằm trong khoảng 1..4.")

    loai_chuan = str(loai_cau or "").strip().upper()
    if loai_chuan and loai_chuan not in _LOAI_CAU_LOC_HOP_LE:
        raise ValueError(
            "loai_cau chỉ chấp nhận MCQ, ESSAY, GROUP_MCQ, GROUP_ESSAY, "
            "GROUP_ESSAY_NHIEU_Y hoặc GROUP_ESSAY_CHUM."
        )

    where_clauses = [
        "c.ma_mon_hoc = %s",
        "ch.trang_thai = TRUE",
        "ch.ma_cau_cha IS NULL",
    ]
    params: list = [ma_mon]

    if loai_chuan == "MCQ":
        where_clauses.append("UPPER(COALESCE(ch.dap_an->>'loai_cau', 'ESSAY')) = 'MCQ'")
    elif loai_chuan == "ESSAY":
        where_clauses.append("UPPER(COALESCE(ch.dap_an->>'loai_cau', 'ESSAY')) = 'ESSAY'")
    elif loai_chuan == "GROUP_MCQ":
        where_clauses.append("UPPER(COALESCE(ch.dap_an->>'loai_cau', '')) = 'GROUP_MCQ'")
    elif loai_chuan == "GROUP_ESSAY":
        where_clauses.append("UPPER(COALESCE(ch.dap_an->>'loai_cau', '')) = 'GROUP_ESSAY'")
    elif loai_chuan == "GROUP_ESSAY_NHIEU_Y":
        where_clauses.append("UPPER(COALESCE(ch.dap_an->>'loai_cau', '')) = 'GROUP_ESSAY'")
        where_clauses.append("LOWER(COALESCE(ch.dap_an->>'kieu_hien_thi', '')) <> 'chum'")
    elif loai_chuan == "GROUP_ESSAY_CHUM":
        where_clauses.append("UPPER(COALESCE(ch.dap_an->>'loai_cau', '')) = 'GROUP_ESSAY'")
        where_clauses.append("LOWER(COALESCE(ch.dap_an->>'kieu_hien_thi', '')) = 'chum'")

    if ma_chuong is not None:
        ch_id = int(ma_chuong)
        where_clauses.append(
            """(
                ch.ma_chuong = %s
                OR EXISTS (
                    SELECT 1 FROM cau_hoi con
                    WHERE con.ma_cau_cha = ch.ma_cau_hoi
                      AND con.trang_thai = TRUE
                      AND con.ma_chuong = %s
                )
            )"""
        )
        params.extend([ch_id, ch_id])

    if bloom is not None:
        b_id = int(bloom)
        where_clauses.append(
            """(
                (UPPER(COALESCE(ch.dap_an->>'loai_cau', 'ESSAY')) NOT IN ('GROUP_ESSAY', 'GROUP_MCQ') AND ch.ma_muc_do = %s)
                OR (
                    UPPER(COALESCE(ch.dap_an->>'loai_cau', 'ESSAY')) IN ('GROUP_ESSAY', 'GROUP_MCQ') AND EXISTS (
                        SELECT 1 FROM cau_hoi con
                        WHERE con.ma_cau_cha = ch.ma_cau_hoi
                          AND con.trang_thai = TRUE
                          AND con.ma_muc_do = %s
                    )
                )
            )"""
        )
        params.extend([b_id, b_id])

    tu_khoa_sach = str(tu_khoa or "").strip()
    if tu_khoa_sach:
        mau_ilike = _escape_ilike(tu_khoa_sach)
        where_clauses.append(
            """(
                ch.noi_dung ILIKE %s ESCAPE '\\'
                OR EXISTS (
                    SELECT 1 FROM cau_hoi con
                    WHERE con.ma_cau_cha = ch.ma_cau_hoi
                      AND con.trang_thai = TRUE
                      AND con.noi_dung ILIKE %s ESCAPE '\\'
                )
            )"""
        )
        params.extend([mau_ilike, mau_ilike])

    where_sql = " AND ".join(where_clauses)
    offset = (so_trang - 1) * kich_thuoc

    with _db_cursor() as cur:
        cur.execute(
            f"""
            SELECT
                COUNT(*) AS tong_don_vi,
                COALESCE(SUM(
                    CASE
                        WHEN UPPER(COALESCE(ch.dap_an->>'loai_cau', 'ESSAY')) IN ('GROUP_ESSAY', 'GROUP_MCQ')
                        THEN (
                            SELECT COUNT(*)
                            FROM cau_hoi con
                            WHERE con.ma_cau_cha = ch.ma_cau_hoi AND con.trang_thai = TRUE
                        )
                        ELSE 1
                    END
                ), 0) AS tong_cau_hoi
            FROM cau_hoi ch
            JOIN chuong c ON ch.ma_chuong = c.ma_chuong
            WHERE {where_sql}
            """,
            params,
        )
        count_row = cur.fetchone()
        tong_don_vi = int(count_row[0]) if count_row and count_row[0] is not None else 0
        tong_cau_hoi = int(count_row[1]) if count_row and count_row[1] is not None else 0
        tong_trang = math.ceil(tong_don_vi / kich_thuoc) if tong_don_vi > 0 else 0

        if tong_don_vi == 0 or offset >= tong_don_vi:
            return {
                "tong_don_vi": tong_don_vi,
                "tong_cau_hoi": tong_cau_hoi,
                "trang": so_trang,
                "kich_thuoc_trang": kich_thuoc,
                "tong_trang": tong_trang,
                "danh_sach": [],
            }

        cur.execute(
            f"""
            SELECT
                ch.ma_cau_hoi,
                c.ma_mon_hoc,
                ch.ma_chuong,
                c.thu_tu AS thu_tu_chuong,
                COALESCE(c.ten_chuong, '') AS ten_chuong,
                ch.ma_muc_do,
                COALESCE(b.ten_muc_do, '') AS ten_muc_do,
                COALESCE(ch.dap_an->>'clo', '') AS clo,
                UPPER(COALESCE(ch.dap_an->>'loai_cau', 'ESSAY')) AS loai_cau,
                LOWER(COALESCE(ch.dap_an->>'kieu_hien_thi', '')) AS kieu_hien_thi,
                ch.noi_dung,
                ch.dap_an,
                ch.ngay_tao,
                (
                    SELECT COUNT(DISTINCT ct.ma_de_thi)
                    FROM chi_tiet_de_thi ct
                    WHERE ct.ma_cau_hoi = ch.ma_cau_hoi
                       OR ct.ma_cau_hoi IN (
                           SELECT con_ct.ma_cau_hoi
                           FROM cau_hoi con_ct
                           WHERE con_ct.ma_cau_cha = ch.ma_cau_hoi
                       )
                ) AS so_de_dang_dung
            FROM cau_hoi ch
            JOIN chuong c ON ch.ma_chuong = c.ma_chuong
            LEFT JOIN muc_do_bloom b ON ch.ma_muc_do = b.ma_muc_do
            WHERE {where_sql}
            ORDER BY ch.ma_cau_hoi DESC
            LIMIT %s OFFSET %s
            """,
            [*params, kich_thuoc, offset],
        )
        root_rows = cur.fetchall()

        danh_sach: list[dict] = []
        parent_ids: list[int] = []
        for r in root_rows:
            loai = (r[8] or "ESSAY").upper()
            la_nhom = loai in _LOAI_CAU_CHA
            ma_id = int(r[0])
            if la_nhom:
                parent_ids.append(ma_id)
            danh_sach.append(
                {
                    "ma_cau_hoi": ma_id,
                    "la_nhom": la_nhom,
                    "ma_mon_hoc": r[1] or ma_mon,
                    "ma_chuong": int(r[2]),
                    "thu_tu_chuong": int(r[3]),
                    "ten_chuong": r[4] or "",
                    "ma_muc_do": int(r[5]) if r[5] is not None else None,
                    "ten_muc_do": r[6] or "",
                    "clo": r[7] or "",
                    "loai_cau": loai,
                    "kieu_hien_thi": (r[9] or "").lower(),
                    "noi_dung": r[10],
                    "dap_an": r[11] if isinstance(r[11], dict) else {},
                    "ngay_tao": r[12].isoformat() if hasattr(r[12], "isoformat") else str(r[12] or ""),
                    "so_de_dang_dung": int(r[13]) if len(r) > 13 and r[13] is not None else 0,
                    "cac_y_con": [],
                }
            )

        if parent_ids:
            cur.execute(
                """
                SELECT
                    con.ma_cau_hoi,
                    con.ma_cau_cha,
                    con.thu_tu_y,
                    c.ma_mon_hoc,
                    con.ma_chuong,
                    c.thu_tu AS thu_tu_chuong,
                    COALESCE(c.ten_chuong, '') AS ten_chuong,
                    con.ma_muc_do,
                    COALESCE(b.ten_muc_do, '') AS ten_muc_do,
                    COALESCE(con.dap_an->>'clo', '') AS clo,
                    UPPER(COALESCE(con.dap_an->>'loai_cau', 'ESSAY')) AS loai_cau,
                    con.noi_dung,
                    con.dap_an
                FROM cau_hoi con
                JOIN chuong c ON con.ma_chuong = c.ma_chuong
                LEFT JOIN muc_do_bloom b ON con.ma_muc_do = b.ma_muc_do
                WHERE con.ma_cau_cha = ANY(%s)
                  AND con.trang_thai = TRUE
                ORDER BY con.ma_cau_cha ASC, COALESCE(con.thu_tu_y, 0) ASC, con.ma_cau_hoi ASC
                """,
                (parent_ids,),
            )
            con_theo_cha: dict[int, list[dict]] = {}
            for r in cur.fetchall():
                cha_id = int(r[1])
                con_theo_cha.setdefault(cha_id, []).append(
                    {
                        "ma_cau_hoi": int(r[0]),
                        "ma_cau_cha": cha_id,
                        "thu_tu_y": int(r[2]) if r[2] is not None else None,
                        "ma_mon_hoc": r[3] or ma_mon,
                        "ma_chuong": int(r[4]),
                        "thu_tu_chuong": int(r[5]),
                        "ten_chuong": r[6] or "",
                        "ma_muc_do": int(r[7]) if r[7] is not None else None,
                        "ten_muc_do": r[8] or "",
                        "clo": r[9] or "",
                        "loai_cau": (r[10] or "ESSAY").upper(),
                        "noi_dung": r[11],
                        "dap_an": r[12] if isinstance(r[12], dict) else {},
                    }
                )
            for item in danh_sach:
                if item["la_nhom"]:
                    item["cac_y_con"] = con_theo_cha.get(item["ma_cau_hoi"], [])

    return {
        "tong_don_vi": tong_don_vi,
        "tong_cau_hoi": tong_cau_hoi,
        "trang": so_trang,
        "kich_thuoc_trang": kich_thuoc,
        "tong_trang": tong_trang,
        "danh_sach": danh_sach,
    }


def chapter_belongs_to_subject(ma_chuong: int, ma_mon_hoc: str) -> bool:
    """Kiểm tra ma_chuong có tồn tại và thuộc đúng học phần ma_mon_hoc hay không."""
    ma_mon = _chuan_ma_mon(ma_mon_hoc)
    if not ma_mon or int(ma_chuong) < 1:
        return False
    with _db_cursor() as cur:
        cur.execute(
            "SELECT 1 FROM chuong WHERE ma_chuong = %s AND ma_mon_hoc = %s",
            (int(ma_chuong), ma_mon),
        )
        return cur.fetchone() is not None


def find_by_hash_excluding_ids(
    ma_bam: str,
    ma_mon_hoc: str | None = None,
    exclude_ids: list[int] | None = None,
) -> dict | None:
    """Tìm câu hỏi đang hoạt động trùng mã băm SHA-256, loại trừ danh sách ID cho trước."""
    _validate_hash(ma_bam)
    where_clauses = ["ch.ma_bam = %s", "ch.trang_thai = TRUE"]
    params: list = [ma_bam]
    ma_mon = _chuan_ma_mon(ma_mon_hoc)
    if ma_mon:
        where_clauses.append("c.ma_mon_hoc = %s")
        params.append(ma_mon)
    bo_qua = sorted({int(x) for x in (exclude_ids or [])})
    if bo_qua:
        where_clauses.append("NOT (ch.ma_cau_hoi = ANY(%s))")
        params.append(bo_qua)

    sql = f"""
        SELECT ch.ma_cau_hoi, ch.ma_chuong, c.ma_mon_hoc, ch.noi_dung
        FROM cau_hoi ch
        JOIN chuong c ON ch.ma_chuong = c.ma_chuong
        WHERE {' AND '.join(where_clauses)}
        LIMIT 1
    """
    with _db_cursor() as cur:
        cur.execute(sql, params)
        row = cur.fetchone()
    if row is None:
        return None
    return {
        "ma_cau_hoi": int(row[0]),
        "ma_chuong": int(row[1]),
        "ma_mon_hoc": row[2] or "",
        "noi_dung": row[3],
    }


def soft_delete_question(ma_cau_hoi: int) -> dict | None:
    """Xóa mềm câu đơn hoặc cả khối nhóm Cha–Con trong 1 transaction; từ chối xóa lẻ ý con."""
    ma_id = int(ma_cau_hoi)
    if ma_id < 1:
        raise ValueError("ma_cau_hoi phải lớn hơn hoặc bằng 1.")

    with _db_cursor() as cur:
        cur.execute(
            """
            SELECT
                ch.ma_cau_hoi,
                ch.ma_cau_cha,
                UPPER(COALESCE(ch.dap_an->>'loai_cau', 'ESSAY')) AS loai_cau,
                ch.trang_thai
            FROM cau_hoi ch
            WHERE ch.ma_cau_hoi = %s
            """,
            (ma_id,),
        )
        row = cur.fetchone()
        if row is None or not bool(row[3]):
            return None
        if row[1] is not None:
            raise ValueError(
                f"Không thể xóa lẻ ý con (#{ma_id}). "
                f"Vui lòng xóa ở đơn vị câu hỏi nhóm gốc (#{int(row[1])})."
            )

        la_nhom = str(row[2] or "").upper() in _LOAI_CAU_CHA
        if la_nhom:
            cur.execute(
                """
                UPDATE cau_hoi
                SET trang_thai = FALSE
                WHERE (ma_cau_hoi = %s OR ma_cau_cha = %s)
                  AND trang_thai = TRUE
                """,
                (ma_id, ma_id),
            )
        else:
            cur.execute(
                """
                UPDATE cau_hoi
                SET trang_thai = FALSE
                WHERE ma_cau_hoi = %s
                  AND trang_thai = TRUE
                """,
                (ma_id,),
            )
        so_an = int(cur.rowcount) if cur.rowcount is not None and cur.rowcount > 0 else 1

    return {
        "da_xoa": True,
        "ma_cau_hoi": ma_id,
        "la_nhom": la_nhom,
        "so_ban_ghi_an": so_an,
    }


def _nap_don_vi_theo_id_on_cursor(cur, ma_id: int) -> dict | None:
    """Đọc đầy đủ 1 đơn vị câu hỏi đang hoạt động (kèm ý con nếu là nhóm) trên cursor hiện tại."""
    cur.execute(
        """
        SELECT
            ch.ma_cau_hoi,
            ch.ma_cau_cha,
            c.ma_mon_hoc,
            ch.ma_chuong,
            c.thu_tu AS thu_tu_chuong,
            COALESCE(c.ten_chuong, '') AS ten_chuong,
            ch.ma_muc_do,
            COALESCE(b.ten_muc_do, '') AS ten_muc_do,
            COALESCE(ch.dap_an->>'clo', '') AS clo,
            UPPER(COALESCE(ch.dap_an->>'loai_cau', 'ESSAY')) AS loai_cau,
            LOWER(COALESCE(ch.dap_an->>'kieu_hien_thi', '')) AS kieu_hien_thi,
            ch.noi_dung,
            ch.dap_an,
            ch.ngay_tao,
            ch.vector_noi_dung IS NOT NULL AS co_vector,
            (
                SELECT COUNT(DISTINCT ct.ma_de_thi)
                FROM chi_tiet_de_thi ct
                WHERE ct.ma_cau_hoi = ch.ma_cau_hoi
                   OR ct.ma_cau_hoi IN (
                       SELECT con_ct.ma_cau_hoi
                       FROM cau_hoi con_ct
                       WHERE con_ct.ma_cau_cha = ch.ma_cau_hoi
                   )
            ) AS so_de_dang_dung
        FROM cau_hoi ch
        JOIN chuong c ON ch.ma_chuong = c.ma_chuong
        LEFT JOIN muc_do_bloom b ON ch.ma_muc_do = b.ma_muc_do
        WHERE ch.ma_cau_hoi = %s
          AND ch.trang_thai = TRUE
        """,
        (ma_id,),
    )
    r = cur.fetchone()
    if r is None:
        return None

    loai = (r[9] or "ESSAY").upper()
    la_nhom = r[1] is None and loai in _LOAI_CAU_CHA
    don_vi: dict = {
        "ma_cau_hoi": int(r[0]),
        "ma_cau_cha": int(r[1]) if r[1] is not None else None,
        "la_nhom": la_nhom,
        "ma_mon_hoc": r[2] or "",
        "ma_chuong": int(r[3]),
        "thu_tu_chuong": int(r[4]),
        "ten_chuong": r[5] or "",
        "ma_muc_do": int(r[6]) if r[6] is not None else None,
        "ten_muc_do": r[7] or "",
        "clo": r[8] or "",
        "loai_cau": loai,
        "kieu_hien_thi": (r[10] or "").lower(),
        "noi_dung": r[11],
        "dap_an": r[12] if isinstance(r[12], dict) else {},
        "ngay_tao": r[13].isoformat() if hasattr(r[13], "isoformat") else str(r[13] or ""),
        "co_vector": bool(r[14]),
        "so_de_dang_dung": int(r[15]) if len(r) > 15 and r[15] is not None else 0,
        "cac_y_con": [],
    }
    if la_nhom:
        cur.execute(
            """
            SELECT
                con.ma_cau_hoi,
                con.ma_cau_cha,
                con.thu_tu_y,
                c.ma_mon_hoc,
                con.ma_chuong,
                c.thu_tu AS thu_tu_chuong,
                COALESCE(c.ten_chuong, '') AS ten_chuong,
                con.ma_muc_do,
                COALESCE(b.ten_muc_do, '') AS ten_muc_do,
                COALESCE(con.dap_an->>'clo', '') AS clo,
                UPPER(COALESCE(con.dap_an->>'loai_cau', 'ESSAY')) AS loai_cau,
                con.noi_dung,
                con.dap_an,
                con.vector_noi_dung IS NOT NULL AS co_vector
            FROM cau_hoi con
            JOIN chuong c ON con.ma_chuong = c.ma_chuong
            LEFT JOIN muc_do_bloom b ON con.ma_muc_do = b.ma_muc_do
            WHERE con.ma_cau_cha = %s
              AND con.trang_thai = TRUE
            ORDER BY COALESCE(con.thu_tu_y, 0) ASC, con.ma_cau_hoi ASC
            """,
            (ma_id,),
        )
        don_vi["cac_y_con"] = [
            {
                "ma_cau_hoi": int(cr[0]),
                "ma_cau_cha": int(cr[1]),
                "thu_tu_y": int(cr[2]) if cr[2] is not None else None,
                "ma_mon_hoc": cr[3] or don_vi["ma_mon_hoc"],
                "ma_chuong": int(cr[4]),
                "thu_tu_chuong": int(cr[5]),
                "ten_chuong": cr[6] or "",
                "ma_muc_do": int(cr[7]) if cr[7] is not None else None,
                "ten_muc_do": cr[8] or "",
                "clo": cr[9] or "",
                "loai_cau": (cr[10] or "ESSAY").upper(),
                "noi_dung": cr[11],
                "dap_an": cr[12] if isinstance(cr[12], dict) else {},
                "co_vector": bool(cr[13]) if len(cr) > 13 else True,
            }
            for cr in cur.fetchall()
        ]
    return don_vi


def get_question_unit_for_edit(ma_cau_hoi: int) -> dict | None:
    """Lấy thông tin đơn vị câu hỏi đang hoạt động để phục vụ kiểm tra và cập nhật (PUT)."""
    ma_id = int(ma_cau_hoi)
    if ma_id < 1:
        raise ValueError("ma_cau_hoi phải lớn hơn hoặc bằng 1.")
    with _db_cursor() as cur:
        return _nap_don_vi_theo_id_on_cursor(cur, ma_id)


def update_question_unit(
    ma_cau_hoi: int,
    cap_nhat_cha: dict,
    ds_con: list[dict] | None = None,
) -> dict:
    """Cập nhật câu đơn hoặc trọn gói nhóm Cha–Con trong 1 transaction PostgreSQL duy nhất."""
    ma_id = int(ma_cau_hoi)
    _validate_hash(cap_nhat_cha["ma_bam"])
    vec_cha = (
        _validate_vector(cap_nhat_cha["vector"])
        if cap_nhat_cha.get("vector") is not None
        else None
    )
    vecs_con: list[np.ndarray | None] = []
    if ds_con is not None:
        for con in ds_con:
            _validate_hash(con["ma_bam"])
            vecs_con.append(
                _validate_vector(con["vector"])
                if con.get("vector") is not None
                else None
            )

    try:
        with _db_cursor() as cur:
            if ds_con is not None:
                cur.execute(
                    """
                    UPDATE cau_hoi
                    SET ma_chuong = %s,
                        ma_muc_do = %s,
                        noi_dung = %s,
                        dap_an = %s,
                        ma_bam = %s,
                        vector_noi_dung = NULL,
                        ten_model = NULL
                    WHERE ma_cau_hoi = %s
                      AND ma_cau_cha IS NULL
                      AND trang_thai = TRUE
                    """,
                    (
                        int(cap_nhat_cha["ma_chuong"]),
                        int(cap_nhat_cha["ma_muc_do"]),
                        cap_nhat_cha["noi_dung"],
                        Json(cap_nhat_cha["dap_an"]),
                        cap_nhat_cha["ma_bam"],
                        ma_id,
                    ),
                )
                if cur.rowcount != 1:
                    raise ValueError(
                        "Không thể cập nhật nhóm câu hỏi: bản ghi không tồn tại hoặc đã bị xóa."
                    )

                if len(ds_con) >= 2:
                    cur.execute(
                        """
                        UPDATE cau_hoi
                        SET ma_bam = '__swap_' || ma_cau_hoi
                        WHERE ma_cau_cha = %s
                          AND ma_cau_hoi = ANY(%s)
                          AND trang_thai = TRUE
                        """,
                        (ma_id, [int(con["ma_cau_hoi"]) for con in ds_con]),
                    )

                for con, vec_con in zip(ds_con, vecs_con):
                    if vec_con is not None:
                        cur.execute(
                            """
                            UPDATE cau_hoi
                            SET ma_chuong = %s,
                                ma_muc_do = %s,
                                noi_dung = %s,
                                dap_an = %s,
                                ma_bam = %s,
                                vector_noi_dung = %s,
                                ten_model = %s
                            WHERE ma_cau_hoi = %s
                              AND ma_cau_cha = %s
                              AND trang_thai = TRUE
                            """,
                            (
                                int(con["ma_chuong"]),
                                int(con["ma_muc_do"]),
                                con["noi_dung"],
                                Json(con["dap_an"]),
                                con["ma_bam"],
                                vec_con,
                                con.get("ten_model"),
                                int(con["ma_cau_hoi"]),
                                ma_id,
                            ),
                        )
                    else:
                        cur.execute(
                            """
                            UPDATE cau_hoi
                            SET ma_chuong = %s,
                                ma_muc_do = %s,
                                noi_dung = %s,
                                dap_an = %s,
                                ma_bam = %s
                            WHERE ma_cau_hoi = %s
                              AND ma_cau_cha = %s
                              AND trang_thai = TRUE
                            """,
                            (
                                int(con["ma_chuong"]),
                                int(con["ma_muc_do"]),
                                con["noi_dung"],
                                Json(con["dap_an"]),
                                con["ma_bam"],
                                int(con["ma_cau_hoi"]),
                                ma_id,
                            ),
                        )
                    if cur.rowcount != 1:
                        raise ValueError(
                            f"Không thể cập nhật ý con #{int(con['ma_cau_hoi'])}: bản ghi không tồn tại hoặc đã bị xóa."
                        )
            elif vec_cha is not None:
                cur.execute(
                    """
                    UPDATE cau_hoi
                    SET ma_chuong = %s,
                        ma_muc_do = %s,
                        noi_dung = %s,
                        dap_an = %s,
                        ma_bam = %s,
                        vector_noi_dung = %s,
                        ten_model = %s
                    WHERE ma_cau_hoi = %s
                      AND ma_cau_cha IS NULL
                      AND trang_thai = TRUE
                    """,
                    (
                        int(cap_nhat_cha["ma_chuong"]),
                        int(cap_nhat_cha["ma_muc_do"]),
                        cap_nhat_cha["noi_dung"],
                        Json(cap_nhat_cha["dap_an"]),
                        cap_nhat_cha["ma_bam"],
                        vec_cha,
                        cap_nhat_cha.get("ten_model"),
                        ma_id,
                    ),
                )
                if cur.rowcount != 1:
                    raise ValueError(
                        "Không thể cập nhật câu hỏi: bản ghi không tồn tại hoặc đã bị xóa."
                    )
            else:
                cur.execute(
                    """
                    UPDATE cau_hoi
                    SET ma_chuong = %s,
                        ma_muc_do = %s,
                        noi_dung = %s,
                        dap_an = %s,
                        ma_bam = %s
                    WHERE ma_cau_hoi = %s
                      AND ma_cau_cha IS NULL
                      AND trang_thai = TRUE
                    """,
                    (
                        int(cap_nhat_cha["ma_chuong"]),
                        int(cap_nhat_cha["ma_muc_do"]),
                        cap_nhat_cha["noi_dung"],
                        Json(cap_nhat_cha["dap_an"]),
                        cap_nhat_cha["ma_bam"],
                        ma_id,
                    ),
                )
                if cur.rowcount != 1:
                    raise ValueError(
                        "Không thể cập nhật câu hỏi: bản ghi không tồn tại hoặc đã bị xóa."
                    )
            ket_qua = _nap_don_vi_theo_id_on_cursor(cur, ma_id)
    except psycopg2.IntegrityError as err:
        if err.pgcode == "23505":
            raise ValueError(
                "Nội dung sau khi sửa bị trùng mã băm với một câu hỏi đã tồn tại trong chương này."
            ) from err
        raise

    if ket_qua is None:
        raise LookupError("Không tìm thấy câu hỏi hoặc câu hỏi đã bị xóa.")
    return ket_qua