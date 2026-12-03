from __future__ import annotations
import logging
from dataclasses import asdict, dataclass, field
from typing import Any, Callable
from application.clean import clean_question
from application.sts_rules import kiem_tra_bay

logger = logging.getLogger(__name__)

TRUNG = "TRUNG"
NGHI_TRUNG = "NGHI_TRUNG"
MOI = "MOI"

MUC_NGHIEM_TRONG: dict[str, int] = {MOI: 0, NGHI_TRUNG: 1, TRUNG: 2}

NGUONG_TRUNG_MAC_DINH = 0.85
NGUONG_NGHI_TRUNG_MAC_DINH = 0.65

THUAT_TOAN_HASH = "HASH"
THUAT_TOAN_COSINE = "COSINE"
THUAT_TOAN_COSINE_RULE = "COSINE_RULE"


@dataclass
class UngVien:
    ma_cau_hoi: int
    noi_dung: str
    diem_cosine: float
    ket_luan: str
    ket_luan_tho: str = MOI
    can_xem_ky: bool = False
    ly_do_bay: list[str] = field(default_factory=list)


@dataclass
class KetQuaKiemTra:
    ket_luan: str
    trung_hash: bool
    thuat_toan: str
    diem_cao_nhat: float | None
    ung_vien: list[UngVien]
    noi_dung_da_lam_sach: str
    ma_lich_su: int | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class PhuThuoc:
    tim_theo_hash: Callable[[str], dict[str, Any] | None]
    ma_hoa: Callable[[str], Any]
    tim_top_k: Callable[..., list[dict[str, Any]]]
    ghi_log_trung: Callable[..., int]
    ten_model: str | None = None


def tao_phu_thuoc_that() -> PhuThuoc:
    from application import db, embed

    return PhuThuoc(
        tim_theo_hash=db.find_by_hash,
        ma_hoa=embed.embed_one,
        tim_top_k=db.search_top_k,
        ghi_log_trung=db.insert_duplicate_log,
        ten_model=embed.MODEL_NAME,
    )


def _ep_cosine(diem: float) -> float:
    return max(-1.0, min(1.0, float(diem)))


def kiem_tra_nguong(nguong_trung: float, nguong_nghi_trung: float) -> None:
    if not (-1.0 <= nguong_nghi_trung < nguong_trung <= 1.0):
        raise ValueError(
            "Cần -1 <= nguong_nghi_trung < nguong_trung <= 1, nhưng nhận "
            f"nguong_nghi_trung={nguong_nghi_trung}, nguong_trung={nguong_trung}."
        )


def phan_loai(
    diem_cosine: float,
    nguong_trung: float = NGUONG_TRUNG_MAC_DINH,
    nguong_nghi_trung: float = NGUONG_NGHI_TRUNG_MAC_DINH,
) -> str:
    kiem_tra_nguong(nguong_trung, nguong_nghi_trung)
    diem = _ep_cosine(diem_cosine)
    if diem >= nguong_trung:
        return TRUNG
    if diem >= nguong_nghi_trung:
        return NGHI_TRUNG
    return MOI


def ap_hau_kiem(ket_luan_tho: str, ly_do_bay: list[str]) -> tuple[str, bool]:
    if ket_luan_tho == MOI:
        return MOI, False
    if ket_luan_tho == TRUNG and ly_do_bay:
        return NGHI_TRUNG, True
    return ket_luan_tho, bool(ly_do_bay)


def danh_gia_ung_vien(
    cau_moi: str,
    ung_vien_tho: dict[str, Any],
    nguong_trung: float = NGUONG_TRUNG_MAC_DINH,
    nguong_nghi_trung: float = NGUONG_NGHI_TRUNG_MAC_DINH,
) -> UngVien:
    diem = _ep_cosine(ung_vien_tho["diem_tuong_dong"])
    ket_luan_tho = phan_loai(diem, nguong_trung, nguong_nghi_trung)
    ly_do = kiem_tra_bay(cau_moi, ung_vien_tho["noi_dung"]) if ket_luan_tho != MOI else []
    ket_luan, can_xem_ky = ap_hau_kiem(ket_luan_tho, ly_do)
    return UngVien(
        ma_cau_hoi=int(ung_vien_tho["ma_cau_hoi"]),
        noi_dung=ung_vien_tho["noi_dung"],
        diem_cosine=diem,
        ket_luan=ket_luan,
        ket_luan_tho=ket_luan_tho,
        can_xem_ky=can_xem_ky,
        ly_do_bay=ly_do,
    )


