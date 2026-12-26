from __future__ import annotations

import secrets
from datetime import datetime
from typing import Annotated, Any, Literal

import psycopg2
from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import Response

from api.schemas import LuuDeThiRequest, SinhDeRequest, XuatDeTruocRequest
from core import db
from core.clean import CAC_LUA_CHON
from core.exam_generation import exam_export
from core.exam_generation.models import (
    TEN_BLOOM_MAC_DINH,
    CauHoiTrongDe,
    MaTranDeThi,
    tao_ma_hien_thi,
    trich_clo,
    trich_dap_an,
    trich_loai_cau,
)
from core.exam_generation.question_gen import sinh_cac_ma_de, sinh_de_tu_dong

router = APIRouter(prefix="/api", tags=["Module 3 - Sinh đề thi tự động"])

_MEDIA_DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
_MEDIA_ZIP = "application/zip"


def _chan_tham_so_nul(*gia_tri: str | None) -> None:
    if any(v is not None and "\x00" in v for v in gia_tri):
        raise HTTPException(
            status_code=400,
            detail="Tham số chứa ký tự NUL không hợp lệ.",
        )


def _tao_ma_de_mac_dinh(ma_mon_hoc: str) -> str:
    tien_to = exam_export.an_toan_ten_file(ma_mon_hoc).upper()[:8]
    dau_gio = datetime.now().strftime("%Y%m%d_%H%M%S")
    hau_to = secrets.token_hex(2)
    return f"{tien_to}_{dau_gio}_{hau_to}"


def _phan_hoi_tai_file(du_lieu: bytes, *, ten_file: str, media_type: str) -> Response:
    return Response(
        content=du_lieu,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{ten_file}"'},
    )


def _dung_cau_hoi_tu_db(
    ds_tho: list[dict[str, Any]], ma_mon_hoc: str
) -> list[CauHoiTrongDe]:
    ket_qua: list[CauHoiTrongDe] = []
    for idx, cau in enumerate(ds_tho, start=1):
        dap_an_dict = trich_dap_an(cau)
        loai = trich_loai_cau(cau)
        lc_raw = cau.get("lua_chon") or dap_an_dict.get("lua_chon")
        lc_tho = lc_raw if isinstance(lc_raw, dict) else {}
        lua_chon = (
            {k: str(lc_tho.get(k) or "").strip() for k in CAC_LUA_CHON}
            if loai == "MCQ"
            else {}
        )
        da = str(cau.get("dap_an_dung") or dap_an_dict.get("dap_an_dung") or "").strip()
        if loai == "MCQ":
            da = da.upper()

        ma_muc_do = int(cau.get("ma_muc_do") or 1)
        ma_chuong = int(cau.get("ma_chuong") or 0)
        ma_cha_raw = cau.get("ma_cau_cha")
        thu_tu_y_raw = cau.get("thu_tu_y")
        loai_nhom = str(cau.get("loai_nhom") or "").strip().upper()
        if ma_cha_raw is not None and not loai_nhom:
            loai_nhom = "GROUP_MCQ" if loai == "MCQ" else "GROUP_ESSAY"
        ket_qua.append(
            CauHoiTrongDe(
                thu_tu=int(cau.get("thu_tu") or idx),
                ma_cau_hoi=int(cau["ma_cau_hoi"]),
                ma_hien_thi=str(
                    cau.get("ma_hien_thi") or tao_ma_hien_thi(cau, ma_mon_hoc)
                ),
                ma_chuong=ma_chuong,
                thu_tu_chuong=int(cau.get("thu_tu_chuong") or ma_chuong),
                ten_chuong=str(cau.get("ten_chuong") or ""),
                ma_muc_do=ma_muc_do,
                ten_muc_do=str(
                    cau.get("ten_muc_do") or TEN_BLOOM_MAC_DINH.get(ma_muc_do, "")
                ),
                clo=trich_clo(cau),
                loai_cau=loai,
                noi_dung=str(cau.get("noi_dung") or ""),
                lua_chon=lua_chon,
                dap_an_dung=da,
                diem=float(cau.get("diem") or 0.0),
                ma_cau_cha=int(ma_cha_raw) if ma_cha_raw is not None else None,
                thu_tu_y=int(thu_tu_y_raw) if thu_tu_y_raw is not None else None,
                noi_dung_cha=str(cau.get("noi_dung_cha") or ""),
                loai_nhom=loai_nhom,
                kieu_hien_thi=str(cau.get("kieu_hien_thi") or "").strip().lower(),
            )
        )
    return ket_qua


