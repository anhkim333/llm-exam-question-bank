from __future__ import annotations
import hashlib
import logging
import random
import re
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass, field
from typing import Any, Callable

from application.clean import (
    CAC_LUA_CHON,
    bo_dau_thuong,
    chuan_hoa_clo,
    chuan_hoa_loai_cau,
)

logger = logging.getLogger(__name__)

NGUONG_TUONG_DONG_MAC_DINH = 0.70
SO_DE_LOAI_TRU_MAC_DINH = 0
TONG_DIEM_MAC_DINH = 10.0
SO_BUOC_DUYET_TOI_DA = 50_000

_TEN_BLOOM_MAC_DINH: dict[int, str] = {
    1: "Nhận biết",
    2: "Thông hiểu",
    3: "Vận dụng",
    4: "Vận dụng cao",
}
_MAU_CO_DINH_LUA_CHON = re.compile(
    r"\b(tat ca|ca [a-d] va [a-d]|cac phuong an tren|cac dap an tren|khong co dap an)\b",
    re.IGNORECASE,
)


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


def tao_phu_thuoc_that() -> PhuThuocSinhDe:
    from application import db

    return PhuThuocSinhDe(
        lay_ung_vien=db.get_exam_candidates,
        lay_cap_xung_dot=db.get_conflict_pairs,
        lay_cap_giong_nhat=db.get_max_pair_similarity,
    )


def _tao_ma_hien_thi(ung_vien: dict[str, Any], ma_mon_mac_dinh: str = "CH") -> str:
    dap_an = ung_vien.get("dap_an") or {}
    ma_rieng = str(dap_an.get("ma_cau_hoi_excel") or "").strip()
    if ma_rieng:
        return ma_rieng
    ma_mon = str(ung_vien.get("ma_mon_hoc") or ma_mon_mac_dinh).strip().upper()
    return f"{ma_mon}-{int(ung_vien['ma_cau_hoi']):04d}"


def kiem_tra_ma_tran(ma_tran: MaTranDeThi) -> MaTranDeThi:
    """Kiểm tra tính hợp lệ và chuẩn hóa toàn bộ thông số của ma trận đề thi."""
    ma_mon = str(ma_tran.ma_mon_hoc or "").strip()
    if not ma_mon:
        raise ValueError("Thiếu mã học phần (ma_mon_hoc).")
    tieu_de = str(ma_tran.tieu_de or "").strip()
    if not tieu_de:
        raise ValueError("Thiếu tiêu đề đề thi (tieu_de).")
    if int(ma_tran.tong_so_cau) < 1:
        raise ValueError("tong_so_cau phải lớn hơn hoặc bằng 1.")
    if int(ma_tran.thoi_gian_lam_bai) < 1:
        raise ValueError("thoi_gian_lam_bai phải lớn hơn hoặc bằng 1 phút.")
    if not (0.0 < float(ma_tran.nguong_tuong_dong_toi_da) <= 1.0):
        raise ValueError("nguong_tuong_dong_toi_da phải nằm trong khoảng (0.0, 1.0].")
    if int(ma_tran.loai_tru_n_de_gan_nhat) < 0:
        raise ValueError("loai_tru_n_de_gan_nhat không được âm.")
    if not (1 <= int(ma_tran.so_ma_de) <= 20):
        raise ValueError("so_ma_de phải nằm trong khoảng 1..20.")
    if float(ma_tran.tong_diem) <= 0:
        raise ValueError("tong_diem phải lớn hơn 0.")

    tong_so_cau = int(ma_tran.tong_so_cau)

    bloom_sach: dict[int, int] = {}
    for muc_tho, sl_tho in (ma_tran.phan_bo_bloom or {}).items():
        muc = int(muc_tho)
        sl = int(sl_tho)
        if not (1 <= muc <= 4):
            raise ValueError(f"Mức Bloom không hợp lệ: {muc_tho}. Chỉ chấp nhận 1..4.")
        if sl < 0:
            raise ValueError(f"Số câu mức Bloom {muc} không được âm.")
        if sl > 0:
            bloom_sach[muc] = sl
    if bloom_sach and sum(bloom_sach.values()) != tong_so_cau:
        raise ValueError(
            f"Tổng số câu theo Bloom ({sum(bloom_sach.values())}) phải bằng tổng số câu ({tong_so_cau})."
        )

    chuong_sach: dict[int, tuple[int, int]] = {}
    for ch_tho, khoang in (ma_tran.rang_buoc_chuong or {}).items():
        ma_ch = int(ch_tho)
        lo, hi = int(khoang[0]), int(khoang[1])
        if lo < 0 or hi < lo:
            raise ValueError(f"Khoảng số câu chương {ma_ch} không hợp lệ: [{lo}, {hi}].")
        chuong_sach[ma_ch] = (lo, hi)
    if sum(lo for lo, _ in chuong_sach.values()) > tong_so_cau:
        raise ValueError("Tổng số câu tối thiểu các chương vượt quá tổng số câu của đề.")

    clo_sach: dict[str, tuple[int, int]] = {}
    for clo_tho, khoang in (ma_tran.rang_buoc_clo or {}).items():
        nhan = chuan_hoa_clo(clo_tho)
        if not nhan:
            continue
        lo, hi = int(khoang[0]), int(khoang[1])
        if lo < 0 or hi < lo:
            raise ValueError(f"Khoảng số câu {nhan} không hợp lệ: [{lo}, {hi}].")
        clo_sach[nhan] = (lo, hi)
    if sum(lo for lo, _ in clo_sach.values()) > tong_so_cau:
        raise ValueError("Tổng số câu tối thiểu các CLO vượt quá tổng số câu của đề.")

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
            raise ValueError(f"Loại câu không hợp lệ: {loai_tho}. Chỉ chấp nhận 'MCQ' hoặc 'ESSAY'.")
        sl = int(sl_tho)
        if sl < 0:
            raise ValueError(f"Số câu loại {loai_chuan} không được âm.")
        if sl > 0:
            so_loai_sach[loai_chuan] = sl
    if so_loai_sach:
        if sum(so_loai_sach.values()) != tong_so_cau:
            raise ValueError(
                f"Tổng số câu theo loại ({sum(so_loai_sach.values())}) phải bằng tổng số câu ({tong_so_cau})."
            )
        if loai_loc and any(k != loai_loc for k in so_loai_sach):
            raise ValueError("loai_cau và so_cau_loai đang mâu thuẫn nhau.")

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
        tong_diem=float(ma_tran.tong_diem),
        seed=ma_tran.seed,
    )


