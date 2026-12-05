from __future__ import annotations

import logging
import re
from dataclasses import asdict, dataclass
from typing import Any, Callable

from application.clean import clean_question

logger = logging.getLogger(__name__)

# Trọng số xếp hạng tinh theo đặc tả STR
TRONG_SO_STS = 0.70
TRONG_SO_BLOOM = 0.15
TRONG_SO_CLO = 0.15

# Kích thước bể ứng viên lọc thô mặc định trước khi re-rank và cắt Top-k
SO_UNG_VIEN_LOC_THO_MAC_DINH = 50

# Ngưỡng gắn nhãn mức độ liên quan (hiển thị badge trên Frontend)
NGUONG_RAT_LIEN_QUAN = 0.75
NGUONG_LIEN_QUAN = 0.50

RAT_LIEN_QUAN = "RAT_LIEN_QUAN"
LIEN_QUAN = "LIEN_QUAN"
IT_LIEN_QUAN = "IT_LIEN_QUAN"


@dataclass
class CauHoiLienQuan:
    ma_cau_hoi: int
    ma_hien_thi: str
    ma_mon_hoc: str
    ten_mon_hoc: str
    ma_chuong: int
    ten_chuong: str
    ma_muc_do: int
    ten_muc_do: str
    clo: str
    loai_cau: str
    noi_dung: str
    diem_cosine: float
    match_bloom: float
    match_clo: float
    diem_lien_quan: float
    phan_tram_lien_quan: float
    muc_lien_quan: str


@dataclass
class KetQuaTimKiem:
    truy_van_sach: str
    ma_mon_hoc: str | None
    tong_ung_vien_loc_tho: int
    ket_qua: list[CauHoiLienQuan]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class PhuThuocSTR:
    ma_hoa: Callable[[str], Any]
    tim_ung_vien: Callable[..., list[dict[str, Any]]]
    ten_model: str | None = None


def tao_phu_thuoc_that() -> PhuThuocSTR:
    from application import db, embed

    return PhuThuocSTR(
        ma_hoa=embed.embed_one,
        tim_ung_vien=db.search_str_candidates,
        ten_model=embed.MODEL_NAME,
    )


def _chuan_hoa_clo(gia_tri: str | None) -> str:
    return re.sub(r"\s+", "", str(gia_tri or "").strip()).upper()


def _tao_ma_hien_thi(ung_vien: dict[str, Any]) -> str:
    dap_an = ung_vien.get("dap_an") or {}
    ma_rieng = str(dap_an.get("ma_cau_hoi_excel") or "").strip()
    if ma_rieng:
        return ma_rieng
    ma_mon = str(ung_vien.get("ma_mon_hoc") or "CH").strip().upper()
    return f"{ma_mon}-{int(ung_vien['ma_cau_hoi']):04d}"


def _gan_nhan_lien_quan(diem_lien_quan: float) -> str:
    if diem_lien_quan >= NGUONG_RAT_LIEN_QUAN:
        return RAT_LIEN_QUAN
    if diem_lien_quan >= NGUONG_LIEN_QUAN:
        return LIEN_QUAN
    return IT_LIEN_QUAN


def tinh_diem_lien_quan(
    diem_cosine: float,
    *,
    ma_muc_do_cau: int,
    clo_cau: str,
    bloom_muc_tieu: int | None = None,
    clo_muc_tieu: str | None = None,
) -> tuple[float, float, float]:
    """Tính (diem_lien_quan, match_bloom, match_clo) với chuẩn hóa trọng số khi thiếu bộ lọc."""
    sim = max(0.0, min(1.0, float(diem_cosine)))
    tong_trong_so = TRONG_SO_STS
    tong_diem = TRONG_SO_STS * sim

    match_bloom = 0.0
    if bloom_muc_tieu is not None:
        match_bloom = 1.0 if int(ma_muc_do_cau) == int(bloom_muc_tieu) else 0.0
        tong_diem += TRONG_SO_BLOOM * match_bloom
        tong_trong_so += TRONG_SO_BLOOM

    match_clo = 0.0
    clo_dich = _chuan_hoa_clo(clo_muc_tieu)
    if clo_dich:
        match_clo = 1.0 if _chuan_hoa_clo(clo_cau) == clo_dich else 0.0
        tong_diem += TRONG_SO_CLO * match_clo
        tong_trong_so += TRONG_SO_CLO

    diem_cuoi = max(0.0, min(1.0, tong_diem / tong_trong_so))
    return round(diem_cuoi, 4), match_bloom, match_clo