@router.post("/de-thi/sinh-thu")
def sinh_thu_de_thi(payload: SinhDeRequest) -> dict[str, Any]:
    """Sinh đề xem trước theo ma trận & ràng buộc tránh trùng ý (chưa ghi DB)."""
    ma_tran = MaTranDeThi(**payload.model_dump())
    try:
        return sinh_de_tu_dong(ma_tran).to_dict()
    except ValueError as err:
        raise HTTPException(status_code=400, detail=str(err)) from err


@router.post("/de-thi", status_code=201)
def luu_de_thi(payload: LuuDeThiRequest) -> dict[str, Any]:
    """Chốt và lưu đề gốc vào bảng de_thi + chi_tiet_de_thi trong một transaction."""
    ma_de_thi = payload.ma_de_thi or _tao_ma_de_mac_dinh(payload.ma_mon_hoc)
    chi_tiet = [item.model_dump() for item in payload.chi_tiet]
    try:
        return db.save_exam(
            ma_de_thi,
            payload.ma_mon_hoc,
            payload.tieu_de,
            payload.thoi_gian_lam_bai,
            chi_tiet,
        )
    except ValueError as err:
        raise HTTPException(status_code=400, detail=str(err)) from err
    except psycopg2.IntegrityError as err:
        if err.pgcode == "23505":
            rang_buoc = getattr(getattr(err, "diag", None), "constraint_name", None)
            if rang_buoc in (None, "de_thi_pkey"):
                raise HTTPException(
                    status_code=409,
                    detail=f"Mã đề thi '{ma_de_thi}' đã tồn tại.",
                ) from err
            raise HTTPException(
                status_code=400,
                detail="Danh sách câu hỏi trong đề thi bị trùng lặp.",
            ) from err
        if err.pgcode == "23503":
            raise HTTPException(
                status_code=400,
                detail="Mã học phần hoặc mã câu hỏi không tồn tại trong cơ sở dữ liệu.",
            ) from err
        raise HTTPException(
            status_code=400, detail=f"Vi phạm ràng buộc dữ liệu khi lưu đề: {err}"
        ) from err
    except psycopg2.DataError as err:
        raise HTTPException(
            status_code=400, detail=f"Dữ liệu không hợp lệ khi lưu đề: {err}"
        ) from err

