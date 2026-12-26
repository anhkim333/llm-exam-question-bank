from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from core.exam_generation.exam_export import TEN_KHOA_MAC_DINH, TEN_TRUONG_MAC_DINH

MAX_SMALLINT = 32_767
MAX_INT32 = 2_147_483_647
MAX_BIGINT = 9_223_372_036_854_775_807
MAX_TRONG_SO = 1000.0


def _rong_thanh_none(v: Any) -> Any:
    if isinstance(v, str):
        if "\x00" in v:
            raise ValueError("Chuỗi chứa ký tự NUL không hợp lệ.")
        sach = v.strip()
        return sach or None
    return v


def _sach_khong_nul(v: str, thong_diep: str = "Không được để trống.") -> str:
    if "\x00" in v:
        raise ValueError("Chuỗi chứa ký tự NUL không hợp lệ.")
    sach = v.strip()
    if not sach:
        raise ValueError(thong_diep)
    return sach


def _kiem_tra_loai_cau_tuy_chon(v: str | None) -> str | None:
    if v is None:
        return None
    chuan = v.upper()
    if chuan not in ("MCQ", "ESSAY"):
        raise ValueError("loai_cau chỉ chấp nhận 'MCQ' hoặc 'ESSAY'.")
    return chuan


class MonHocPayload(BaseModel):
    ma_mon_hoc: str = Field(..., min_length=1, max_length=20)
    ten_mon_hoc: str = Field(..., min_length=1, max_length=100)
    mo_ta: str = Field(default="")

    @field_validator("ma_mon_hoc", "ten_mon_hoc")
    @classmethod
    def khong_rong_mh(cls, v: str) -> str:
        return _sach_khong_nul(v)

    @field_validator("mo_ta")
    @classmethod
    def chan_nul_mo_ta(cls, v: str) -> str:
        if "\x00" in v:
            raise ValueError("Chuỗi chứa ký tự NUL không hợp lệ.")
        return v


class YConPayload(BaseModel):
    noi_dung: str = Field(..., min_length=1, max_length=5000)
    chuong: str | int | None = Field(default=None)
    bloom: str | int | None = Field(default=None)
    clo: str = Field(default="")
    muc_do_van_dung: str = Field(default="")
    loai_cau: str = Field(default="")
    lua_chon: dict[str, str] = Field(default_factory=dict)
    dap_an: str = Field(default="")
    thu_tu_y: int | None = Field(default=None, ge=1, le=MAX_SMALLINT)
    trong_so: float | None = Field(default=None, gt=0.0, le=MAX_TRONG_SO)

    @field_validator("noi_dung")
    @classmethod
    def khong_rong_y_con(cls, v: str) -> str:
        sach = v.strip()
        if not sach:
            raise ValueError("Nội dung ý con không được để trống.")
        return sach


class CauHoiPayload(BaseModel):
    ma_mon_hoc: str = Field(default="DSA", min_length=1, max_length=20)
    noi_dung: str = Field(..., min_length=1, max_length=5000)
    chuong: str | int = Field(..., description="Số thứ tự hoặc tên chương")
    bloom: str | int = Field(..., description="1..4 hoặc tên mức Bloom")
    clo: str = Field(default="")
    muc_do_van_dung: str = Field(default="")
    loai_cau: str = Field(
        default="ESSAY",
        description="MCQ, ESSAY, GROUP_MCQ hoặc GROUP_ESSAY",
    )
    kieu_hien_thi: str = Field(default="", description="'nhieu_y' (mặc định) hoặc 'chum'")
    trong_so: float | None = Field(default=None, gt=0.0, le=MAX_TRONG_SO)
    lua_chon: dict[str, str] = Field(default_factory=dict)
    dap_an: str = Field(default="")
    cac_y_con: list[YConPayload] = Field(default_factory=list)

    @field_validator("noi_dung", "ma_mon_hoc")
    @classmethod
    def khong_rong_cau_hoi(cls, v: str) -> str:
        return _sach_khong_nul(v, "Không được để trống hoặc chỉ chứa khoảng trắng.")

    @field_validator("loai_cau")
    @classmethod
    def kiem_tra_loai_cau_payload(cls, v: str) -> str:
        sach = v.strip().upper()
        if sach not in ("MCQ", "ESSAY", "GROUP_MCQ", "GROUP_ESSAY"):
            raise ValueError(
                "loai_cau chỉ chấp nhận 'MCQ', 'ESSAY', 'GROUP_MCQ' hoặc 'GROUP_ESSAY'."
            )
        return sach

    @field_validator("kieu_hien_thi")
    @classmethod
    def kiem_tra_kieu_hien_thi(cls, v: str) -> str:
        sach = v.strip().lower()
        if sach not in ("", "nhieu_y", "chum"):
            raise ValueError("kieu_hien_thi chỉ chấp nhận 'nhieu_y' hoặc 'chum'.")
        return "" if sach == "nhieu_y" else sach

    @model_validator(mode="after")
    def kiem_tra_nhom_cau_hoi(self) -> CauHoiPayload:
        la_nhom = self.loai_cau in ("GROUP_MCQ", "GROUP_ESSAY")
        if la_nhom and not self.cac_y_con:
            raise ValueError(f"Loại câu '{self.loai_cau}' bắt buộc phải có ít nhất 1 ý con.")
        if not la_nhom and self.cac_y_con:
            raise ValueError("Câu hỏi đơn không được truyền cac_y_con.")
        if self.kieu_hien_thi == "chum" and self.loai_cau != "GROUP_ESSAY":
            raise ValueError("kieu_hien_thi='chum' chỉ áp dụng cho loại câu 'GROUP_ESSAY'.")
        return self


