from __future__ import annotations

from fastapi import APIRouter, HTTPException

from api.schemas import TimKiemRequest
from core.str_processing import str as str_service

router = APIRouter(prefix="/api", tags=["Module 2 - Tìm kiếm liên quan (STR)"])


@router.post("/tim-kiem")
def tim_kiem_cau_hoi(payload: TimKiemRequest):
    """Tìm kiếm câu hỏi liên quan theo ngữ nghĩa và xếp hạng tinh theo Bloom & CLO."""
    try:
        kq = str_service.tim_kiem_lien_quan(
            payload.noi_dung,
            ma_mon_hoc=payload.ma_mon_hoc,
            top_k=payload.top_k,
            ma_chuong=payload.ma_chuong,
            bloom_muc_tieu=payload.bloom,
            clo_muc_tieu=payload.clo,
            loai_cau=payload.loai_cau,
            ma_cau_hoi_bo_qua=payload.ma_cau_hoi_bo_qua,
        )
        return kq.to_dict()
    except ValueError as err:
        raise HTTPException(status_code=400, detail=str(err)) from err
