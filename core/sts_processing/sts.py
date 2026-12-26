from __future__ import annotations

import logging
import math
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from typing import Any

from core.clean import clean_question, ghep_ngu_canh_cau_con, gop_mot_dong, tao_ma_bam
from core.sts_processing.sts_rules import (
    canh_bao_dap_an_mcq,
    canh_bao_ngu_canh_cha,
    kiem_tra_bay,
)

logger = logging.getLogger(__name__)

TRUNG = "TRUNG"
NGHI_TRUNG = "NGHI_TRUNG"
MOI = "MOI"

MUC_NGHIEM_TRONG: dict[str, int] = {MOI: 0, NGHI_TRUNG: 1, TRUNG: 2}

NGUONG_TRUNG_MAC_DINH = 0.85
NGUONG_NGHI_TRUNG_MAC_DINH = 0.65

THUAT_TOAN_HASH = "HASH"
THUAT_TOAN_HASH_RULE = "HASH_RULE"
THUAT_TOAN_COSINE = "COSINE"
THUAT_TOAN_COSINE_RULE = "COSINE_RULE"


def _tao_ma_hien_thi(ma_cau_hoi: int, ma_mon_hoc: str, dap_an: Any) -> str:
    if isinstance(dap_an, dict):
        ma_excel = str(dap_an.get("ma_cau_hoi_excel") or "").strip()
        if ma_excel:
            return ma_excel
    tien_to = (ma_mon_hoc or "Q").strip().upper()
    return f"{tien_to}-{ma_cau_hoi:04d}"


def _tinh_phan_tram(diem_cosine: float) -> float:
    return round(max(0.0, min(1.0, diem_cosine)) * 100.0, 1)


def _trich_metadata(dong: dict[str, Any], ma_mon_hoc: str) -> dict[str, Any]:
    ma_cau_hoi = int(dong["ma_cau_hoi"])
    dap_an = dong.get("dap_an")
    mon = str(dong.get("ma_mon_hoc") or ma_mon_hoc or "")
    ma_muc_do_tho = dong.get("ma_muc_do")
    clo_tho = dong.get("clo")
    if not clo_tho and isinstance(dap_an, dict):
        clo_tho = dap_an.get("clo")

    ma_cau_cha_tho = dong.get("ma_cau_cha")
    thu_tu_y_tho = dong.get("thu_tu_y")
    return {
        "ma_hien_thi": _tao_ma_hien_thi(ma_cau_hoi, mon, dap_an),
        "ten_chuong": str(dong.get("ten_chuong") or ""),
        "ma_muc_do": int(ma_muc_do_tho) if ma_muc_do_tho is not None else None,
        "ten_muc_do": str(dong.get("ten_muc_do") or ""),
        "clo": str(clo_tho or ""),
        "ma_cau_cha": int(ma_cau_cha_tho) if ma_cau_cha_tho is not None else None,
        "thu_tu_y": int(thu_tu_y_tho) if thu_tu_y_tho is not None else None,
        "noi_dung_cha": str(dong.get("noi_dung_cha") or ""),
    }


def _lay_noi_dung_dap_an_mcq(dap_an: Any) -> str:
    if not isinstance(dap_an, dict):
        return ""
    if str(dap_an.get("loai_cau") or "").upper() != "MCQ":
        return ""
    ky_tu = str(dap_an.get("dap_an_dung") or "").strip().upper()
    lua_chon = dap_an.get("lua_chon")
    if isinstance(lua_chon, dict) and ky_tu in lua_chon:
        return str(lua_chon.get(ky_tu) or "").strip()
    return ""


