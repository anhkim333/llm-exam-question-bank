from __future__ import annotations

import random
import time
from collections import Counter, defaultdict
from collections.abc import Mapping
from typing import Any

from core.exam_generation.models import (
    SO_BUOC_DUYET_TOI_DA,
    TEN_BLOOM_MAC_DINH,
    THOI_GIAN_GIAI_TOI_DA_GIAY,
    MaTranDeThi,
    trich_clo,
    trich_loai_cau,
)


def _kiem_tra_khoang(
    gia_tri_ung_vien: list[Any],
    rang_buoc: Mapping[Any, tuple[int, int]],
    tong_so_cau: int,
    *,
    nhan_chieu: str,
    ten_hien_thi: Mapping[Any, str] | None = None,
) -> list[str]:
    if not rang_buoc:
        return []
    loi: list[str] = []
    dem = Counter(gia_tri_ung_vien)
    for khoa, (lo, _) in sorted(rang_buoc.items()):
        co = dem.get(khoa, 0)
        if co < lo:
            ten = ten_hien_thi.get(khoa, str(khoa)) if ten_hien_thi else str(khoa)
            loi.append(f"{ten}: cần tối thiểu {lo} câu, chỉ có {co} câu hợp lệ.")

    ngoai = sum(1 for v in gia_tri_ung_vien if v not in rang_buoc)
    tran = ngoai + sum(min(dem.get(k, 0), hi) for k, (_, hi) in rang_buoc.items())
    if tran < tong_so_cau:
        loi.append(
            f"Giới hạn tối đa theo {nhan_chieu} chỉ cho phép chọn tối đa {tran} câu "
            f"(nhỏ hơn tổng {tong_so_cau} câu)."
        )
    return loi


def kiem_tra_kha_thi(
    ung_vien: list[dict[str, Any]],
    ma_tran: MaTranDeThi,
) -> list[str]:
    """Kiểm tra tính khả thi sớm theo Tổng câu, Bloom, Chương, CLO và Loại câu."""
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
                f"Mức Bloom {muc} ({TEN_BLOOM_MAC_DINH.get(muc, '')}): "
                f"cần {can} câu, chỉ có {co} câu hợp lệ."
            )

    ten_chuong_map = {
        int(u["ma_chuong"]): str(u.get("ten_chuong") or f"Mã chương {u['ma_chuong']}")
        for u in ung_vien
    }
    loi.extend(
        _kiem_tra_khoang(
            [int(u["ma_chuong"]) for u in ung_vien],
            ma_tran.rang_buoc_chuong,
            ma_tran.tong_so_cau,
            nhan_chieu="chương",
            ten_hien_thi=ten_chuong_map,
        )
    )
    loi.extend(
        _kiem_tra_khoang(
            [trich_clo(u) for u in ung_vien],
            ma_tran.rang_buoc_clo,
            ma_tran.tong_so_cau,
            nhan_chieu="CLO",
        )
    )

    dem_loai = Counter(trich_loai_cau(u) for u in ung_vien)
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


def _chon_nhom_chat_nhat(
    kha_dung: list[int],
    yeu_cau: list[tuple[list[Any], Any, int]],
) -> tuple[bool, list[int] | None]:
    nhom_chat_nhat: list[int] | None = None
    for mang_thuoc_tinh, gia_tri, can in yeu_cau:
        if can <= 0:
            continue
        ds_nhom = [i for i in kha_dung if mang_thuoc_tinh[i] == gia_tri]
        if len(ds_nhom) < can:
            return False, None
        if nhom_chat_nhat is None or len(ds_nhom) < len(nhom_chat_nhat):
            nhom_chat_nhat = ds_nhom
    return True, nhom_chat_nhat