def kiem_tra_kha_thi(
    ung_vien: list[dict[str, Any]],
    ma_tran: MaTranDeThi,
) -> list[str]:
    """Kiểm tra tính khả thi sớm theo từng chiều (Tổng câu, Bloom, Chương, CLO, Loại câu)."""
    loi: list[str] = []
    if len(ung_vien) < ma_tran.tong_so_cau:
        loi.append(
            f"Tổng số câu khả dụng không đủ: cần {ma_tran.tong_so_cau} câu, "
            f"chỉ có {len(ung_vien)} câu hợp lệ."
        )

    dem_bloom = Counter(int(u["ma_muc_do"]) for u in ung_vien)
    for muc, can in sorted(ma_tran.phan_bo_bloom.items()):
        co = dem_bloom.get(muc, 0)
        if co < can:
            loi.append(
                f"Mức Bloom {muc} ({_TEN_BLOOM_MAC_DINH.get(muc, '')}): "
                f"cần {can} câu, chỉ có {co} câu hợp lệ."
            )

    dem_chuong = Counter(int(u["ma_chuong"]) for u in ung_vien)
    ten_chuong_map = {
        int(u["ma_chuong"]): str(u.get("ten_chuong") or f"Mã chương {u['ma_chuong']}")
        for u in ung_vien
    }
    for ma_ch, (lo, _) in sorted(ma_tran.rang_buoc_chuong.items()):
        co = dem_chuong.get(ma_ch, 0)
        if co < lo:
            ten = ten_chuong_map.get(ma_ch, f"Mã chương {ma_ch}")
            loi.append(f"{ten}: cần tối thiểu {lo} câu, chỉ có {co} câu hợp lệ.")
    if ma_tran.rang_buoc_chuong:
        ngoai_chuong = sum(1 for u in ung_vien if int(u["ma_chuong"]) not in ma_tran.rang_buoc_chuong)
        tran_chuong = ngoai_chuong + sum(
            min(dem_chuong.get(c, 0), hi) for c, (_, hi) in ma_tran.rang_buoc_chuong.items()
        )
        if tran_chuong < ma_tran.tong_so_cau:
            loi.append(
                f"Giới hạn tối đa theo chương chỉ cho phép chọn tối đa {tran_chuong} câu "
                f"(nhỏ hơn tổng {ma_tran.tong_so_cau} câu)."
            )

    dem_clo = Counter(chuan_hoa_clo(u.get("clo", "")) for u in ung_vien)
    for nhan_clo, (lo, _) in sorted(ma_tran.rang_buoc_clo.items()):
        co = dem_clo.get(nhan_clo, 0)
        if co < lo:
            loi.append(f"{nhan_clo}: cần tối thiểu {lo} câu, chỉ có {co} câu hợp lệ.")
    if ma_tran.rang_buoc_clo:
        ngoai_clo = sum(
            1 for u in ung_vien if chuan_hoa_clo(u.get("clo", "")) not in ma_tran.rang_buoc_clo
        )
        tran_clo = ngoai_clo + sum(
            min(dem_clo.get(c, 0), hi) for c, (_, hi) in ma_tran.rang_buoc_clo.items()
        )
        if tran_clo < ma_tran.tong_so_cau:
            loi.append(
                f"Giới hạn tối đa theo CLO chỉ cho phép chọn tối đa {tran_clo} câu "
                f"(nhỏ hơn tổng {ma_tran.tong_so_cau} câu)."
            )

    dem_loai = Counter(chuan_hoa_loai_cau(u.get("loai_cau")) for u in ung_vien)
    for loai, can in sorted(ma_tran.so_cau_loai.items()):
        co = dem_loai.get(loai, 0)
        if co < can:
            loi.append(f"Loại câu {loai}: cần {can} câu, chỉ có {co} câu hợp lệ.")

    return loi


