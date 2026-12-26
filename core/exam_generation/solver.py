from __future__ import annotations

import random
import time
from collections import Counter, defaultdict
from collections.abc import Callable, Mapping
from typing import Any

from core.exam_generation.models import (
    SO_BUOC_DUYET_TOI_DA,
    TEN_BLOOM_MAC_DINH,
    THOI_GIAN_GIAI_TOI_DA_GIAY,
    ExamUnit,
    MaTranDeThi,
    gom_thanh_khoi,
)


def _co_the_cong_tong_y(cac_so_y: list[int], muc_tieu: int) -> bool:
    """Kiểm tra nhanh (subset-sum DP) xem có tổ hợp khối nào cộng đúng bằng muc_tieu ý không."""
    if muc_tieu == 0:
        return True
    if not cac_so_y or sum(cac_so_y) < muc_tieu:
        return False
    dat_duoc = 1  # bitmask: bit s = 1 nghĩa là tạo được tổng s
    mat_na = (1 << (muc_tieu + 1)) - 1
    for so_y in cac_so_y:
        if 0 < so_y <= muc_tieu:
            dat_duoc = (dat_duoc | (dat_duoc << so_y)) & mat_na
            if (dat_duoc >> muc_tieu) & 1:
                return True
    return bool((dat_duoc >> muc_tieu) & 1)


def _kiem_tra_khoang_dem(
    dem: Mapping[Any, int],
    rang_buoc: Mapping[Any, tuple[int, int]],
    tong_so_cau: int,
    *,
    nhan_chieu: str,
    ten_hien_thi: Mapping[Any, str] | None = None,
) -> list[str]:
    if not rang_buoc:
        return []
    loi: list[str] = []
    for khoa, (lo, _) in sorted(rang_buoc.items()):
        co = dem.get(khoa, 0)
        if co < lo:
            ten = ten_hien_thi.get(khoa, str(khoa)) if ten_hien_thi else str(khoa)
            loi.append(f"{ten}: cần tối thiểu {lo} câu, chỉ có {co} câu hợp lệ.")

    ngoai = sum(sl for k, sl in dem.items() if k not in rang_buoc)
    tran = ngoai + sum(min(dem.get(k, 0), hi) for k, (_, hi) in rang_buoc.items())
    if tran < tong_so_cau:
        loi.append(
            f"Giới hạn tối đa theo {nhan_chieu} chỉ cho phép chọn tối đa {tran} câu "
            f"(nhỏ hơn tổng {tong_so_cau} câu)."
        )
    return loi


def khoi_hop_le_tinh(khoi: ExamUnit, ma_tran: MaTranDeThi) -> bool:
    """Kiểm tra 1 khối ExamUnit có vi phạm tĩnh ma trận hay không (toàn bộ ý con phải hợp lệ)."""
    if khoi.so_y <= 0 or khoi.so_y > ma_tran.tong_so_cau:
        return False
    if ma_tran.loai_cau and any(loai != ma_tran.loai_cau for loai in khoi.dem_loai):
        return False
    if ma_tran.phan_bo_bloom:
        for muc, sl in khoi.dem_bloom.items():
            if sl > ma_tran.phan_bo_bloom.get(muc, 0):
                return False
    if ma_tran.so_cau_loai:
        for loai, sl in khoi.dem_loai.items():
            if sl > ma_tran.so_cau_loai.get(loai, 0):
                return False
    for ma_ch, sl in khoi.dem_chuong.items():
        if ma_ch in ma_tran.rang_buoc_chuong and sl > ma_tran.rang_buoc_chuong[ma_ch][1]:
            return False
    for clo, sl in khoi.dem_clo.items():
        if clo in ma_tran.rang_buoc_clo and sl > ma_tran.rang_buoc_clo[clo][1]:
            return False
    return True