def tim_kiem_lien_quan(
    truy_van: str,
    ma_mon_hoc: str | None = "DSA",
    *,
    top_k: int = 10,
    so_ung_vien_loc_tho: int = SO_UNG_VIEN_LOC_THO_MAC_DINH,
    ma_chuong: int | None = None,
    loai_cau: str | None = None,
    bloom_muc_tieu: int | None = None,
    clo_muc_tieu: str | None = None,
    ma_cau_hoi_bo_qua: int | None = None,
    phu_thuoc: PhuThuocSTR | None = None,
) -> KetQuaTimKiem:
    """Tìm Top-k câu hỏi liên quan theo ngữ nghĩa và xếp hạng tinh theo Bloom / CLO."""
    if top_k < 1:
        raise ValueError("top_k phải lớn hơn hoặc bằng 1.")
    if bloom_muc_tieu is not None and not (1 <= int(bloom_muc_tieu) <= 4):
        raise ValueError("bloom_muc_tieu phải nằm trong khoảng 1..4.")

    ma_mon_chuan = ma_mon_hoc.strip() or None if isinstance(ma_mon_hoc, str) else None
    pt = phu_thuoc or tao_phu_thuoc_that()
    truy_van_sach = clean_question(truy_van)["clean_text"]
    vector = pt.ma_hoa(truy_van_sach)

    # Luôn lấy đủ rộng (ít nhất 50 hoặc 5 * top_k) để re-rank không làm rơi câu khớp Bloom/CLO
    can_lay = max(int(so_ung_vien_loc_tho), top_k * 5)
    if ma_cau_hoi_bo_qua is not None:
        can_lay += 1

    dong_tho = pt.tim_ung_vien(
        vector,
        ma_mon_chuan,
        top_k=can_lay,
        ma_chuong=ma_chuong,
        loai_cau=loai_cau,
        ten_model=pt.ten_model,
    )
    if ma_cau_hoi_bo_qua is not None:
        dong_tho = [d for d in dong_tho if int(d["ma_cau_hoi"]) != int(ma_cau_hoi_bo_qua)]

    da_cham: list[CauHoiLienQuan] = []
    for d in dong_tho:
        cos = max(-1.0, min(1.0, float(d["diem_tuong_dong"])))
        diem_lq, m_bloom, m_clo = tinh_diem_lien_quan(
            cos,
            ma_muc_do_cau=int(d["ma_muc_do"]),
            clo_cau=d.get("clo", ""),
            bloom_muc_tieu=bloom_muc_tieu,
            clo_muc_tieu=clo_muc_tieu,
        )
        ma_mon_cau = str(d.get("ma_mon_hoc") or ma_mon_chuan or "")
        da_cham.append(
            CauHoiLienQuan(
                ma_cau_hoi=int(d["ma_cau_hoi"]),
                ma_hien_thi=_tao_ma_hien_thi(d),
                ma_mon_hoc=ma_mon_cau,
                ten_mon_hoc=str(d.get("ten_mon_hoc") or ma_mon_cau),
                ma_chuong=int(d["ma_chuong"]),
                ten_chuong=str(d.get("ten_chuong") or ""),
                ma_muc_do=int(d["ma_muc_do"]),
                ten_muc_do=str(d.get("ten_muc_do") or ""),
                clo=_chuan_hoa_clo(d.get("clo")),
                loai_cau=str(d.get("loai_cau") or "ESSAY").upper(),
                noi_dung=str(d["noi_dung"]),
                diem_cosine=round(cos, 4),
                match_bloom=m_bloom,
                match_clo=m_clo,
                diem_lien_quan=diem_lq,
                phan_tram_lien_quan=round(diem_lq * 100, 1),
                muc_lien_quan=_gan_nhan_lien_quan(diem_lq),
            )
        )

    # Sắp xếp giảm dần theo điểm tổng, hòa thì ưu tiên điểm cosine cao hơn
    da_cham.sort(key=lambda x: (x.diem_lien_quan, x.diem_cosine), reverse=True)
    ket_qua_cuoi = da_cham[:top_k]

    logger.info(
        "tim_kiem_lien_quan: mon=%s, loc_tho=%d, tra_ve=%d",
        ma_mon_chuan or "TAT_CA",
        len(dong_tho),
        len(ket_qua_cuoi),
    )
    return KetQuaTimKiem(
        truy_van_sach=truy_van_sach,
        ma_mon_hoc=ma_mon_chuan,
        tong_ung_vien_loc_tho=len(dong_tho),
        ket_qua=ket_qua_cuoi,
    )