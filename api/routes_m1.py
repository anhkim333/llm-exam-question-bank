from __future__ import annotations
from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from api.schemas import (
    CauHoiPayload,
    KiemTraTrungRequest,
    LuuDanhSachRequest,
    MonHocPayload,
)
from core import db
from core.ingestion import import_data, reader
from core.sts_processing import sts

router = APIRouter(prefix="/api", tags=["Module 1 - Nhập liệu & Kiểm tra trùng (STS)"])

MAX_IMPORT_BYTES = 15 * 1024 * 1024  # 15 MB
MAX_IMPORT_QUESTIONS = 1000


@router.get("/tong-quan")
def lay_tong_quan():
    """Đếm tổng số câu hỏi đang hoạt động và tổng số học phần."""
    conn = db.get_connection()
    try:
        with conn, conn.cursor() as cur:
            cur.execute("SELECT COUNT(*) FROM cau_hoi WHERE trang_thai = TRUE")
            tong_cau_hoi = int(cur.fetchone()[0])
            cur.execute("SELECT COUNT(*) FROM mon_hoc")
            tong_mon_hoc = int(cur.fetchone()[0])
        return {"tong_cau_hoi": tong_cau_hoi, "tong_mon_hoc": tong_mon_hoc}
    finally:
        conn.close()


