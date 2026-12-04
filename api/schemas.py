from __future__ import annotations

from typing import Any
from pydantic import BaseModel, Field, field_validator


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
    ma_mon_hoc: str = Field(default="DSA", min_length=1)
    noi_dung: str = Field(..., min_length=1, max_length=5000)
    chuong: str | int = Field(...)
    bloom: str | int = Field(...)
    clo: str = Field(default="")
    muc_do_van_dung: str = Field(default="")
    loai_cau: str = Field(default="ESSAY")
    lua_chon: dict[str, str] = Field(default_factory=dict)
    dap_an: str = Field(default="")

    @field_validator("noi_dung", "ma_mon_hoc")
    @classmethod
    def khong_rong(cls, v: str) -> str:
        sach = v.strip()
        if not sach:
            raise ValueError("Không được để trống hoặc chỉ chứa khoảng trắng.")
        return sach


class KiemTraTrungRequest(BaseModel):
    ma_mon_hoc: str = Field(default="DSA", min_length=1)
    noi_dung: str = Field(..., min_length=1, max_length=5000)
    top_k: int = Field(default=5, ge=1, le=20)
    ghi_log: bool = Field(default=True)


class LuuDanhSachRequest(BaseModel):
    ma_mon_hoc: str = Field(default="DSA", min_length=1)
    chuong_mac_dinh: str | int | None = None
    bloom_mac_dinh: str | int | None = None
    clo_mac_dinh: str = ""
    danh_sach: list[dict[str, Any]]