@router.get("/de-thi")
def danh_sach_de_thi(
    ma_mon_hoc: Annotated[str | None, Query(max_length=20)] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> dict[str, Any]:
    """Lấy danh sách đề thi đã lưu theo học phần (hoặc tất cả học phần)."""
    _chan_tham_so_nul(ma_mon_hoc)
    mon_loc = ma_mon_hoc.strip() if ma_mon_hoc and ma_mon_hoc.strip() else None
    ds = db.list_exams(ma_mon_hoc=mon_loc, limit=limit)
    return {"danh_sach": ds, "tong": len(ds)}


@router.get("/de-thi/{ma_de_thi}")
def chi_tiet_de_thi(ma_de_thi: str) -> dict[str, Any]:
    """Xem chi tiết một đề thi đã lưu kèm danh sách câu hỏi."""
    _chan_tham_so_nul(ma_de_thi)
    de = db.get_exam_detail(ma_de_thi)
    if de is None:
        raise HTTPException(status_code=404, detail=f"Không tìm thấy đề thi '{ma_de_thi}'.")
    return de


@router.delete("/de-thi/{ma_de_thi}")
def xoa_de_thi(ma_de_thi: str) -> dict[str, Any]:
    """Xóa một đề thi đã lưu (và tự động xóa các dòng chi_tiet_de_thi đi kèm)."""
    _chan_tham_so_nul(ma_de_thi)
    if not db.delete_exam(ma_de_thi):
        raise HTTPException(status_code=404, detail=f"Không tìm thấy đề thi '{ma_de_thi}'.")
    return {"da_xoa": True, "ma_de_thi": ma_de_thi}


@router.get("/de-thi/{ma_de_thi}/xuat")
def xuat_de_da_luu(
    ma_de_thi: str,
    loai: Annotated[Literal["de", "dap_an", "zip"], Query()] = "de",
    so_ma_de: Annotated[int, Query(ge=1, le=20)] = 1,
    ma_de: Annotated[str, Query(max_length=20)] = "",
    ten_truong: Annotated[str, Query(max_length=150)] = exam_export.TEN_TRUONG_MAC_DINH,
    ten_khoa: Annotated[str, Query(max_length=150)] = exam_export.TEN_KHOA_MAC_DINH,
) -> Response:
    """Xuất file .docx (đề thi / đáp án) hoặc .zip nhiều mã đề từ đề đã lưu trong DB."""
    _chan_tham_so_nul(ma_de_thi, ma_de, ten_truong, ten_khoa)
    de = db.get_exam_detail(ma_de_thi)
    if de is None:
        raise HTTPException(status_code=404, detail=f"Không tìm thấy đề thi '{ma_de_thi}'.")

    ds_tho = de.get("chi_tiet") or de.get("cac_cau") or de.get("cau_hoi") or []
    if not ds_tho:
        raise HTTPException(status_code=400, detail="Đề thi không có câu hỏi nào để xuất.")

    ma_mon = str(de.get("ma_mon_hoc") or "")
    de_goc = _dung_cau_hoi_tu_db(ds_tho, ma_mon)
    thong_tin: dict[str, Any] = {
        "tieu_de": str(de.get("tieu_de") or "Đề kiểm tra"),
        "ma_mon_hoc": ma_mon,
        "ten_mon_hoc": str(de.get("ten_mon_hoc") or ""),
        "thoi_gian_lam_bai": int(de.get("thoi_gian_lam_bai") or 60),
        "ten_truong": ten_truong,
        "ten_khoa": ten_khoa,
    }
    ten_goc = exam_export.an_toan_ten_file(ma_de_thi)

    try:
        if loai == "zip":
            cac_ma = sinh_cac_ma_de(
                de_goc, so_ma_de=so_ma_de, khoa_ngau_nhien=ma_de_thi
            )
            raw_zip = exam_export.xuat_bo_de_zip(cac_ma, **thong_tin)
            return _phan_hoi_tai_file(
                raw_zip, ten_file=f"{ten_goc}_{so_ma_de}MaDe.zip", media_type=_MEDIA_ZIP
            )

        ma_de_sach = ma_de.strip()
        cac_cau_xuat = de_goc
        if ma_de_sach:
            cac_cau_xuat = sinh_cac_ma_de(
                de_goc,
                khoa_ngau_nhien=ma_de_thi,
                danh_sach_ma_de=[ma_de_sach],
            )[0].cac_cau

        ham_xuat = (
            exam_export.xuat_dap_an_docx
            if loai == "dap_an"
            else exam_export.xuat_de_thi_docx
        )
        hau_to = "DapAn" if loai == "dap_an" else "De"
        duoi_ma = f"_{exam_export.an_toan_ten_file(ma_de_sach)}" if ma_de_sach else ""
        raw_docx = ham_xuat(cac_cau_xuat, ma_de=ma_de_sach, **thong_tin)
        return _phan_hoi_tai_file(
            raw_docx,
            ten_file=f"{ten_goc}_{hau_to}{duoi_ma}.docx",
            media_type=_MEDIA_DOCX,
        )
    except ValueError as err:
        raise HTTPException(status_code=400, detail=str(err)) from err


@router.post("/de-thi/xuat-truoc")
def xuat_de_xem_truoc(payload: XuatDeTruocRequest) -> Response:
    """Xuất nhanh file .docx hoặc .zip trực tiếp từ dữ liệu đề xem trước (chưa cần lưu DB)."""
    thong_tin: dict[str, Any] = {
        "tieu_de": payload.tieu_de,
        "ma_mon_hoc": payload.ma_mon_hoc,
        "ten_mon_hoc": payload.ten_mon_hoc,
        "thoi_gian_lam_bai": payload.thoi_gian_lam_bai,
        "ten_truong": payload.ten_truong,
        "ten_khoa": payload.ten_khoa,
    }
    ten_goc = exam_export.an_toan_ten_file(payload.ma_mon_hoc or payload.tieu_de)
    try:
        if payload.loai == "zip":
            raw_zip = exam_export.xuat_bo_de_zip(payload.cac_ma_de, **thong_tin)
            return _phan_hoi_tai_file(
                raw_zip, ten_file=f"{ten_goc}_BoDe.zip", media_type=_MEDIA_ZIP
            )

        ham_xuat = (
            exam_export.xuat_dap_an_docx
            if payload.loai == "dap_an"
            else exam_export.xuat_de_thi_docx
        )
        hau_to = "DapAn" if payload.loai == "dap_an" else "De"
        ma_sach = (
            exam_export.an_toan_ten_file(payload.ma_de) if payload.ma_de.strip() else ""
        )
        duoi_ma = f"_{ma_sach}" if ma_sach else ""
        raw_docx = ham_xuat(payload.cac_cau, ma_de=payload.ma_de.strip(), **thong_tin)
        return _phan_hoi_tai_file(
            raw_docx,
            ten_file=f"{ten_goc}_{hau_to}{duoi_ma}.docx",
            media_type=_MEDIA_DOCX,
        )
    except ValueError as err:
        raise HTTPException(status_code=400, detail=str(err)) from err