class KiemTraTrungRequest(BaseModel):
    ma_mon_hoc: str = Field(default="DSA", min_length=1, max_length=20)
    noi_dung: str = Field(..., min_length=1, max_length=5000)
    noi_dung_cha: str = Field(default="", max_length=5000)
    top_k: int = Field(default=10, ge=1, le=20)
    ghi_log: bool = Field(default=True)
    ma_cau_hoi_bo_qua: int | None = Field(default=None, ge=1, le=MAX_BIGINT)
    ma_cau_cha_bo_qua: int | None = Field(default=None, ge=1, le=MAX_BIGINT)
    dap_an_dung_noi_dung: str = Field(default="", max_length=1000)

    @field_validator("noi_dung", "ma_mon_hoc")
    @classmethod
    def khong_rong_sts(cls, v: str) -> str:
        return _sach_khong_nul(v, "Không được để trống hoặc chỉ chứa khoảng trắng.")


class LuuDanhSachRequest(BaseModel):
    ma_mon_hoc: str = Field(default="DSA", min_length=1, max_length=20)
    chuong_mac_dinh: str | int | None = None
    bloom_mac_dinh: str | int | None = None
    clo_mac_dinh: str = ""
    danh_sach: list[dict[str, Any]]

    @field_validator("ma_mon_hoc")
    @classmethod
    def khong_rong_luu_ds(cls, v: str) -> str:
        return _sach_khong_nul(v, "Mã học phần không được để trống hoặc chỉ chứa khoảng trắng.")


class CapNhatYConPayload(BaseModel):
    ma_cau_hoi: int = Field(..., ge=1, le=MAX_BIGINT)
    noi_dung: str = Field(..., min_length=1, max_length=5000)
    bloom: int = Field(..., ge=1, le=4)
    clo: str = Field(default="")
    trong_so: float | None = Field(default=None, gt=0.0, le=MAX_TRONG_SO)
    lua_chon: dict[str, str] = Field(default_factory=dict)
    dap_an: str = Field(default="")

    @field_validator("noi_dung")
    @classmethod
    def khong_rong_y_con_cap_nhat(cls, v: str) -> str:
        return _sach_khong_nul(v, "Nội dung ý con không được để trống.")


class CapNhatCauHoiRequest(BaseModel):
    noi_dung: str = Field(..., min_length=1, max_length=5000)
    ma_chuong: int = Field(..., ge=1, le=MAX_INT32)
    bloom: int | None = Field(default=None, ge=1, le=4)
    clo: str = Field(default="")
    trong_so: float | None = Field(default=None, gt=0.0, le=MAX_TRONG_SO)
    lua_chon: dict[str, str] = Field(default_factory=dict)
    dap_an: str = Field(default="")
    cac_y_con: list[CapNhatYConPayload] | None = Field(default=None)

    @field_validator("noi_dung")
    @classmethod
    def khong_rong_noi_dung_cap_nhat(cls, v: str) -> str:
        return _sach_khong_nul(v, "Nội dung câu hỏi không được để trống.")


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
    ma_chuong: int | None = Field(default=None, ge=1, le=MAX_INT32)
    bloom: int | None = Field(default=None, ge=1, le=4, description="Mức Bloom mục tiêu (1..4)")
    clo: str | None = Field(default=None, max_length=20, description="Ví dụ: CLO1, CLO2")
    loai_cau: str | None = Field(default=None, description="MCQ hoặc ESSAY")
    ma_cau_hoi_bo_qua: int | None = Field(default=None, ge=1, le=MAX_BIGINT)

    @field_validator("noi_dung")
    @classmethod
    def noi_dung_khong_rong(cls, v: str) -> str:
        return _sach_khong_nul(v, "Nội dung tìm kiếm không được để trống.")

    @field_validator(
        "ma_mon_hoc",
        "ma_chuong",
        "bloom",
        "clo",
        "loai_cau",
        "ma_cau_hoi_bo_qua",
        mode="before",
    )
    @classmethod
    def chuan_hoa_rong(cls, v: Any) -> Any:
        return _rong_thanh_none(v)

    @field_validator("loai_cau")
    @classmethod
    def kiem_tra_loai_cau(cls, v: str | None) -> str | None:
        return _kiem_tra_loai_cau_tuy_chon(v)