def _ket_qua_tu_hash(cau_sach: str, cau_trung: dict[str, Any]) -> KetQuaKiemTra:
    ung_vien = UngVien(
        ma_cau_hoi=int(cau_trung["ma_cau_hoi"]),
        noi_dung=cau_trung["noi_dung"],
        diem_cosine=1.0,
        ket_luan=TRUNG,
        ket_luan_tho=TRUNG,
    )
    return KetQuaKiemTra(
        ket_luan=TRUNG,
        trung_hash=True,
        thuat_toan=THUAT_TOAN_HASH,
        diem_cao_nhat=1.0,
        ung_vien=[ung_vien],
        noi_dung_da_lam_sach=cau_sach,
    )


def _chon_ung_vien_chinh(ung_vien: list[UngVien], ket_luan: str) -> UngVien | None:
    return next((u for u in ung_vien if u.ket_luan == ket_luan), None)


def _tim_ung_vien(
    pt: PhuThuoc,
    cau_sach: str,
    ma_mon_hoc: str,
    top_k: int,
    nguong_trung: float,
    nguong_nghi_trung: float,
    ma_cau_hoi_bo_qua: int | None,
) -> list[UngVien]:
    vector = pt.ma_hoa(cau_sach)
    can_lay = top_k + (1 if ma_cau_hoi_bo_qua is not None else 0)
    dong_tho = pt.tim_top_k(vector, ma_mon_hoc, top_k=can_lay, ten_model=pt.ten_model)
    dong_tho = [
        d for d in dong_tho if int(d["ma_cau_hoi"]) != ma_cau_hoi_bo_qua
    ][:top_k]
    return [
        danh_gia_ung_vien(cau_sach, d, nguong_trung, nguong_nghi_trung)
        for d in dong_tho
    ]


def kiem_tra_trung(
    noi_dung_moi: str,
    ma_mon_hoc: str = "DSA",
    *,
    top_k: int = 5,
    nguong_trung: float = NGUONG_TRUNG_MAC_DINH,
    nguong_nghi_trung: float = NGUONG_NGHI_TRUNG_MAC_DINH,
    ghi_log: bool = False,
    ma_cau_hoi_bo_qua: int | None = None,
    phu_thuoc: PhuThuoc | None = None,
) -> KetQuaKiemTra:
    if top_k < 1:
        raise ValueError("top_k phải lớn hơn hoặc bằng 1.")
    kiem_tra_nguong(nguong_trung, nguong_nghi_trung)
    pt = phu_thuoc or tao_phu_thuoc_that()

    cau = clean_question(noi_dung_moi)
    cau_sach = cau["clean_text"]

    cau_trung = pt.tim_theo_hash(cau["content_hash"])
    if cau_trung is not None and int(cau_trung["ma_cau_hoi"]) != ma_cau_hoi_bo_qua:
        ket_qua = _ket_qua_tu_hash(cau_sach, cau_trung)
        if ghi_log:
            ket_qua.ma_lich_su = pt.ghi_log_trung(
                noi_dung_kiem_tra=cau_sach,
                ma_cau_hoi_trung=int(cau_trung["ma_cau_hoi"]),
                diem_tuong_dong=1.0,
                thuat_toan_su_dung=THUAT_TOAN_HASH,
                ma_cau_hoi_goc=ma_cau_hoi_bo_qua,
            )
        return ket_qua

    ung_vien = _tim_ung_vien(
        pt, cau_sach, ma_mon_hoc, top_k, nguong_trung, nguong_nghi_trung, ma_cau_hoi_bo_qua
    )
    ket_luan = max(
        (u.ket_luan for u in ung_vien),
        key=lambda muc: MUC_NGHIEM_TRONG[muc],
        default=MOI,
    )
    chinh = _chon_ung_vien_chinh(ung_vien, ket_luan)
    thuat_toan = THUAT_TOAN_COSINE_RULE if chinh and chinh.ly_do_bay else THUAT_TOAN_COSINE
    ket_qua = KetQuaKiemTra(
        ket_luan=ket_luan,
        trung_hash=False,
        thuat_toan=thuat_toan,
        diem_cao_nhat=max((u.diem_cosine for u in ung_vien), default=None),
        ung_vien=ung_vien,
        noi_dung_da_lam_sach=cau_sach,
    )
    if ghi_log and ket_luan != MOI and chinh is not None:
        ket_qua.ma_lich_su = pt.ghi_log_trung(
            noi_dung_kiem_tra=cau_sach,
            ma_cau_hoi_trung=chinh.ma_cau_hoi,
            diem_tuong_dong=chinh.diem_cosine,
            thuat_toan_su_dung=thuat_toan,
            ma_cau_hoi_goc=ma_cau_hoi_bo_qua,
        )
    logger.info("kiem_tra_trung: ket_luan=%s, thuat_toan=%s", ket_luan, thuat_toan)
    return ket_qua