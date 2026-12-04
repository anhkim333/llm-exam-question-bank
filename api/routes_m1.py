from __future__ import annotations

from fastapi import APIRouter, File, Form, HTTPException, Query, UploadFile

from api.schemas import (
    CauHoiPayload,
    KiemTraTrungRequest,
    LuuDanhSachRequest,
    MonHocPayload,
)
from application import db, import_data, reader, sts

router = APIRouter(prefix="/api", tags=["Module 1 - Nhập liệu & STS"])


@router.get("/health")
def kiem_tra_ket_noi():
    conn = db.get_connection()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT 1")
        return {"status": "ok", "db": "connected"}
    finally:
        conn.close()


@router.get("/tong-quan")
def lay_tong_quan():
    conn = db.get_connection()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT COUNT(*) FROM cau_hoi WHERE trang_thai = TRUE")
            tong_cau = int(cur.fetchone()[0])
            cur.execute("SELECT COUNT(*) FROM mon_hoc")
            tong_mon = int(cur.fetchone()[0])
        return {"tong_cau_hoi": tong_cau, "tong_mon_hoc": tong_mon}
    finally:
        conn.close()


@router.get("/danh-muc")
def lay_danh_muc(ma_mon_hoc: str | None = Query(default=None)):
    conn = db.get_connection()
    try:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT m.ma_mon_hoc, m.ten_mon_hoc, COUNT(ch.ma_cau_hoi) AS so_cau
                FROM mon_hoc m
                LEFT JOIN chuong c ON c.ma_mon_hoc = m.ma_mon_hoc
                LEFT JOIN cau_hoi ch ON ch.ma_chuong = c.ma_chuong AND ch.trang_thai = TRUE
                GROUP BY m.ma_mon_hoc, m.ten_mon_hoc
                ORDER BY m.ma_mon_hoc
            """)
            mon_hoc = [
                {"ma_mon_hoc": r[0], "ten_mon_hoc": r[1], "so_cau": int(r[2])}
                for r in cur.fetchall()
            ]

            chuong = []
            if ma_mon_hoc:
                cur.execute(
                    """
                    SELECT ma_chuong, ten_chuong, thu_tu
                    FROM chuong
                    WHERE ma_mon_hoc = %s
                    ORDER BY thu_tu, ma_chuong
                    """,
                    (ma_mon_hoc,),
                )
                chuong = [
                    {"ma_chuong": int(r[0]), "ten_chuong": r[1], "thu_tu": int(r[2])}
                    for r in cur.fetchall()
                ]

        return {"mon_hoc": mon_hoc, "chuong": chuong}
    finally:
        conn.close()


@router.post("/mon-hoc")
def tao_mon_hoc(payload: MonHocPayload):
    ma = payload.ma_mon_hoc.upper().replace(" ", "")
    conn = db.get_connection()
    try:
        with conn, conn.cursor() as cur:
            cur.execute("SELECT 1 FROM mon_hoc WHERE ma_mon_hoc = %s", (ma,))
            if cur.fetchone():
                raise HTTPException(status_code=400, detail=f"Mã học phần '{ma}' đã tồn tại.")
            cur.execute(
                "INSERT INTO mon_hoc (ma_mon_hoc, ten_mon_hoc, mo_ta) VALUES (%s, %s, %s)",
                (ma, payload.ten_mon_hoc, payload.mo_ta or None),
            )
        return {"ma_mon_hoc": ma, "ten_mon_hoc": payload.ten_mon_hoc}
    finally:
        conn.close()


@router.post("/cau-hoi/kiem-tra-trung")
def kiem_tra_trung_api(payload: KiemTraTrungRequest):
    ket_qua = sts.kiem_tra_trung(
        payload.noi_dung,
        ma_mon_hoc=payload.ma_mon_hoc,
        top_k=payload.top_k,
        ghi_log=payload.ghi_log,
    )
    return ket_qua.to_dict()


@router.post("/cau-hoi")
def them_mot_cau_hoi(payload: CauHoiPayload):
    try:
        return import_data.luu_mot_cau(payload.model_dump(), payload.ma_mon_hoc)
    except ValueError as err:
        raise HTTPException(status_code=400, detail=str(err)) from err


@router.post("/cau-hoi/import/xem-truoc")
async def xem_truoc_import(
    file: UploadFile = File(...),
    ma_mon_hoc: str = Form("DSA"),
    kiem_tra_sts: bool = Form(True),
):
    raw = await file.read()
    if not raw:
        raise HTTPException(status_code=400, detail="File tải lên rỗng.")

    try:
        danh_sach, loi_doc = reader.doc_file_client(raw, file.filename or "")
    except ValueError as err:
        raise HTTPException(status_code=400, detail=str(err)) from err

    ket_qua_xem_truoc = []
    for idx, cau in enumerate(danh_sach, start=1):
        sts_dict = None
        if kiem_tra_sts and cau.get("noi_dung"):
            sts_dict = sts.kiem_tra_trung(
                cau["noi_dung"],
                ma_mon_hoc=ma_mon_hoc,
                top_k=5,
                ghi_log=False,
            ).to_dict()
        ket_qua_xem_truoc.append({
            "thu_tu": idx,
            "cau_hoi": cau,
            "kiem_tra_sts": sts_dict,
        })

    return {
        "ten_file": file.filename,
        "tong_doc_duoc": len(danh_sach),
        "loi_doc_file": loi_doc,
        "danh_sach": ket_qua_xem_truoc,
    }


@router.post("/cau-hoi/import/luu")
def luu_import(payload: LuuDanhSachRequest):
    return import_data.luu_nhieu_cau(
        payload.danh_sach,
        payload.ma_mon_hoc,
        chuong_mac_dinh=payload.chuong_mac_dinh,
        bloom_mac_dinh=payload.bloom_mac_dinh,
        clo_mac_dinh=payload.clo_mac_dinh,
    )