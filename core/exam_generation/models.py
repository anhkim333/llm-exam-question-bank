from __future__ import annotations

import math
from collections import Counter
from collections.abc import Callable, Mapping
from dataclasses import asdict, dataclass, field
from typing import Any, TypeVar

from core.clean import chuan_hoa_clo, chuan_hoa_loai_cau

NGUONG_TUONG_DONG_MAC_DINH = 0.70
SO_DE_LOAI_TRU_MAC_DINH = 0
TONG_DIEM_MAC_DINH = 10.0
SO_BUOC_DUYET_TOI_DA = 50_000
THOI_GIAN_GIAI_TOI_DA_GIAY = 5.0

TEN_BLOOM_MAC_DINH: dict[int, str] = {
    1: "Nhận biết",
    2: "Thông hiểu",
    3: "Vận dụng",
    4: "Vận dụng cao",
}

_K = TypeVar("_K")


@dataclass
class MaTranDeThi:
    ma_mon_hoc: str
    tieu_de: str
    tong_so_cau: int
    thoi_gian_lam_bai: int = 60
    phan_bo_bloom: dict[int, int] = field(default_factory=dict)
    rang_buoc_chuong: dict[int, tuple[int, int]] = field(default_factory=dict)
    rang_buoc_clo: dict[str, tuple[int, int]] = field(default_factory=dict)
    loai_cau: str | None = None
    so_cau_loai: dict[str, int] = field(default_factory=dict)
    loai_tru_n_de_gan_nhat: int = SO_DE_LOAI_TRU_MAC_DINH
    nguong_tuong_dong_toi_da: float = NGUONG_TUONG_DONG_MAC_DINH
    so_ma_de: int = 1
    tong_diem: float = TONG_DIEM_MAC_DINH
    seed: int | None = None


@dataclass
class CauHoiTrongDe:
    thu_tu: int
    ma_cau_hoi: int
    ma_hien_thi: str
    ma_chuong: int
    thu_tu_chuong: int
    ten_chuong: str
    ma_muc_do: int
    ten_muc_do: str
    clo: str
    loai_cau: str
    noi_dung: str
    lua_chon: dict[str, str]
    dap_an_dung: str
    diem: float
    ma_cau_cha: int | None = None
    thu_tu_y: int | None = None
    noi_dung_cha: str = ""
    loai_nhom: str = ""
    kieu_hien_thi: str = ""


@dataclass(frozen=True)
class ExamUnit:
    unit_id: str
    la_nhom: bool
    loai_nhom: str
    ma_cau_cha: int | None
    noi_dung_cha: str
    cac_cau: tuple[dict[str, Any], ...]
    so_y: int
    dem_bloom: dict[int, int]
    dem_chuong: dict[int, int]
    dem_clo: dict[str, int]
    dem_loai: dict[str, int]
    so_lan_da_dung_max: int
    kieu_hien_thi: str = ""


@dataclass
class MaDeThi:
    ma_de: str
    cac_cau: list[CauHoiTrongDe]
    bang_dap_an: dict[int, str]


@dataclass
class KetQuaSinhDe:
    kha_thi: bool
    ma_mon_hoc: str
    tieu_de: str
    thoi_gian_lam_bai: int
    tong_so_cau: int
    tong_diem: float
    seed: int
    nguong_tuong_dong_toi_da: float
    so_ung_vien_hop_le: int
    so_cap_xung_dot: int
    diem_tuong_dong_cao_nhat_trong_de: float | None = None
    cap_giong_nhat_trong_de: dict[str, Any] | None = None
    loi_kha_thi: list[str] = field(default_factory=list)
    de_goc: list[CauHoiTrongDe] = field(default_factory=list)
    cac_ma_de: list[MaDeThi] = field(default_factory=list)
    thong_ke: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class PhuThuocSinhDe:
    lay_ung_vien: Callable[..., list[dict[str, Any]]]
    lay_cap_xung_dot: Callable[[list[int], float], list[tuple[int, int, float]]]
    lay_cap_giong_nhat: Callable[[list[int]], dict[str, Any] | None] | None = None


