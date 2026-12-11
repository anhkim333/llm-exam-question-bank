from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field, field_validator


def _rong_thanh_none(v: Any) -> Any:
    if isinstance(v, str):
        sach = v.strip()
        return sach or None
    return v


class MonHocPayload(BaseModel):
    ma_mon_hoc: str = Field(..., min_length=1, max_length=20)
    ten_mon_hoc: str = Field(..., min_length=1, max_length=100)
    mo_ta: str = Field(default="")

    @field_validator("ma_mon_hoc", "ten_mon_hoc")
    @classmethod
    def khong_rong_mh(cls, v: str) -> str:
        sach = v.strip()
        if not sach:
            raise ValueError("Không được để trống.")
        return sach


class CauHoiPayload(BaseModel):
    ma_mon_hoc: str = Field(default="DSA", min_length=1, max_length=20)
    noi_dung: str = Field(..., min_length=1, max_length=5000)
    chuong: str | int = Field(..., description="Số thứ tự hoặc tên chương")
    bloom: str | int = Field(..., description="1..4 hoặc tên mức Bloom")
    clo: str = Field(default="")
    muc_do_van_dung: str = Field(default="")
    loai_cau: str = Field(default="ESSAY", description="MCQ hoặc ESSAY")
    lua_chon: dict[str, str] = Field(default_factory=dict)
    dap_an: str = Field(default="")

    @field_validator("noi_dung", "ma_mon_hoc")
    @classmethod
    def khong_rong_cau_hoi(cls, v: str) -> str:
        sach = v.strip()
        if not sach:
            raise ValueError("Không được để trống hoặc chỉ chứa khoảng trắng.")
        return sach


class KiemTraTrungRequest(BaseModel):
    ma_mon_hoc: str = Field(default="DSA", min_length=1, max_length=20)
    noi_dung: str = Field(..., min_length=1, max_length=5000)
    top_k: int = Field(default=10, ge=1, le=20)
    ghi_log: bool = Field(default=True)
    ma_cau_hoi_bo_qua: int | None = Field(default=None, ge=1)

    @field_validator("noi_dung", "ma_mon_hoc")
    @classmethod
    def khong_rong_sts(cls, v: str) -> str:
        sach = v.strip()
        if not sach:
            raise ValueError("Không được để trống hoặc chỉ chứa khoảng trắng.")
        return sach


class LuuDanhSachRequest(BaseModel):
    ma_mon_hoc: str = Field(default="DSA", min_length=1, max_length=20)
    chuong_mac_dinh: str | int | None = None
    bloom_mac_dinh: str | int | None = None
    clo_mac_dinh: str = ""
    danh_sach: list[dict[str, Any]]


class TimKiemRequest(BaseModel):
    noi_dung: str = Field(
        ...,
        min_length=1,
        max_length=2000,
        description="Từ khóa hoặc mô tả câu hỏi cần tìm",
    )
    ma_mon_hoc: str | None = Field(
        default=None,
        max_length=20,
        description="Bỏ trống để tìm trên tất cả học phần",
    )
    top_k: int = Field(default=10, ge=1, le=50)
    ma_chuong: int | None = Field(default=None, ge=1)
    bloom: int | None = Field(default=None, ge=1, le=4, description="Mức Bloom mục tiêu (1..4)")
    clo: str | None = Field(default=None, max_length=20, description="Ví dụ: CLO1, CLO2")
    loai_cau: str | None = Field(default=None, description="MCQ hoặc ESSAY")
    ma_cau_hoi_bo_qua: int | None = Field(default=None, ge=1)

    @field_validator("noi_dung")
    @classmethod
    def noi_dung_khong_rong(cls, v: str) -> str:
        sach = v.strip()
        if not sach:
            raise ValueError("Nội dung tìm kiếm không được để trống.")
        return sach

    @field_validator(
        "ma_mon_hoc", "ma_chuong", "bloom", "clo", "loai_cau", "ma_cau_hoi_bo_qua",
        mode="before",
    )
    @classmethod
    def chuan_hoa_rong(cls, v: Any) -> Any:
        return _rong_thanh_none(v)

    @field_validator("loai_cau")
    @classmethod
    def kiem_tra_loai_cau(cls, v: str | None) -> str | None:
        if v is None:
            return None
        chuan = v.upper()
        if chuan not in ("MCQ", "ESSAY"):
            raise ValueError("loai_cau chỉ chấp nhận 'MCQ' hoặc 'ESSAY'.")
        return chuan