def _xay_do_thi_xung_dot(
    cac_cap: list[tuple[int, int, float]],
) -> dict[int, set[int]]:
    ke: dict[int, set[int]] = defaultdict(set)
    for ma_a, ma_b, _ in cac_cap:
        a, b = int(ma_a), int(ma_b)
        if a != b:
            ke[a].add(b)
            ke[b].add(a)
    return ke


def _giai_chon_cau(
    ung_vien: list[dict[str, Any]],
    xung_dot_theo_id: dict[int, set[int]],
    ma_tran: MaTranDeThi,
    seed: int,
    max_buoc: int = SO_BUOC_DUYET_TOI_DA,
) -> list[dict[str, Any]] | None:
    """Giải chọn đúng tong_so_cau câu hỏi thỏa ma trận & tránh cặp xung đột (Backtracking + MRV)."""
    rng = random.Random(seed)
    so_uv = len(ung_vien)
    tong_can = ma_tran.tong_so_cau

    nhieu = {i: rng.random() for i in range(so_uv)}
    thu_tu_uu_tien = sorted(
        range(so_uv),
        key=lambda i: (
            int(ung_vien[i].get("so_lan_da_dung", 0)),
            len(xung_dot_theo_id.get(int(ung_vien[i]["ma_cau_hoi"]), ())),
            nhieu[i],
        ),
    )
    ds = [ung_vien[i] for i in thu_tu_uu_tien]

    id_sang_idx = {int(u["ma_cau_hoi"]): idx for idx, u in enumerate(ds)}
    ke_xung_dot: list[list[int]] = [
        [
            id_sang_idx[nid]
            for nid in xung_dot_theo_id.get(int(u["ma_cau_hoi"]), ())
            if nid in id_sang_idx
        ]
        for u in ds
    ]

    bloom_cua = [int(u["ma_muc_do"]) for u in ds]
    chuong_cua = [int(u["ma_chuong"]) for u in ds]
    clo_cua = [chuan_hoa_clo(u.get("clo", "")) for u in ds]
    loai_cua = [chuan_hoa_loai_cau(u.get("loai_cau")) for u in ds]

    co_bloom = bool(ma_tran.phan_bo_bloom)
    co_loai = bool(ma_tran.so_cau_loai)

    hop_le_tinh = [True] * so_uv
    for i in range(so_uv):
        if co_bloom and bloom_cua[i] not in ma_tran.phan_bo_bloom:
            hop_le_tinh[i] = False
        if co_loai and loai_cua[i] not in ma_tran.so_cau_loai:
            hop_le_tinh[i] = False
        if chuong_cua[i] in ma_tran.rang_buoc_chuong and ma_tran.rang_buoc_chuong[chuong_cua[i]][1] == 0:
            hop_le_tinh[i] = False
        if clo_cua[i] in ma_tran.rang_buoc_clo and ma_tran.rang_buoc_clo[clo_cua[i]][1] == 0:
            hop_le_tinh[i] = False

    con_bloom = dict(ma_tran.phan_bo_bloom)
    con_loai = dict(ma_tran.so_cau_loai)
    dem_chuong: dict[int, int] = defaultdict(int)
    dem_clo: dict[str, int] = defaultdict(int)

    da_chon_co = [False] * so_uv
    bi_xung_dot = [0] * so_uv
    ket_qua_idx: list[int] = []
    so_buoc = 0

    def _co_the_chon(i: int) -> bool:
        if not hop_le_tinh[i] or da_chon_co[i] or bi_xung_dot[i] > 0:
            return False
        if co_bloom and con_bloom.get(bloom_cua[i], 0) <= 0:
            return False
        if co_loai and con_loai.get(loai_cua[i], 0) <= 0:
            return False
        ch = chuong_cua[i]
        if ch in ma_tran.rang_buoc_chuong and dem_chuong[ch] >= ma_tran.rang_buoc_chuong[ch][1]:
            return False
        cl = clo_cua[i]
        if cl in ma_tran.rang_buoc_clo and dem_clo[cl] >= ma_tran.rang_buoc_clo[cl][1]:
            return False
        return True

    def _quay_lui(so_da_chon: int) -> bool:
        nonlocal so_buoc
        if so_da_chon == tong_can:
            return True
        so_buoc += 1
        if so_buoc > max_buoc:
            return False

        con_lai = tong_can - so_da_chon
        thieu_ch = sum(max(0, lo - dem_chuong[c]) for c, (lo, _) in ma_tran.rang_buoc_chuong.items())
        if thieu_ch > con_lai:
            return False
        thieu_cl = sum(max(0, lo - dem_clo[c]) for c, (lo, _) in ma_tran.rang_buoc_clo.items())
        if thieu_cl > con_lai:
            return False

        kha_dung = [i for i in range(so_uv) if _co_the_chon(i)]
        if len(kha_dung) < con_lai:
            return False

        nhom_chat_nhat: list[int] | None = None

        if co_bloom:
            for muc, can in con_bloom.items():
                if can <= 0:
                    continue
                ds_muc = [i for i in kha_dung if bloom_cua[i] == muc]
                if len(ds_muc) < can:
                    return False
                if nhom_chat_nhat is None or len(ds_muc) < len(nhom_chat_nhat):
                    nhom_chat_nhat = ds_muc

        if co_loai:
            for loai, can in con_loai.items():
                if can <= 0:
                    continue
                ds_loai = [i for i in kha_dung if loai_cua[i] == loai]
                if len(ds_loai) < can:
                    return False
                if nhom_chat_nhat is None or len(ds_loai) < len(nhom_chat_nhat):
                    nhom_chat_nhat = ds_loai

        for ma_ch, (lo, _) in ma_tran.rang_buoc_chuong.items():
            thieu = lo - dem_chuong[ma_ch]
            if thieu > 0:
                ds_ch = [i for i in kha_dung if chuong_cua[i] == ma_ch]
                if len(ds_ch) < thieu:
                    return False
                if nhom_chat_nhat is None or len(ds_ch) < len(nhom_chat_nhat):
                    nhom_chat_nhat = ds_ch

        for nhan_cl, (lo, _) in ma_tran.rang_buoc_clo.items():
            thieu = lo - dem_clo[nhan_cl]
            if thieu > 0:
                ds_cl = [i for i in kha_dung if clo_cua[i] == nhan_cl]
                if len(ds_cl) < thieu:
                    return False
                if nhom_chat_nhat is None or len(ds_cl) < len(nhom_chat_nhat):
                    nhom_chat_nhat = ds_cl

        ung_vien_buoc = nhom_chat_nhat if nhom_chat_nhat is not None else kha_dung
        da_khoa_tam: list[int] = []

        for idx in ung_vien_buoc:
            da_chon_co[idx] = True
            for ke in ke_xung_dot[idx]:
                bi_xung_dot[ke] += 1
            if co_bloom:
                con_bloom[bloom_cua[idx]] -= 1
            if co_loai:
                con_loai[loai_cua[idx]] -= 1
            dem_chuong[chuong_cua[idx]] += 1
            dem_clo[clo_cua[idx]] += 1
            ket_qua_idx.append(idx)

            if _quay_lui(so_da_chon + 1):
                return True

            ket_qua_idx.pop()
            dem_clo[clo_cua[idx]] -= 1
            dem_chuong[chuong_cua[idx]] -= 1
            if co_loai:
                con_loai[loai_cua[idx]] += 1
            if co_bloom:
                con_bloom[bloom_cua[idx]] += 1
            for ke in ke_xung_dot[idx]:
                bi_xung_dot[ke] -= 1
            da_chon_co[idx] = False

            hop_le_tinh[idx] = False
            da_khoa_tam.append(idx)

        for idx in da_khoa_tam:
            hop_le_tinh[idx] = True
        return False

    if _quay_lui(0):
        return [ds[i] for i in ket_qua_idx]
    return None