def trich_dap_an(cau: Mapping[str, Any]) -> dict[str, Any]:
    raw = cau.get("dap_an")
    return raw if isinstance(raw, dict) else {}


def trich_clo(cau: Mapping[str, Any]) -> str:
    return chuan_hoa_clo(cau.get("clo") or trich_dap_an(cau).get("clo") or "")


def trich_loai_cau(cau: Mapping[str, Any]) -> str:
    return chuan_hoa_loai_cau(cau.get("loai_cau") or trich_dap_an(cau).get("loai_cau"))


def tao_ma_hien_thi(ung_vien: Mapping[str, Any], ma_mon_mac_dinh: str = "CH") -> str:
    ma_rieng = str(trich_dap_an(ung_vien).get("ma_cau_hoi_excel") or "").strip()
    if ma_rieng:
        return ma_rieng
    ma_mon = str(ung_vien.get("ma_mon_hoc") or ma_mon_mac_dinh).strip().upper()
    return f"{ma_mon}-{int(ung_vien['ma_cau_hoi']):04d}"


def _tao_exam_unit(
    unit_id: str,
    *,
    la_nhom: bool,
    ma_cau_cha: int | None,
    cac_cau: list[dict[str, Any]],
) -> ExamUnit:
    cac_cau_sap = tuple(
        sorted(
            cac_cau,
            key=lambda c: (
                int(c.get("thu_tu_y") or 0),
                int(c["ma_cau_hoi"]),
            ),
        )
    )
    dem_bloom = dict(Counter(int(c["ma_muc_do"]) for c in cac_cau_sap))
    dem_chuong = dict(Counter(int(c["ma_chuong"]) for c in cac_cau_sap))
    dem_clo = dict(Counter(trich_clo(c) for c in cac_cau_sap))
    dem_loai = dict(Counter(trich_loai_cau(c) for c in cac_cau_sap))
    so_lan_max = max((int(c.get("so_lan_da_dung", 0)) for c in cac_cau_sap), default=0)

    noi_dung_cha = ""
    loai_nhom = ""
    kieu_hien_thi = ""
    if la_nhom:
        noi_dung_cha = next(
            (str(c.get("noi_dung_cha") or "").strip() for c in cac_cau_sap if c.get("noi_dung_cha")),
            "",
        )
        loai_nhom = next(
            (str(c.get("loai_nhom") or "").strip().upper() for c in cac_cau_sap if c.get("loai_nhom")),
            "",
        )
        if not loai_nhom:
            loai_nhom = "GROUP_MCQ" if "MCQ" in dem_loai else "GROUP_ESSAY"
        kieu_hien_thi = next(
            (str(c.get("kieu_hien_thi") or "").strip().lower() for c in cac_cau_sap if c.get("kieu_hien_thi")),
            "",
        )

    return ExamUnit(
        unit_id=unit_id,
        la_nhom=la_nhom,
        loai_nhom=loai_nhom,
        ma_cau_cha=ma_cau_cha,
        noi_dung_cha=noi_dung_cha,
        cac_cau=cac_cau_sap,
        so_y=len(cac_cau_sap),
        dem_bloom=dem_bloom,
        dem_chuong=dem_chuong,
        dem_clo=dem_clo,
        dem_loai=dem_loai,
        so_lan_da_dung_max=so_lan_max,
        kieu_hien_thi=kieu_hien_thi,
    )