@dataclass
class UngVien:
    ma_cau_hoi: int
    noi_dung: str
    diem_cosine: float
    ket_luan: str
    ket_luan_tho: str = MOI
    can_xem_ky: bool = False
    ly_do_bay: list[str] = field(default_factory=list)
    ma_hien_thi: str = ""
    phan_tram_tuong_dong: float = 0.0
    ten_chuong: str = ""
    ma_muc_do: int | None = None
    ten_muc_do: str = ""
    clo: str = ""
    ma_cau_cha: int | None = None
    thu_tu_y: int | None = None
    noi_dung_cha: str = ""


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
    tim_theo_hash: Callable[..., dict[str, Any] | None]
    ma_hoa: Callable[[str], Any]
    tim_top_k: Callable[..., list[dict[str, Any]]]
    ghi_log_trung: Callable[..., int]
    ten_model: str | None = None
    cau_hoi_ton_tai: Callable[[int], bool] | None = None


def tao_phu_thuoc_that() -> PhuThuoc:
    from core import db, embed

    return PhuThuoc(
        tim_theo_hash=db.find_by_hash,
        ma_hoa=embed.embed_one,
        tim_top_k=db.search_top_k,
        ghi_log_trung=db.insert_duplicate_log,
        ten_model=embed.MODEL_NAME,
        cau_hoi_ton_tai=db.question_exists,
    )


def _xac_dinh_ma_goc_ghi_log(
    pt: PhuThuoc, ma_cau_hoi_bo_qua: int | None
) -> int | None:
    if ma_cau_hoi_bo_qua is None:
        return None
    ma_goc = int(ma_cau_hoi_bo_qua)
    if pt.cau_hoi_ton_tai is not None and not pt.cau_hoi_ton_tai(ma_goc):
        return None
    return ma_goc


def _ep_cosine(diem: float) -> float:
    return max(-1.0, min(1.0, float(diem)))


def _tinh_cosine_hai_vector(vec_a: Any, vec_b: Any) -> float:
    a = [float(x) for x in vec_a]
    b = [float(x) for x in vec_b]
    if not a or len(a) != len(b):
        return 0.0
    norm_a = math.sqrt(sum(x * x for x in a))
    norm_b = math.sqrt(sum(x * x for x in b))
    if norm_a <= 0.0 or norm_b <= 0.0:
        return 0.0
    return _ep_cosine(sum(x * y for x, y in zip(a, b)) / (norm_a * norm_b))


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
    *,
    ma_mon_hoc: str = "",
    dap_an_dung_moi: str = "",
    noi_dung_cha_moi: str = "",
) -> UngVien:
    diem = _ep_cosine(ung_vien_tho["diem_tuong_dong"])
    ket_luan_tho = phan_loai(diem, nguong_trung, nguong_nghi_trung)
    ly_do = kiem_tra_bay(cau_moi, ung_vien_tho["noi_dung"]) if ket_luan_tho != MOI else []
    if ket_luan_tho != MOI and noi_dung_cha_moi:
        ly_do = ly_do + canh_bao_ngu_canh_cha(
            noi_dung_cha_moi, str(ung_vien_tho.get("noi_dung_cha") or "")
        )
    if ket_luan_tho != MOI and dap_an_dung_moi:
        ly_do = ly_do + canh_bao_dap_an_mcq(
            dap_an_dung_moi, _lay_noi_dung_dap_an_mcq(ung_vien_tho.get("dap_an"))
        )
    ket_luan, can_xem_ky = ap_hau_kiem(ket_luan_tho, ly_do)
    meta = _trich_metadata(ung_vien_tho, ma_mon_hoc)
    return UngVien(
        ma_cau_hoi=int(ung_vien_tho["ma_cau_hoi"]),
        noi_dung=ung_vien_tho["noi_dung"],
        diem_cosine=diem,
        ket_luan=ket_luan,
        ket_luan_tho=ket_luan_tho,
        can_xem_ky=can_xem_ky,
        ly_do_bay=ly_do,
        phan_tram_tuong_dong=_tinh_phan_tram(diem),
        **meta,
    )