def phan_bo_diem(so_cau: int, tong_diem: float = TONG_DIEM_MAC_DINH) -> list[float]:
    """Chia điểm đều theo thang tong_diem (2 chữ số thập phân, tổng bằng đúng tong_diem)."""
    if so_cau < 1:
        return []
    tong_phan_tram = round(tong_diem * 100)
    co_ban, phan_du = divmod(tong_phan_tram, so_cau)
    ket_qua = [co_ban] * (so_cau - phan_du) + [co_ban + 1] * phan_du
    return [round(x / 100.0, 2) for x in ket_qua]


def _chuyen_sang_cau_trong_de(
    cac_cau_chon: list[dict[str, Any]],
    ma_mon_hoc: str,
    tong_diem: float,
) -> list[CauHoiTrongDe]:
    """Sắp xếp đề gốc (MCQ trước, ESSAY sau; tăng dần Bloom & Chương) và gán điểm."""
    da_xep = sorted(
        cac_cau_chon,
        key=lambda c: (
            0 if chuan_hoa_loai_cau(c.get("loai_cau")) == "MCQ" else 1,
            int(c["ma_muc_do"]),
            int(c.get("thu_tu_chuong") or c["ma_chuong"]),
            int(c["ma_cau_hoi"]),
        ),
    )
    cac_diem = phan_bo_diem(len(da_xep), tong_diem)
    ket_qua: list[CauHoiTrongDe] = []

    for stt, (cau, diem) in enumerate(zip(da_xep, cac_diem), start=1):
        dap_an_dict = cau.get("dap_an") if isinstance(cau.get("dap_an"), dict) else {}
        loai = chuan_hoa_loai_cau(cau.get("loai_cau") or dap_an_dict.get("loai_cau"))
        lc_tho = dap_an_dict.get("lua_chon") if isinstance(dap_an_dict.get("lua_chon"), dict) else {}
        lua_chon = {k: str(lc_tho.get(k) or "").strip() for k in CAC_LUA_CHON} if loai == "MCQ" else {}
        dap_an_dung = str(dap_an_dict.get("dap_an_dung") or "").strip()

        ket_qua.append(
            CauHoiTrongDe(
                thu_tu=stt,
                ma_cau_hoi=int(cau["ma_cau_hoi"]),
                ma_hien_thi=_tao_ma_hien_thi(cau, ma_mon_hoc),
                ma_chuong=int(cau["ma_chuong"]),
                thu_tu_chuong=int(cau.get("thu_tu_chuong") or cau["ma_chuong"]),
                ten_chuong=str(cau.get("ten_chuong") or ""),
                ma_muc_do=int(cau["ma_muc_do"]),
                ten_muc_do=str(
                    cau.get("ten_muc_do") or _TEN_BLOOM_MAC_DINH.get(int(cau["ma_muc_do"]), "")
                ),
                clo=chuan_hoa_clo(cau.get("clo") or dap_an_dict.get("clo") or ""),
                loai_cau=loai,
                noi_dung=str(cau["noi_dung"]),
                lua_chon=lua_chon,
                dap_an_dung=dap_an_dung,
                diem=diem,
            )
        )
    return ket_qua