class SinhDeRequest(BaseModel):
    ma_mon_hoc: str = Field(..., min_length=1, max_length=20)
    tieu_de: str = Field(..., min_length=1, max_length=200)
    tong_so_cau: int = Field(..., ge=1, le=200)
    thoi_gian_lam_bai: int = Field(default=60, ge=1, le=300)
    phan_bo_bloom: dict[int, int] = Field(default_factory=dict)
    rang_buoc_chuong: dict[int, tuple[int, int]] = Field(default_factory=dict)
    rang_buoc_clo: dict[str, tuple[int, int]] = Field(default_factory=dict)
    loai_cau: str | None = Field(default=None)
    so_cau_loai: dict[str, int] = Field(default_factory=dict)
    loai_tru_n_de_gan_nhat: int = Field(default=0, ge=0, le=50)
    nguong_tuong_dong_toi_da: float = Field(default=0.70, gt=0.0, le=1.0)
    so_ma_de: int = Field(default=1, ge=1, le=20)
    tong_diem: float = Field(default=10.0, gt=0.0, le=100.0)
    seed: int | None = Field(default=None)

    @field_validator("ma_mon_hoc", "tieu_de")
    @classmethod
    def khong_rong_sinh_de(cls, v: str) -> str:
        return _sach_khong_nul(v, "Không được để trống hoặc chỉ chứa khoảng trắng.")

    @field_validator("rang_buoc_chuong")
    @classmethod
    def kiem_tra_ma_chuong_sinh_de(
        cls, v: dict[int, tuple[int, int]]
    ) -> dict[int, tuple[int, int]]:
        for ma_ch in v:
            if not (1 <= int(ma_ch) <= MAX_INT32):
                raise ValueError(f"Mã chương nằm ngoài giới hạn hợp lệ: {ma_ch}.")
        return v

    @field_validator("loai_cau", "seed", mode="before")
    @classmethod
    def chuan_hoa_rong_sinh_de(cls, v: Any) -> Any:
        return _rong_thanh_none(v)

    @field_validator("loai_cau")
    @classmethod
    def kiem_tra_loai_cau_sinh_de(cls, v: str | None) -> str | None:
        return _kiem_tra_loai_cau_tuy_chon(v)


class ChiTietCauDePayload(BaseModel):
    ma_cau_hoi: int = Field(..., ge=1, le=MAX_BIGINT)
    thu_tu: int = Field(..., ge=1, le=200)
    diem: float = Field(..., gt=0.0, le=100.0)


class LuuDeThiRequest(BaseModel):
    ma_de_thi: str | None = Field(
        default=None, max_length=30, pattern=r"^[A-Za-z0-9][A-Za-z0-9_.-]*$"
    )
    ma_mon_hoc: str = Field(..., min_length=1, max_length=20)
    tieu_de: str = Field(..., min_length=1, max_length=200)
    thoi_gian_lam_bai: int = Field(default=60, ge=1, le=300)
    chi_tiet: list[ChiTietCauDePayload] = Field(..., min_length=1, max_length=200)

    @field_validator("ma_mon_hoc", "tieu_de")
    @classmethod
    def khong_rong_luu_de(cls, v: str) -> str:
        return _sach_khong_nul(v, "Không được để trống hoặc chỉ chứa khoảng trắng.")

    @field_validator("ma_de_thi", mode="before")
    @classmethod
    def chuan_hoa_ma_de_thi(cls, v: Any) -> Any:
        return _rong_thanh_none(v)


class MaDeXuatPayload(BaseModel):
    ma_de: str = Field(default="", max_length=20)
    cac_cau: list[dict[str, Any]] = Field(..., min_length=1, max_length=200)


class XuatDeTruocRequest(BaseModel):
    loai: Literal["de", "dap_an", "zip"] = Field(default="de")
    tieu_de: str = Field(default="Đề kiểm tra", min_length=1, max_length=200)
    ma_mon_hoc: str = Field(default="", max_length=20)
    ten_mon_hoc: str = Field(default="", max_length=100)
    thoi_gian_lam_bai: int = Field(default=60, ge=1, le=300)
    ma_de: str = Field(default="", max_length=20)
    ten_truong: str = Field(default=TEN_TRUONG_MAC_DINH, max_length=150)
    ten_khoa: str = Field(default=TEN_KHOA_MAC_DINH, max_length=150)
    cac_cau: list[dict[str, Any]] = Field(default_factory=list, max_length=200)
    cac_ma_de: list[MaDeXuatPayload] = Field(default_factory=list, max_length=20)

    @model_validator(mode="after")
    def kiem_tra_du_lieu_xuat(self) -> XuatDeTruocRequest:
        if self.loai in ("de", "dap_an") and not self.cac_cau:
            raise ValueError(
                "Danh sách cac_cau không được để trống khi xuất đề hoặc đáp án."
            )
        return self