def _tran_suc_chua_con_lai(
    kha_dung: list[int],
    mang_thuoc_tinh: list[Any],
    dem_hien_tai: Mapping[Any, int],
    rang_buoc: Mapping[Any, tuple[int, int]],
) -> int:
    """Tính số câu tối đa còn chọn được từ kha_dung (gồm cả phần ngoài rang_buoc)."""
    dem_kd = Counter(mang_thuoc_tinh[i] for i in kha_dung)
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
) -> list[dict[str, Any]] | None:
    """Giải chọn đúng tong_so_cau câu thỏa ma trận & tránh xung đột (Backtracking + MRV)."""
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
    clo_cua = [trich_clo(u) for u in ds]
    loai_cua = [trich_loai_cau(u) for u in ds]

    co_bloom = bool(ma_tran.phan_bo_bloom)
    co_loai = bool(ma_tran.so_cau_loai)

    hop_le_tinh = [
        not (
            (co_bloom and bloom_cua[i] not in ma_tran.phan_bo_bloom)
            or (co_loai and loai_cua[i] not in ma_tran.so_cau_loai)
            or (
                chuong_cua[i] in ma_tran.rang_buoc_chuong
                and ma_tran.rang_buoc_chuong[chuong_cua[i]][1] == 0
            )
            or (
                clo_cua[i] in ma_tran.rang_buoc_clo
                and ma_tran.rang_buoc_clo[clo_cua[i]][1] == 0
            )
        )
        for i in range(so_uv)
    ]

    con_bloom = dict(ma_tran.phan_bo_bloom)
    con_loai = dict(ma_tran.so_cau_loai)
    dem_chuong: dict[int, int] = defaultdict(int)
    dem_clo: dict[str, int] = defaultdict(int)

    da_chon_co = [False] * so_uv
    bi_xung_dot = [0] * so_uv
    ket_qua_idx: list[int] = []
    so_buoc = 0
    han_gio = (
        time.monotonic() + max(0.0, float(timeout_giay))
        if timeout_giay is not None
        else None
    )
    het_ngan_sach = False

    def _co_the_chon(i: int) -> bool:
        if not hop_le_tinh[i] or da_chon_co[i] or bi_xung_dot[i] > 0:
            return False
        if co_bloom and con_bloom.get(bloom_cua[i], 0) <= 0:
            return False
        if co_loai and con_loai.get(loai_cua[i], 0) <= 0:
            return False
        ch = chuong_cua[i]
        if (
            ch in ma_tran.rang_buoc_chuong
            and dem_chuong[ch] >= ma_tran.rang_buoc_chuong[ch][1]
        ):
            return False
        cl = clo_cua[i]
        return not (
            cl in ma_tran.rang_buoc_clo
            and dem_clo[cl] >= ma_tran.rang_buoc_clo[cl][1]
        )

    def _cap_nhat_trang_thai(idx: int, delta: int) -> None:
        da_chon_co[idx] = delta > 0
        for ke in ke_xung_dot[idx]:
            bi_xung_dot[ke] += delta
        if co_bloom:
            con_bloom[bloom_cua[idx]] -= delta
        if co_loai:
            con_loai[loai_cua[idx]] -= delta
        dem_chuong[chuong_cua[idx]] += delta
        dem_clo[clo_cua[idx]] += delta

    def _quay_lui(so_da_chon: int) -> bool:
        nonlocal so_buoc, het_ngan_sach
        con_lai = tong_can - so_da_chon
        thieu_ch = sum(
            max(0, lo - dem_chuong[c]) for c, (lo, _) in ma_tran.rang_buoc_chuong.items()
        )
        thieu_cl = sum(
            max(0, lo - dem_clo[c]) for c, (lo, _) in ma_tran.rang_buoc_clo.items()
        )
        if thieu_ch > con_lai or thieu_cl > con_lai:
            return False
        if so_da_chon == tong_can:
            return True

        so_buoc += 1
        if so_buoc > max_buoc or (han_gio is not None and time.monotonic() >= han_gio):
            het_ngan_sach = True
            return False

        kha_dung = [i for i in range(so_uv) if _co_the_chon(i)]
        if len(kha_dung) < con_lai:
            return False
        if (
            ma_tran.rang_buoc_chuong
            and _tran_suc_chua_con_lai(
                kha_dung, chuong_cua, dem_chuong, ma_tran.rang_buoc_chuong
            )
            < con_lai
        ):
            return False
        if (
            ma_tran.rang_buoc_clo
            and _tran_suc_chua_con_lai(
                kha_dung, clo_cua, dem_clo, ma_tran.rang_buoc_clo
            )
            < con_lai
        ):
            return False

        yeu_cau: list[tuple[list[Any], Any, int]] = []
        if co_bloom:
            yeu_cau.extend((bloom_cua, muc, can) for muc, can in con_bloom.items())
        if co_loai:
            yeu_cau.extend((loai_cua, loai, can) for loai, can in con_loai.items())
        yeu_cau.extend(
            (chuong_cua, ma_ch, lo - dem_chuong[ma_ch])
            for ma_ch, (lo, _) in ma_tran.rang_buoc_chuong.items()
        )
        yeu_cau.extend(
            (clo_cua, nhan_cl, lo - dem_clo[nhan_cl])
            for nhan_cl, (lo, _) in ma_tran.rang_buoc_clo.items()
        )

        hop_le_mrv, nhom_chat_nhat = _chon_nhom_chat_nhat(kha_dung, yeu_cau)
        if not hop_le_mrv:
            return False

        ung_vien_buoc = nhom_chat_nhat if nhom_chat_nhat is not None else kha_dung
        da_khoa_tam: list[int] = []

        for idx in ung_vien_buoc:
            _cap_nhat_trang_thai(idx, 1)
            ket_qua_idx.append(idx)

            if _quay_lui(so_da_chon + 1):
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

    return [ds[i] for i in ket_qua_idx] if _quay_lui(0) else None