def kiem_tra_kha_thi(
    ung_vien: list[dict[str, Any]],
    ma_tran: MaTranDeThi,
) -> list[str]:
    """Kiểm tra tính khả thi sớm theo đơn vị ý con trên các khối ExamUnit hợp lệ."""
    cac_khoi = [k for k in gom_thanh_khoi(ung_vien) if khoi_hop_le_tinh(k, ma_tran)]
    tong_y_co = sum(k.so_y for k in cac_khoi)

    loi: list[str] = []
    if tong_y_co < ma_tran.tong_so_cau:
        loi.append(
            f"Tổng số câu khả dụng không đủ: cần {ma_tran.tong_so_cau} câu, "
            f"chỉ có {tong_y_co} câu hợp lệ."
        )
    elif not _co_the_cong_tong_y([k.so_y for k in cac_khoi], ma_tran.tong_so_cau):
        loi.append(
            f"Không có tổ hợp khối câu hỏi nào cộng đúng bằng {ma_tran.tong_so_cau} câu/ý."
        )

    dem_bloom: Counter[int] = Counter()
    dem_chuong: Counter[int] = Counter()
    dem_clo: Counter[str] = Counter()
    dem_loai: Counter[str] = Counter()
    ten_chuong_map: dict[int, str] = {}
    for k in cac_khoi:
        dem_bloom.update(k.dem_bloom)
        dem_chuong.update(k.dem_chuong)
        dem_clo.update(k.dem_clo)
        dem_loai.update(k.dem_loai)
        for u in k.cac_cau:
            ma_ch = int(u["ma_chuong"])
            if ma_ch not in ten_chuong_map:
                ten_chuong_map[ma_ch] = str(u.get("ten_chuong") or f"Mã chương {ma_ch}")

    for muc, can in sorted(ma_tran.phan_bo_bloom.items()):
        co = dem_bloom.get(muc, 0)
        if co < can:
            loi.append(
                f"Mức Bloom {muc} ({TEN_BLOOM_MAC_DINH.get(muc, '')}): "
                f"cần {can} câu, chỉ có {co} câu hợp lệ."
            )

    loi.extend(
        _kiem_tra_khoang_dem(
            dem_chuong,
            ma_tran.rang_buoc_chuong,
            ma_tran.tong_so_cau,
            nhan_chieu="chương",
            ten_hien_thi=ten_chuong_map,
        )
    )
    loi.extend(
        _kiem_tra_khoang_dem(
            dem_clo,
            ma_tran.rang_buoc_clo,
            ma_tran.tong_so_cau,
            nhan_chieu="CLO",
        )
    )

    for loai, can in sorted(ma_tran.so_cau_loai.items()):
        co = dem_loai.get(loai, 0)
        if co < can:
            loi.append(f"Loại câu {loai}: cần {can} câu, chỉ có {co} câu hợp lệ.")

    return loi


def xay_do_thi_xung_dot(
    cac_cap: list[tuple[int, int, float]],
) -> dict[int, set[int]]:
    ke: dict[int, set[int]] = defaultdict(set)
    for ma_a, ma_b, _ in cac_cap:
        a, b = int(ma_a), int(ma_b)
        if a != b:
            ke[a].add(b)
            ke[b].add(a)
    return ke


def _chiu_xung_dot_len_khoi(
    cac_khoi: list[ExamUnit],
    xung_dot_theo_id: dict[int, set[int]],
) -> dict[str, set[str]]:
    """Chiếu đồ thị xung đột mức câu hỏi sang đồ thị xung đột cấp Khối (bỏ cặp nội bộ cùng khối)."""
    id_sang_unit: dict[int, str] = {
        int(c["ma_cau_hoi"]): k.unit_id for k in cac_khoi for c in k.cac_cau
    }
    ke_khoi: dict[str, set[str]] = defaultdict(set)
    for ma_a, ds_b in xung_dot_theo_id.items():
        ua = id_sang_unit.get(int(ma_a))
        if ua is None:
            continue
        for ma_b in ds_b:
            ub = id_sang_unit.get(int(ma_b))
            if ub is not None and ua != ub:
                ke_khoi[ua].add(ub)
                ke_khoi[ub].add(ua)
    return ke_khoi


def _chon_nhom_chat_nhat_khoi(
    kha_dung: list[int],
    ds: list[ExamUnit],
    yeu_cau: list[tuple[Callable[[ExamUnit], Mapping[Any, int]], Any, int]],
) -> tuple[bool, list[int] | None]:
    nhom_chat_nhat: list[int] | None = None
    for lay_dem, gia_tri, can in yeu_cau:
        if can <= 0:
            continue
        ds_nhom: list[int] = []
        tong_cung = 0
        for i in kha_dung:
            dong_gop = lay_dem(ds[i]).get(gia_tri, 0)
            if dong_gop > 0:
                ds_nhom.append(i)
                tong_cung += dong_gop
        if tong_cung < can:
            return False, None
        if nhom_chat_nhat is None or len(ds_nhom) < len(nhom_chat_nhat):
            nhom_chat_nhat = ds_nhom
    return True, nhom_chat_nhat