def _co_the_dao_lua_chon(lua_chon: dict[str, str]) -> bool:
    """Không đảo A/B/C/D nếu có phương án tham chiếu vị trí kiểu 'Tất cả các phương án trên', 'Cả A và B'."""
    for noi_dung in lua_chon.values():
        if _MAU_CO_DINH_LUA_CHON.search(bo_dau_thuong(noi_dung)):
            return False
    return True


def sinh_cac_ma_de(
    de_goc: list[CauHoiTrongDe],
    *,
    so_ma_de: int = 1,
    khoa_ngau_nhien: int | str = 2026,
    ma_de_bat_dau: int = 101,
) -> list[MaDeThi]:
    """Tạo các mã đề đảo xác định theo khoa_ngau_nhien (giữ MCQ trước, ESSAY sau; cập nhật lại đáp án)."""
    ket_qua: list[MaDeThi] = []
    mcq_goc = [c for c in de_goc if c.loai_cau == "MCQ"]
    essay_goc = [c for c in de_goc if c.loai_cau != "MCQ"]

    for i in range(so_ma_de):
        ma_so = str(ma_de_bat_dau + i)
        bam = hashlib.sha256(f"{khoa_ngau_nhien}:{ma_so}".encode("utf-8")).hexdigest()[:8]
        rng = random.Random(int(bam, 16))

        mcq_dao = list(mcq_goc)
        essay_dao = list(essay_goc)
        rng.shuffle(mcq_dao)
        rng.shuffle(essay_dao)

        cac_cau_moi: list[CauHoiTrongDe] = []
        bang_dap_an: dict[int, str] = {}

        for stt, cau in enumerate(mcq_dao + essay_dao, start=1):
            lc_moi = dict(cau.lua_chon)
            da_moi = cau.dap_an_dung

            if (
                cau.loai_cau == "MCQ"
                and all(lc_moi.get(k) for k in CAC_LUA_CHON)
                and _co_the_dao_lua_chon(lc_moi)
            ):
                thu_tu_goc = list(CAC_LUA_CHON)
                rng.shuffle(thu_tu_goc)
                lc_moi = {
                    nhan_moi: cau.lua_chon[nhan_cu]
                    for nhan_moi, nhan_cu in zip(CAC_LUA_CHON, thu_tu_goc)
                }
                if cau.dap_an_dung in thu_tu_goc:
                    da_moi = CAC_LUA_CHON[thu_tu_goc.index(cau.dap_an_dung)]

            cac_cau_moi.append(
                CauHoiTrongDe(
                    thu_tu=stt,
                    ma_cau_hoi=cau.ma_cau_hoi,
                    ma_hien_thi=cau.ma_hien_thi,
                    ma_chuong=cau.ma_chuong,
                    thu_tu_chuong=cau.thu_tu_chuong,
                    ten_chuong=cau.ten_chuong,
                    ma_muc_do=cau.ma_muc_do,
                    ten_muc_do=cau.ten_muc_do,
                    clo=cau.clo,
                    loai_cau=cau.loai_cau,
                    noi_dung=cau.noi_dung,
                    lua_chon=lc_moi,
                    dap_an_dung=da_moi,
                    diem=cau.diem,
                )
            )
            bang_dap_an[stt] = da_moi

        ket_qua.append(MaDeThi(ma_de=ma_so, cac_cau=cac_cau_moi, bang_dap_an=bang_dap_an))
    return ket_qua