def _ket_qua_tu_hash(
    cau_sach: str,
    cau_trung: dict[str, Any],
    ma_mon_hoc: str = "",
    dap_an_dung_moi: str = "",
) -> KetQuaKiemTra:
    meta = _trich_metadata(cau_trung, ma_mon_hoc)
    ly_do = (
        canh_bao_dap_an_mcq(
            dap_an_dung_moi, _lay_noi_dung_dap_an_mcq(cau_trung.get("dap_an"))
        )
        if dap_an_dung_moi
        else []
    )
    ket_luan, can_xem_ky = ap_hau_kiem(TRUNG, ly_do)
    thuat_toan = THUAT_TOAN_HASH_RULE if ly_do else THUAT_TOAN_HASH
    ung_vien = UngVien(
        ma_cau_hoi=int(cau_trung["ma_cau_hoi"]),
        noi_dung=cau_trung["noi_dung"],
        diem_cosine=1.0,
        ket_luan=ket_luan,
        ket_luan_tho=TRUNG,
        can_xem_ky=can_xem_ky,
        ly_do_bay=ly_do,
        phan_tram_tuong_dong=100.0,
        **meta,
    )
    return KetQuaKiemTra(
        ket_luan=ket_luan,
        trung_hash=True,
        thuat_toan=thuat_toan,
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
    dap_an_dung_moi: str = "",
    van_ban_ma_hoa: str | None = None,
    *,
    ma_cau_cha_bo_qua: int | None = None,
    noi_dung_cha_moi: str = "",
) -> list[UngVien]:
    vector = pt.ma_hoa(
        van_ban_ma_hoa if van_ban_ma_hoa is not None else gop_mot_dong(cau_sach)
    )
    can_lay = top_k + (1 if ma_cau_hoi_bo_qua is not None else 0)
    if ma_cau_cha_bo_qua is not None:
        can_lay = max(can_lay, top_k * 2, top_k + 5)
    elif noi_dung_cha_moi:
        can_lay = max(can_lay, top_k * 3, 10)
    dong_tho = pt.tim_top_k(vector, ma_mon_hoc, top_k=can_lay, ten_model=pt.ten_model)
    dong_loc: list[dict[str, Any]] = []
    gioi_han_loc = can_lay if noi_dung_cha_moi else top_k
    for d in dong_tho:
        if int(d["ma_cau_hoi"]) == ma_cau_hoi_bo_qua:
            continue
        if (
            ma_cau_cha_bo_qua is not None
            and d.get("ma_cau_cha") is not None
            and int(d["ma_cau_cha"]) == ma_cau_cha_bo_qua
        ):
            continue
        dong_loc.append(d)
        if len(dong_loc) >= gioi_han_loc:
            break

    ma_bam_cha_moi = tao_ma_bam(noi_dung_cha_moi) if noi_dung_cha_moi else ""
    ma_bam_con_moi = tao_ma_bam(cau_sach) if ma_bam_cha_moi else ""
    vec_con_moi: Any = None
    da_cham_lai = False

    ket_qua: list[UngVien] = []
    for d in dong_loc:
        d_danh_gia = d
        cha_kho = str(d.get("noi_dung_cha") or "").strip()
        if (
            ma_bam_cha_moi
            and cha_kho
            and tao_ma_bam(cha_kho) == ma_bam_cha_moi
            and tao_ma_bam(str(d.get("noi_dung") or "")) != ma_bam_con_moi
        ):
            if vec_con_moi is None:
                vec_con_moi = pt.ma_hoa(gop_mot_dong(cau_sach))
            vec_con_kho = pt.ma_hoa(gop_mot_dong(str(d.get("noi_dung") or "")))
            d_danh_gia = {
                **d,
                "diem_tuong_dong": _tinh_cosine_hai_vector(vec_con_moi, vec_con_kho),
            }
            da_cham_lai = True
        ket_qua.append(
            danh_gia_ung_vien(
                cau_sach,
                d_danh_gia,
                nguong_trung,
                nguong_nghi_trung,
                ma_mon_hoc=ma_mon_hoc,
                dap_an_dung_moi=dap_an_dung_moi,
                noi_dung_cha_moi=noi_dung_cha_moi,
            )
        )
    if da_cham_lai or len(ket_qua) > top_k:
        ket_qua.sort(key=lambda u: u.diem_cosine, reverse=True)
    return ket_qua[:top_k]