def _tran_suc_chua_khoi(
    kha_dung: list[int],
    ds: list[ExamUnit],
    lay_dem: Callable[[ExamUnit], Mapping[Any, int]],
    dem_hien_tai: Mapping[Any, int],
    rang_buoc: Mapping[Any, tuple[int, int]],
) -> int:
    """Tính số ý tối đa còn chọn được từ các khối khả dụng (tính cả phần ngoài rang_buoc)."""
    dem_kd: Counter[Any] = Counter()
    for i in kha_dung:
        dem_kd.update(lay_dem(ds[i]))
    ngoai = sum(sl for khoa, sl in dem_kd.items() if khoa not in rang_buoc)
    trong = sum(
        min(dem_kd.get(khoa, 0), max(0, hi - dem_hien_tai.get(khoa, 0)))
        for khoa, (_, hi) in rang_buoc.items()
    )
    return ngoai + trong


def giai_chon_cau(
    ung_vien: list[dict[str, Any]],
    xung_dot_theo_id: dict[int, set[int]],
    ma_tran: MaTranDeThi,
    seed: int,
    max_buoc: int = SO_BUOC_DUYET_TOI_DA,
    timeout_giay: float | None = THOI_GIAN_GIAI_TOI_DA_GIAY,
    *,
    trang_thai_dung: dict[str, bool] | None = None,
) -> list[dict[str, Any]] | None:
    """Giải chọn tổ hợp khối ExamUnit cộng đúng tong_so_cau ý, thỏa ma trận & tránh xung đột khối."""
    cac_khoi = gom_thanh_khoi(ung_vien)
    ke_khoi_map = _chiu_xung_dot_len_khoi(cac_khoi, xung_dot_theo_id)

    rng = random.Random(seed)
    so_khoi = len(cac_khoi)
    tong_can = ma_tran.tong_so_cau

    nhieu = {i: rng.random() for i in range(so_khoi)}
    thu_tu_uu_tien = sorted(
        range(so_khoi),
        key=lambda i: (
            cac_khoi[i].so_lan_da_dung_max,
            len(ke_khoi_map.get(cac_khoi[i].unit_id, ())),
            nhieu[i],
        ),
    )
    ds = [cac_khoi[i] for i in thu_tu_uu_tien]

    uid_sang_idx = {u.unit_id: idx for idx, u in enumerate(ds)}
    ke_xung_dot: list[list[int]] = [
        [
            uid_sang_idx[nid]
            for nid in ke_khoi_map.get(u.unit_id, ())
            if nid in uid_sang_idx
        ]
        for u in ds
    ]

    co_bloom = bool(ma_tran.phan_bo_bloom)
    co_loai = bool(ma_tran.so_cau_loai)
    hop_le_tinh = [khoi_hop_le_tinh(u, ma_tran) for u in ds]

    con_bloom = dict(ma_tran.phan_bo_bloom)
    con_loai = dict(ma_tran.so_cau_loai)
    dem_chuong: dict[int, int] = defaultdict(int)
    dem_clo: dict[str, int] = defaultdict(int)

    da_chon_co = [False] * so_khoi
    bi_xung_dot = [0] * so_khoi
    ket_qua_idx: list[int] = []
    so_buoc = 0
    han_gio = (
        time.monotonic() + max(0.0, float(timeout_giay))
        if timeout_giay is not None
        else None
    )
    het_ngan_sach = False

    def _lay_bloom(u: ExamUnit) -> Mapping[int, int]:
        return u.dem_bloom

    def _lay_loai(u: ExamUnit) -> Mapping[str, int]:
        return u.dem_loai

    def _lay_chuong(u: ExamUnit) -> Mapping[int, int]:
        return u.dem_chuong

    def _lay_clo(u: ExamUnit) -> Mapping[str, int]:
        return u.dem_clo

    def _co_the_chon(i: int, con_lai: int) -> bool:
        if not hop_le_tinh[i] or da_chon_co[i] or bi_xung_dot[i] > 0:
            return False
        u = ds[i]
        if u.so_y > con_lai:
            return False
        if co_bloom:
            for muc, sl in u.dem_bloom.items():
                if con_bloom.get(muc, 0) < sl:
                    return False
        if co_loai:
            for loai, sl in u.dem_loai.items():
                if con_loai.get(loai, 0) < sl:
                    return False
        for ch, sl in u.dem_chuong.items():
            if (
                ch in ma_tran.rang_buoc_chuong
                and dem_chuong[ch] + sl > ma_tran.rang_buoc_chuong[ch][1]
            ):
                return False
        for cl, sl in u.dem_clo.items():
            if (
                cl in ma_tran.rang_buoc_clo
                and dem_clo[cl] + sl > ma_tran.rang_buoc_clo[cl][1]
            ):
                return False
        return True

    def _cap_nhat_trang_thai(idx: int, delta: int) -> None:
        da_chon_co[idx] = delta > 0
        for ke in ke_xung_dot[idx]:
            bi_xung_dot[ke] += delta
        u = ds[idx]
        if co_bloom:
            for muc, sl in u.dem_bloom.items():
                con_bloom[muc] -= delta * sl
        if co_loai:
            for loai, sl in u.dem_loai.items():
                con_loai[loai] -= delta * sl
        for ch, sl in u.dem_chuong.items():
            dem_chuong[ch] += delta * sl
        for cl, sl in u.dem_clo.items():
            dem_clo[cl] += delta * sl

    def _quay_lui(so_y_da_chon: int) -> bool:
        nonlocal so_buoc, het_ngan_sach
        con_lai = tong_can - so_y_da_chon
        thieu_ch = sum(
            max(0, lo - dem_chuong[c]) for c, (lo, _) in ma_tran.rang_buoc_chuong.items()
        )
        thieu_cl = sum(
            max(0, lo - dem_clo[c]) for c, (lo, _) in ma_tran.rang_buoc_clo.items()
        )
        if thieu_ch > con_lai or thieu_cl > con_lai:
            return False
        if con_lai == 0:
            return True

        so_buoc += 1
        if so_buoc > max_buoc or (han_gio is not None and time.monotonic() >= han_gio):
            het_ngan_sach = True
            return False

        kha_dung = [i for i in range(so_khoi) if _co_the_chon(i, con_lai)]
        if sum(ds[i].so_y for i in kha_dung) < con_lai:
            return False
        if (
            ma_tran.rang_buoc_chuong
            and _tran_suc_chua_khoi(
                kha_dung, ds, _lay_chuong, dem_chuong, ma_tran.rang_buoc_chuong
            )
            < con_lai
        ):
            return False
        if (
            ma_tran.rang_buoc_clo
            and _tran_suc_chua_khoi(
                kha_dung, ds, _lay_clo, dem_clo, ma_tran.rang_buoc_clo
            )
            < con_lai
        ):
            return False

        yeu_cau: list[tuple[Callable[[ExamUnit], Mapping[Any, int]], Any, int]] = []
        if co_bloom:
            yeu_cau.extend((_lay_bloom, muc, can) for muc, can in con_bloom.items())
        if co_loai:
            yeu_cau.extend((_lay_loai, loai, can) for loai, can in con_loai.items())
        yeu_cau.extend(
            (_lay_chuong, ma_ch, lo - dem_chuong[ma_ch])
            for ma_ch, (lo, _) in ma_tran.rang_buoc_chuong.items()
        )
        yeu_cau.extend(
            (_lay_clo, nhan_cl, lo - dem_clo[nhan_cl])
            for nhan_cl, (lo, _) in ma_tran.rang_buoc_clo.items()
        )

        hop_le_mrv, nhom_chat_nhat = _chon_nhom_chat_nhat_khoi(kha_dung, ds, yeu_cau)
        if not hop_le_mrv:
            return False

        ung_vien_buoc = nhom_chat_nhat if nhom_chat_nhat is not None else kha_dung
        da_khoa_tam: list[int] = []

        for idx in ung_vien_buoc:
            _cap_nhat_trang_thai(idx, 1)
            ket_qua_idx.append(idx)

            if _quay_lui(so_y_da_chon + ds[idx].so_y):
                return True

            ket_qua_idx.pop()
            _cap_nhat_trang_thai(idx, -1)
            hop_le_tinh[idx] = False
            da_khoa_tam.append(idx)
            if het_ngan_sach:
                break

        for idx in da_khoa_tam:
            hop_le_tinh[idx] = True
        return False

    thanh_cong = _quay_lui(0)
    if trang_thai_dung is not None:
        trang_thai_dung["het_ngan_sach"] = het_ngan_sach
    if not thanh_cong:
        return None
    return [c for i in ket_qua_idx for c in ds[i].cac_cau]