def gom_thanh_khoi(ung_vien: list[dict[str, Any]]) -> list[ExamUnit]:
    """Gom danh sách ứng viên phẳng thành các khối nguyên tử ExamUnit (câu đơn hoặc cụm Cha–Con)."""
    nhom_map: dict[int, list[dict[str, Any]]] = {}
    thu_tu_khoi: list[tuple[bool, int]] = []
    don_map: dict[int, dict[str, Any]] = {}

    for u in ung_vien:
        cha_raw = u.get("ma_cau_cha")
        if cha_raw is None:
            ma_id = int(u["ma_cau_hoi"])
            don_map[ma_id] = u
            thu_tu_khoi.append((False, ma_id))
        else:
            cha_id = int(cha_raw)
            if cha_id not in nhom_map:
                nhom_map[cha_id] = []
                thu_tu_khoi.append((True, cha_id))
            nhom_map[cha_id].append(u)

    ket_qua: list[ExamUnit] = []
    for la_nhom, khoa_id in thu_tu_khoi:
        if la_nhom:
            ket_qua.append(
                _tao_exam_unit(
                    f"G:{khoa_id}",
                    la_nhom=True,
                    ma_cau_cha=khoa_id,
                    cac_cau=nhom_map[khoa_id],
                )
            )
        else:
            ket_qua.append(
                _tao_exam_unit(
                    f"S:{khoa_id}",
                    la_nhom=False,
                    ma_cau_cha=None,
                    cac_cau=[don_map[khoa_id]],
                )
            )
    return ket_qua


def _chuan_hoa_khoang(
    rang_buoc: Mapping[Any, tuple[int, int]] | None,
    *,
    chuan_hoa_khoa: Callable[[Any], _K],
    nhan_loai: str,
    tong_so_cau: int,
) -> dict[_K, tuple[int, int]]:
    ket_qua: dict[_K, tuple[int, int]] = {}
    for khoa_tho, khoang in (rang_buoc or {}).items():
        khoa = chuan_hoa_khoa(khoa_tho)
        if khoa == "":
            continue
        lo, hi = int(khoang[0]), int(khoang[1])
        if lo < 0 or hi < lo:
            raise ValueError(
                f"Khoảng số câu {nhan_loai} {khoa} không hợp lệ: [{lo}, {hi}]."
            )
        if khoa in ket_qua:
            raise ValueError(
                f"Trùng khóa ràng buộc {nhan_loai} sau chuẩn hóa: {khoa}."
            )
        ket_qua[khoa] = (lo, hi)
    if sum(lo for lo, _ in ket_qua.values()) > tong_so_cau:
        raise ValueError(
            f"Tổng số câu tối thiểu các {nhan_loai} vượt quá tổng số câu của đề."
        )
    return ket_qua