def kiem_tra_trung(
    noi_dung_moi: str,
    ma_mon_hoc: str = "DSA",
    *,
    top_k: int = 5,
    nguong_trung: float = NGUONG_TRUNG_MAC_DINH,
    nguong_nghi_trung: float = NGUONG_NGHI_TRUNG_MAC_DINH,
    ghi_log: bool = False,
    ma_cau_hoi_bo_qua: int | None = None,
    ma_cau_cha_bo_qua: int | None = None,
    dap_an_dung_moi: str = "",
    noi_dung_cha: str = "",
    phu_thuoc: PhuThuoc | None = None,
) -> KetQuaKiemTra:
    if top_k < 1:
        raise ValueError("top_k phải lớn hơn hoặc bằng 1.")
    kiem_tra_nguong(nguong_trung, nguong_nghi_trung)
    pt = phu_thuoc or tao_phu_thuoc_that()

    cau = clean_question(noi_dung_moi, dap_an_dung_moi)
    cau_sach = cau["clean_text"]
    cha_sach = ""
    if noi_dung_cha and noi_dung_cha.strip():
        cha_sach = clean_question(noi_dung_cha)["clean_text"]
        van_ban_ngu_canh = ghep_ngu_canh_cau_con(cha_sach, cau_sach)
        ma_bam = tao_ma_bam(van_ban_ngu_canh, dap_an_dung_moi)
    else:
        van_ban_ngu_canh = gop_mot_dong(cau_sach)
        ma_bam = cau["content_hash"]

    if ma_cau_cha_bo_qua is not None:
        cau_trung = pt.tim_theo_hash(
            ma_bam, ma_mon_hoc, ma_cau_hoi_bo_qua, ma_cau_cha_bo_qua
        )
    elif ma_cau_hoi_bo_qua is not None:
        cau_trung = pt.tim_theo_hash(ma_bam, ma_mon_hoc, ma_cau_hoi_bo_qua)
    else:
        cau_trung = pt.tim_theo_hash(ma_bam, ma_mon_hoc)
    if (
        cau_trung is not None
        and int(cau_trung["ma_cau_hoi"]) != ma_cau_hoi_bo_qua
        and (
            ma_cau_cha_bo_qua is None
            or cau_trung.get("ma_cau_cha") is None
            or int(cau_trung["ma_cau_cha"]) != ma_cau_cha_bo_qua
        )
    ):
        ket_qua = _ket_qua_tu_hash(cau_sach, cau_trung, ma_mon_hoc, dap_an_dung_moi)
        if ghi_log:
            ket_qua.ma_lich_su = pt.ghi_log_trung(
                noi_dung_kiem_tra=cau_sach,
                ma_cau_hoi_trung=int(cau_trung["ma_cau_hoi"]),
                diem_tuong_dong=1.0,
                thuat_toan_su_dung=ket_qua.thuat_toan,
                ma_cau_hoi_goc=_xac_dinh_ma_goc_ghi_log(pt, ma_cau_hoi_bo_qua),
            )
        return ket_qua

    ung_vien = _tim_ung_vien(
        pt,
        cau_sach,
        ma_mon_hoc,
        top_k,
        nguong_trung,
        nguong_nghi_trung,
        ma_cau_hoi_bo_qua,
        dap_an_dung_moi,
        van_ban_ma_hoa=van_ban_ngu_canh,
        ma_cau_cha_bo_qua=ma_cau_cha_bo_qua,
        noi_dung_cha_moi=cha_sach,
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
            ma_cau_hoi_goc=_xac_dinh_ma_goc_ghi_log(pt, ma_cau_hoi_bo_qua),
        )
    logger.info("kiem_tra_trung: ket_luan=%s, thuat_toan=%s", ket_luan, thuat_toan)
    return ket_qua