def _tong_hop_thong_ke(de_goc: list[CauHoiTrongDe]) -> dict[str, Any]:
    return {
        "bloom": dict(sorted(Counter(c.ma_muc_do for c in de_goc).items())),
        "chuong": dict(sorted(Counter(c.ten_chuong or str(c.ma_chuong) for c in de_goc).items())),
        "clo": dict(sorted(Counter(c.clo or "CHUA_GAN_CLO" for c in de_goc).items())),
        "loai_cau": dict(sorted(Counter(c.loai_cau for c in de_goc).items())),
    }


def sinh_de_tu_dong(
    ma_tran_tho: MaTranDeThi,
    *,
    phu_thuoc: PhuThuocSinhDe | None = None,
) -> KetQuaSinhDe:
    """Điều phối toàn bộ Giai đoạn 1 (Xem trước): Pre-check -> Xung đột -> Giải chọn -> Đảo mã đề."""
    ma_tran = kiem_tra_ma_tran(ma_tran_tho)
    seed_chay = (
        ma_tran.seed
        if ma_tran.seed is not None
        else random.SystemRandom().randint(1, 999_999_999)
    )
    pt = phu_thuoc or tao_phu_thuoc_that()

    ung_vien = pt.lay_ung_vien(
        ma_tran.ma_mon_hoc,
        loai_cau=ma_tran.loai_cau,
        exclude_last_n_exams=ma_tran.loai_tru_n_de_gan_nhat,
    )

    loi_kha_thi = kiem_tra_kha_thi(ung_vien, ma_tran)
    if loi_kha_thi:
        return KetQuaSinhDe(
            kha_thi=False,
            ma_mon_hoc=ma_tran.ma_mon_hoc,
            tieu_de=ma_tran.tieu_de,
            thoi_gian_lam_bai=ma_tran.thoi_gian_lam_bai,
            tong_so_cau=ma_tran.tong_so_cau,
            tong_diem=ma_tran.tong_diem,
            seed=seed_chay,
            nguong_tuong_dong_toi_da=ma_tran.nguong_tuong_dong_toi_da,
            so_ung_vien_hop_le=len(ung_vien),
            so_cap_xung_dot=0,
            loi_kha_thi=loi_kha_thi,
        )

    cac_id = [int(u["ma_cau_hoi"]) for u in ung_vien]
    cac_cap_xung_dot = (
        pt.lay_cap_xung_dot(cac_id, ma_tran.nguong_tuong_dong_toi_da)
        if len(cac_id) >= 2
        else []
    )
    do_thi_xung_dot = _xay_do_thi_xung_dot(cac_cap_xung_dot)

    cac_cau_chon = _giai_chon_cau(ung_vien, do_thi_xung_dot, ma_tran, seed_chay)
    if cac_cau_chon is None:
        return KetQuaSinhDe(
            kha_thi=False,
            ma_mon_hoc=ma_tran.ma_mon_hoc,
            tieu_de=ma_tran.tieu_de,
            thoi_gian_lam_bai=ma_tran.thoi_gian_lam_bai,
            tong_so_cau=ma_tran.tong_so_cau,
            tong_diem=ma_tran.tong_diem,
            seed=seed_chay,
            nguong_tuong_dong_toi_da=ma_tran.nguong_tuong_dong_toi_da,
            so_ung_vien_hop_le=len(ung_vien),
            so_cap_xung_dot=len(cac_cap_xung_dot),
            loi_kha_thi=[
                "Không tìm được tổ hợp câu hỏi thỏa đồng thời ma trận và ràng buộc tránh trùng ý "
                f"(có {len(cac_cap_xung_dot)} cặp vượt ngưỡng {ma_tran.nguong_tuong_dong_toi_da:.2f}). "
                "Hãy thử nới ngưỡng tương đồng, giảm số đề loại trừ hoặc nới khoảng Chương/CLO."
            ],
        )

    de_goc = _chuyen_sang_cau_trong_de(cac_cau_chon, ma_tran.ma_mon_hoc, ma_tran.tong_diem)
    cac_ma_de = sinh_cac_ma_de(de_goc, so_ma_de=ma_tran.so_ma_de, khoa_ngau_nhien=seed_chay)

    cap_giong_nhat: dict[str, Any] | None = None
    diem_max: float | None = None
    if pt.lay_cap_giong_nhat is not None and len(de_goc) >= 2:
        cap_giong_nhat = pt.lay_cap_giong_nhat([c.ma_cau_hoi for c in de_goc])
        if cap_giong_nhat is not None:
            diem_max = round(float(cap_giong_nhat["diem_tuong_dong"]), 4)

    logger.info(
        "sinh_de_tu_dong: mon=%s, tong=%d, uv=%d, xung_dot=%d, ma_de=%d, seed=%d",
        ma_tran.ma_mon_hoc,
        len(de_goc),
        len(ung_vien),
        len(cac_cap_xung_dot),
        len(cac_ma_de),
        seed_chay,
    )
    return KetQuaSinhDe(
        kha_thi=True,
        ma_mon_hoc=ma_tran.ma_mon_hoc,
        tieu_de=ma_tran.tieu_de,
        thoi_gian_lam_bai=ma_tran.thoi_gian_lam_bai,
        tong_so_cau=len(de_goc),
        tong_diem=ma_tran.tong_diem,
        seed=seed_chay,
        nguong_tuong_dong_toi_da=ma_tran.nguong_tuong_dong_toi_da,
        so_ung_vien_hop_le=len(ung_vien),
        so_cap_xung_dot=len(cac_cap_xung_dot),
        diem_tuong_dong_cao_nhat_trong_de=diem_max,
        cap_giong_nhat_trong_de=cap_giong_nhat,
        de_goc=de_goc,
        cac_ma_de=cac_ma_de,
        thong_ke=_tong_hop_thong_ke(de_goc),
    )