def kiem_tra_ma_tran(ma_tran: MaTranDeThi) -> MaTranDeThi:
    """Kiểm tra tính hợp lệ và chuẩn hóa toàn bộ thông số của ma trận đề thi."""
    ma_mon = str(ma_tran.ma_mon_hoc or "").strip()
    if not ma_mon:
        raise ValueError("Thiếu mã học phần (ma_mon_hoc).")
    tieu_de = str(ma_tran.tieu_de or "").strip()
    if not tieu_de:
        raise ValueError("Thiếu tiêu đề đề thi (tieu_de).")

    tong_so_cau = int(ma_tran.tong_so_cau)
    if tong_so_cau < 1:
        raise ValueError("tong_so_cau phải lớn hơn hoặc bằng 1.")
    if int(ma_tran.thoi_gian_lam_bai) < 1:
        raise ValueError("thoi_gian_lam_bai phải lớn hơn hoặc bằng 1 phút.")
    if not (0.0 < float(ma_tran.nguong_tuong_dong_toi_da) <= 1.0):
        raise ValueError("nguong_tuong_dong_toi_da phải nằm trong khoảng (0.0, 1.0].")
    if int(ma_tran.loai_tru_n_de_gan_nhat) < 0:
        raise ValueError("loai_tru_n_de_gan_nhat không được âm.")
    if not (1 <= int(ma_tran.so_ma_de) <= 20):
        raise ValueError("so_ma_de phải nằm trong khoảng 1..20.")
    tong_diem = float(ma_tran.tong_diem)
    if not math.isfinite(tong_diem) or tong_diem <= 0:
        raise ValueError("tong_diem phải lớn hơn 0.")
    tong_phan_tram = round(tong_diem * 100)
    if abs(tong_diem * 100 - tong_phan_tram) > 1e-6:
        raise ValueError("tong_diem chỉ hỗ trợ tối đa 2 chữ số thập phân.")
    if tong_phan_tram < tong_so_cau:
        raise ValueError(
            f"tong_diem ({tong_diem:g}) quá nhỏ cho {tong_so_cau} câu "
            "(mỗi câu cần tối thiểu 0.01 điểm)."
        )
    tong_diem = round(tong_phan_tram / 100.0, 2)

    bloom_sach: dict[int, int] = {}
    for muc_tho, sl_tho in (ma_tran.phan_bo_bloom or {}).items():
        muc, sl = int(muc_tho), int(sl_tho)
        if not (1 <= muc <= 4):
            raise ValueError(f"Mức Bloom không hợp lệ: {muc_tho}. Chỉ chấp nhận 1..4.")
        if sl < 0:
            raise ValueError(f"Số câu mức Bloom {muc} không được âm.")
        if sl > 0:
            bloom_sach[muc] = sl
    if ma_tran.phan_bo_bloom and sum(bloom_sach.values()) != tong_so_cau:
        raise ValueError(
            f"Tổng số câu theo Bloom ({sum(bloom_sach.values())}) "
            f"phải bằng tổng số câu ({tong_so_cau})."
        )

    chuong_sach = _chuan_hoa_khoang(
        ma_tran.rang_buoc_chuong,
        chuan_hoa_khoa=int,
        nhan_loai="chương",
        tong_so_cau=tong_so_cau,
    )
    clo_sach = _chuan_hoa_khoang(
        ma_tran.rang_buoc_clo,
        chuan_hoa_khoa=chuan_hoa_clo,
        nhan_loai="CLO",
        tong_so_cau=tong_so_cau,
    )

    loai_loc: str | None = None
    if ma_tran.loai_cau:
        loai_chuan = str(ma_tran.loai_cau).strip().upper()
        if loai_chuan not in ("MCQ", "ESSAY"):
            raise ValueError("loai_cau chỉ chấp nhận 'MCQ', 'ESSAY' hoặc bỏ trống.")
        loai_loc = loai_chuan

    so_loai_sach: dict[str, int] = {}
    for loai_tho, sl_tho in (ma_tran.so_cau_loai or {}).items():
        loai_chuan = str(loai_tho).strip().upper()
        if loai_chuan not in ("MCQ", "ESSAY"):
            raise ValueError(
                f"Loại câu không hợp lệ: {loai_tho}. Chỉ chấp nhận 'MCQ' hoặc 'ESSAY'."
            )
        sl = int(sl_tho)
        if sl < 0:
            raise ValueError(f"Số câu loại {loai_chuan} không được âm.")
        if sl > 0:
            so_loai_sach[loai_chuan] = sl
    if ma_tran.so_cau_loai:
        if sum(so_loai_sach.values()) != tong_so_cau:
            raise ValueError(
                f"Tổng số câu theo loại ({sum(so_loai_sach.values())}) "
                f"phải bằng tổng số câu ({tong_so_cau})."
            )
        if loai_loc and any(k != loai_loc for k in so_loai_sach):
            raise ValueError("loai_cau và so_cau_loai đang mâu thuẫn nhau.")
        if loai_loc is None and len(so_loai_sach) == 1:
            loai_loc = next(iter(so_loai_sach))

    return MaTranDeThi(
        ma_mon_hoc=ma_mon,
        tieu_de=tieu_de,
        tong_so_cau=tong_so_cau,
        thoi_gian_lam_bai=int(ma_tran.thoi_gian_lam_bai),
        phan_bo_bloom=bloom_sach,
        rang_buoc_chuong=chuong_sach,
        rang_buoc_clo=clo_sach,
        loai_cau=loai_loc,
        so_cau_loai=so_loai_sach,
        loai_tru_n_de_gan_nhat=int(ma_tran.loai_tru_n_de_gan_nhat),
        nguong_tuong_dong_toi_da=float(ma_tran.nguong_tuong_dong_toi_da),
        so_ma_de=int(ma_tran.so_ma_de),
        tong_diem=tong_diem,
        seed=ma_tran.seed,
    )