@router.get("/danh-muc")
def lay_danh_muc(ma_mon_hoc: str | None = None):
    """Lấy danh sách học phần (kèm số câu), chương và 4 mức Bloom cho UI."""
    conn = db.get_connection()
    try:
        with conn, conn.cursor() as cur:
            cur.execute(
                """
                SELECT m.ma_mon_hoc, m.ten_mon_hoc, COUNT(ch.ma_cau_hoi) AS so_cau
                FROM mon_hoc m
                LEFT JOIN chuong c ON c.ma_mon_hoc = m.ma_mon_hoc
                LEFT JOIN cau_hoi ch
                    ON ch.ma_chuong = c.ma_chuong AND ch.trang_thai = TRUE
                GROUP BY m.ma_mon_hoc, m.ten_mon_hoc
                ORDER BY m.ma_mon_hoc
                """
            )
            mon_hoc = [
                {"ma_mon_hoc": r[0], "ten_mon_hoc": r[1], "so_cau": int(r[2])}
                for r in cur.fetchall()
            ]

            if ma_mon_hoc:
                cur.execute(
                    """
                    SELECT ma_chuong, ma_mon_hoc, thu_tu, ten_chuong
                    FROM chuong
                    WHERE ma_mon_hoc = %s
                    ORDER BY thu_tu, ma_chuong
                    """,
                    (ma_mon_hoc.strip(),),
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
    finally:
        conn.close()


@router.post("/mon-hoc", status_code=201)
def tao_mon_hoc(payload: MonHocPayload):
    """Thêm một học phần mới vào bảng mon_hoc."""
    ma = payload.ma_mon_hoc.upper().replace(" ", "")
    conn = db.get_connection()
    try:
        with conn, conn.cursor() as cur:
            cur.execute("SELECT 1 FROM mon_hoc WHERE ma_mon_hoc = %s", (ma,))
            if cur.fetchone():
                raise HTTPException(
                    status_code=400,
                    detail=f"Mã học phần '{ma}' đã tồn tại.",
                )
            cur.execute(
                "INSERT INTO mon_hoc (ma_mon_hoc, ten_mon_hoc, mo_ta) VALUES (%s, %s, %s)",
                (ma, payload.ten_mon_hoc, payload.mo_ta or None),
            )
        return {"ma_mon_hoc": ma, "ten_mon_hoc": payload.ten_mon_hoc, "so_cau": 0}
    finally:
        conn.close()


@router.post("/cau-hoi/kiem-tra-trung")
def kiem_tra_trung_cau_hoi(payload: KiemTraTrungRequest):
    """Kiểm tra trùng lặp ngữ nghĩa 2 tầng (Hash + Vector Top-k) kèm hậu kiểm bẫy."""
    try:
        kq = sts.kiem_tra_trung(
            payload.noi_dung,
            payload.ma_mon_hoc,
            top_k=payload.top_k,
            ghi_log=payload.ghi_log,
            ma_cau_hoi_bo_qua=payload.ma_cau_hoi_bo_qua,
        )
        return kq.to_dict()
    except ValueError as err:
        raise HTTPException(status_code=400, detail=str(err)) from err


@router.post("/cau-hoi", status_code=201)
def them_mot_cau_hoi(payload: CauHoiPayload):
    """Lưu một câu hỏi nhập tay vào PostgreSQL."""
    try:
        return import_data.luu_mot_cau(payload.model_dump(), payload.ma_mon_hoc)
    except ValueError as err:
        raise HTTPException(status_code=400, detail=str(err)) from err


@router.post("/cau-hoi/import/xem-truoc")
async def xem_truoc_file_import(
    file: UploadFile = File(...),
    ma_mon_hoc: str = Form("DSA"),
    kiem_tra_sts: bool = Form(True),
):
    """Đọc file .xlsx / .docx tải lên từ client và quét trùng STS từng câu trước khi lưu."""
    try:
        noi_dung_bytes = await file.read(MAX_IMPORT_BYTES + 1)
    finally:
        await file.close()

    if not noi_dung_bytes:
        raise HTTPException(status_code=400, detail="File tải lên rỗng.")
    if len(noi_dung_bytes) > MAX_IMPORT_BYTES:
        gioi_han_mb = MAX_IMPORT_BYTES // (1024 * 1024)
        raise HTTPException(
            status_code=413,
            detail=f"File vượt quá giới hạn {gioi_han_mb} MB.",
        )

    try:
        cac_cau, loi_doc = reader.doc_file_client(
            noi_dung_bytes, file.filename or ""
        )
    except ValueError as err:
        raise HTTPException(status_code=400, detail=str(err)) from err

    if len(cac_cau) > MAX_IMPORT_QUESTIONS:
        raise HTTPException(
            status_code=422,
            detail=(
                f"Mỗi lần chỉ nhập tối đa {MAX_IMPORT_QUESTIONS} câu hỏi "
                f"(file hiện có {len(cac_cau)} câu)."
            ),
        )

    ket_qua_tung_cau = []
    for idx, cau in enumerate(cac_cau, start=1):
        sts_info = None
        if kiem_tra_sts and cau.get("noi_dung"):
            try:
                sts_info = sts.kiem_tra_trung(
                    cau["noi_dung"],
                    ma_mon_hoc,
                    top_k=3,
                    ghi_log=False,
                ).to_dict()
            except ValueError:
                sts_info = None
        ket_qua_tung_cau.append(
            {"thu_tu": idx, "cau_hoi": cau, "kiem_tra_sts": sts_info}
        )

    return {
        "ten_file": file.filename,
        "tong_doc_duoc": len(cac_cau),
        "loi_doc_file": loi_doc,
        "danh_sach": ket_qua_tung_cau,
    }


@router.post("/cau-hoi/import/luu")
def luu_file_import(payload: LuuDanhSachRequest):
    """Lưu danh sách câu hỏi đã duyệt sau bước xem trước file import."""
    if not payload.danh_sach:
        raise HTTPException(
            status_code=400,
            detail="Danh sách câu hỏi cần lưu đang rỗng.",
        )
    if len(payload.danh_sach) > MAX_IMPORT_QUESTIONS:
        raise HTTPException(
            status_code=422,
            detail=(
                f"Chỉ cho phép lưu tối đa {MAX_IMPORT_QUESTIONS} câu hỏi mỗi lần "
                f"(nhận được {len(payload.danh_sach)} câu)."
            ),
        )

    try:
        return import_data.luu_nhieu_cau(
            payload.danh_sach,
            payload.ma_mon_hoc,
            chuong_mac_dinh=payload.chuong_mac_dinh,
            bloom_mac_dinh=payload.bloom_mac_dinh,
            clo_mac_dinh=payload.clo_mac_dinh,
        )
    except ValueError as err:
        raise HTTPException(status_code=400, detail=str(err)) from err