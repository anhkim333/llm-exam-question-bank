from __future__ import annotations

import hashlib
import math
import random
import re
from collections import Counter
from collections.abc import Sequence
from dataclasses import replace
from typing import Any

from core.clean import CAC_LUA_CHON, bo_dau_thuong, chuan_hoa_dap_an_mcq
from core.exam_generation.models import (
    TEN_BLOOM_MAC_DINH,
    TONG_DIEM_MAC_DINH,
    CauHoiTrongDe,
    MaDeThi,
    gom_thanh_khoi,
    tao_ma_hien_thi,
    trich_clo,
    trich_dap_an,
    trich_loai_cau,
)

SO_LAN_THU_DAO_TOI_DA = 20

_MAU_CO_DINH_LUA_CHON = re.compile(
    r"\b("
    r"tat ca(?: cac)? (?:phuong an|dap an|phat bieu|nhan dinh|menh de|cau|y|deu|tren|dung|sai)"
    r"|ca [a-d](?:,\s*[a-d])*\s+va\s+[a-d]"
    r"|[a-d]\s*(?:va|,)\s*[a-d]\s+deu\s+(?:dung|sai)"
    r"|ca (?:2|3|hai|ba) (?:phuong an|dap an|phat bieu|nhan dinh|menh de|cau|y)"
    r"|cac (?:phuong an|dap an|phat bieu|nhan dinh|menh de|cau|y) tren"
    r"|khong (?:co )?(?:phuong an|dap an|phat bieu|nhan dinh|menh de|cau|y) nao"
    r"|khong co (?:phuong an|dap an)"
    r"|(?:all|none) of the above"
    r"|both [a-d] and [a-d]"
    r")\b",
    re.IGNORECASE,
)


def phan_bo_diem(so_cau: int, tong_diem: float = TONG_DIEM_MAC_DINH) -> list[float]:
    """Chia điểm đều theo thang tong_diem (2 chữ số thập phân, tổng bằng đúng tong_diem)."""
    if so_cau < 1:
        return []
    diem_tong = float(tong_diem)
    if not math.isfinite(diem_tong) or diem_tong <= 0:
        raise ValueError("tong_diem phải lớn hơn 0.")
    tong_phan_tram = round(diem_tong * 100)
    if tong_phan_tram < so_cau:
        raise ValueError(
            f"tong_diem ({diem_tong:g}) quá nhỏ cho {so_cau} câu "
            "(mỗi câu cần tối thiểu 0.01 điểm)."
        )
    co_ban, phan_du = divmod(tong_phan_tram, so_cau)
    ket_qua = [co_ban] * (so_cau - phan_du) + [co_ban + 1] * phan_du
    return [round(x / 100.0, 2) for x in ket_qua]


def phan_bo_diem_theo_trong_so(
    trong_so: Sequence[float],
    tong_diem: float = TONG_DIEM_MAC_DINH,
) -> list[float]:
    """Chia điểm theo trọng số từng câu/ý (largest-remainder, mỗi ý >= 0.01, tổng chính xác tong_diem)."""
    n = len(trong_so)
    if n < 1:
        return []
    diem_tong = float(tong_diem)
    if not math.isfinite(diem_tong) or diem_tong <= 0:
        raise ValueError("tong_diem phải lớn hơn 0.")
    tong_phan_tram = round(diem_tong * 100)
    if tong_phan_tram < n:
        raise ValueError(
            f"tong_diem ({diem_tong:g}) quá nhỏ cho {n} câu "
            "(mỗi câu cần tối thiểu 0.01 điểm)."
        )

    cac_ts: list[float] = []
    for w in trong_so:
        gt = float(w)
        if not math.isfinite(gt) or gt <= 0:
            raise ValueError(f"Trọng số điểm phải lớn hơn 0 (nhận {w!r}).")
        cac_ts.append(gt)

    tong_ts = sum(cac_ts)
    chinh_xac = [tong_phan_tram * (w / tong_ts) for w in cac_ts]
    nguyen = [math.floor(x) for x in chinh_xac]
    phan_le = [x - g for x, g in zip(chinh_xac, nguyen)]

    du = tong_phan_tram - sum(nguyen)
    if du > 0:
        thu_tu_bu = sorted(range(n), key=lambda i: (phan_le[i], cac_ts[i], -i), reverse=True)
        for i in thu_tu_bu[:du]:
            nguyen[i] += 1

    # Đảm bảo mỗi ý tối thiểu 0.01 điểm (1 cent)
    for i in range(n):
        if nguyen[i] < 1:
            nguon = max(range(n), key=lambda j: nguyen[j])
            nguyen[nguon] -= 1
            nguyen[i] += 1

    return [round(x / 100.0, 2) for x in nguyen]


def _trich_trong_so(cau: dict[str, Any]) -> float | None:
    raw = cau.get("trong_so")
    if raw is None:
        raw = trich_dap_an(cau).get("trong_so")
    if raw in (None, ""):
        return None
    try:
        gt = float(raw)
    except (TypeError, ValueError):
        return None
    return gt if math.isfinite(gt) and gt > 0 else None


def chuyen_sang_cau_trong_de(
    cac_cau_chon: list[dict[str, Any]],
    ma_mon_hoc: str,
    tong_diem: float,
) -> list[CauHoiTrongDe]:
    """Sắp xếp đề gốc theo Khối (MCQ trước, ESSAY sau; giữ liền khối Cha–Con) và gán điểm."""
    cac_khoi = gom_thanh_khoi(cac_cau_chon)
    khoi_da_xep = sorted(
        cac_khoi,
        key=lambda k: (
            0 if "MCQ" in k.dem_loai else 1,
            min(k.dem_bloom),
            min(int(c.get("thu_tu_chuong") or c["ma_chuong"]) for c in k.cac_cau),
            int(k.cac_cau[0]["ma_cau_hoi"]),
        ),
    )
    da_xep = [c for k in khoi_da_xep for c in k.cac_cau]

    ds_ts_raw = [_trich_trong_so(c) for c in da_xep]
    if any(w is not None for w in ds_ts_raw):
        cac_diem = phan_bo_diem_theo_trong_so(
            [w if w is not None else 1.0 for w in ds_ts_raw], tong_diem
        )
    else:
        cac_diem = phan_bo_diem(len(da_xep), tong_diem)

    ket_qua: list[CauHoiTrongDe] = []

    for stt, (cau, diem) in enumerate(zip(da_xep, cac_diem), start=1):
        dap_an_dict = trich_dap_an(cau)
        loai = trich_loai_cau(cau)
        lc_raw = dap_an_dict.get("lua_chon")
        lc_tho = lc_raw if isinstance(lc_raw, dict) else {}
        lua_chon = (
            {k: str(lc_tho.get(k) or "").strip() for k in CAC_LUA_CHON}
            if loai == "MCQ"
            else {}
        )
        dap_an_dung = str(dap_an_dict.get("dap_an_dung") or "").strip()
        if loai == "MCQ":
            dap_an_dung = dap_an_dung.upper()

        ma_cha_raw = cau.get("ma_cau_cha")
        thu_tu_y_raw = cau.get("thu_tu_y")
        loai_nhom = str(cau.get("loai_nhom") or "").strip().upper()
        if ma_cha_raw is not None and not loai_nhom:
            loai_nhom = "GROUP_MCQ" if loai == "MCQ" else "GROUP_ESSAY"

        ket_qua.append(
            CauHoiTrongDe(
                thu_tu=stt,
                ma_cau_hoi=int(cau["ma_cau_hoi"]),
                ma_hien_thi=tao_ma_hien_thi(cau, ma_mon_hoc),
                ma_chuong=int(cau["ma_chuong"]),
                thu_tu_chuong=int(cau.get("thu_tu_chuong") or cau["ma_chuong"]),
                ten_chuong=str(cau.get("ten_chuong") or ""),
                ma_muc_do=int(cau["ma_muc_do"]),
                ten_muc_do=str(
                    cau.get("ten_muc_do")
                    or TEN_BLOOM_MAC_DINH.get(int(cau["ma_muc_do"]), "")
                ),
                clo=trich_clo(cau),
                loai_cau=loai,
                noi_dung=str(cau["noi_dung"]),
                lua_chon=lua_chon,
                dap_an_dung=dap_an_dung,
                diem=diem,
                ma_cau_cha=int(ma_cha_raw) if ma_cha_raw is not None else None,
                thu_tu_y=int(thu_tu_y_raw) if thu_tu_y_raw is not None else None,
                noi_dung_cha=str(cau.get("noi_dung_cha") or ""),
                loai_nhom=loai_nhom,
                kieu_hien_thi=str(cau.get("kieu_hien_thi") or "").strip().lower(),
            )
        )
    return ket_qua


def co_the_dao_lua_chon(lua_chon: dict[str, str]) -> bool:
    """Không đảo A/B/C/D nếu có phương án tham chiếu vị trí kiểu 'Tất cả các phương án trên'."""
    return not any(
        _MAU_CO_DINH_LUA_CHON.search(bo_dau_thuong(noi_dung))
        for noi_dung in lua_chon.values()
    )


def _gom_khoi_cau_trong_de(ds: list[CauHoiTrongDe]) -> list[list[CauHoiTrongDe]]:
    """Gom danh sách CauHoiTrongDe thành các khối nguyên tử, giữ cố định thứ tự ý con."""
    nhom_map: dict[int, list[CauHoiTrongDe]] = {}
    thu_tu: list[tuple[bool, int | CauHoiTrongDe]] = []
    for cau in ds:
        if cau.ma_cau_cha is None:
            thu_tu.append((False, cau))
        else:
            cha_id = int(cau.ma_cau_cha)
            if cha_id not in nhom_map:
                nhom_map[cha_id] = []
                thu_tu.append((True, cha_id))
            nhom_map[cha_id].append(cau)

    cac_khoi: list[list[CauHoiTrongDe]] = []
    for la_nhom, muc in thu_tu:
        if la_nhom:
            assert isinstance(muc, int)
            cac_khoi.append(
                sorted(
                    nhom_map[muc],
                    key=lambda c: (
                        int(c.thu_tu_y or 0),
                        int(c.thu_tu),
                        int(c.ma_cau_hoi),
                    ),
                )
            )
        else:
            assert isinstance(muc, CauHoiTrongDe)
            cac_khoi.append([muc])
    return cac_khoi


def _tao_mot_bien_the(
    mcq_khoi_goc: list[list[CauHoiTrongDe]],
    essay_khoi_goc: list[list[CauHoiTrongDe]],
    rng: random.Random,
) -> tuple[list[CauHoiTrongDe], dict[int, str], tuple[Any, ...]]:
    mcq_dao = list(mcq_khoi_goc)
    essay_dao = list(essay_khoi_goc)
    rng.shuffle(mcq_dao)
    rng.shuffle(essay_dao)

    danh_sach_phang = [cau for khoi in (mcq_dao + essay_dao) for cau in khoi]
    cac_cau_moi: list[CauHoiTrongDe] = []
    bang_dap_an: dict[int, str] = {}
    chu_ky_lc: list[tuple[str, ...]] = []

    for stt, cau in enumerate(danh_sach_phang, start=1):
        lc_moi = dict(cau.lua_chon)
        da_goc = cau.dap_an_dung.strip()
        if cau.loai_cau == "MCQ":
            da_chuan = da_goc.upper()
            if da_chuan and da_chuan not in CAC_LUA_CHON:
                try:
                    da_chuan = chuan_hoa_dap_an_mcq(da_goc, lc_moi)
                except ValueError:
                    pass
            da_goc = da_chuan
        da_moi = da_goc

        if (
            cau.loai_cau == "MCQ"
            and da_goc in CAC_LUA_CHON
            and all(lc_moi.get(k) for k in CAC_LUA_CHON)
            and co_the_dao_lua_chon(lc_moi)
        ):
            thu_tu_goc = list(CAC_LUA_CHON)
            rng.shuffle(thu_tu_goc)
            lc_moi = {
                nhan_moi: cau.lua_chon[nhan_cu]
                for nhan_moi, nhan_cu in zip(CAC_LUA_CHON, thu_tu_goc)
            }
            da_moi = CAC_LUA_CHON[thu_tu_goc.index(da_goc)]

        cac_cau_moi.append(
            replace(cau, thu_tu=stt, lua_chon=lc_moi, dap_an_dung=da_moi)
        )
        bang_dap_an[stt] = da_moi
        chu_ky_lc.append(tuple(lc_moi.get(k, "") for k in CAC_LUA_CHON))

    chu_ky = (tuple(c.ma_cau_hoi for c in cac_cau_moi), tuple(chu_ky_lc))
    return cac_cau_moi, bang_dap_an, chu_ky


def sinh_cac_ma_de(
    de_goc: list[CauHoiTrongDe],
    *,
    so_ma_de: int = 1,
    khoa_ngau_nhien: int | str = 2026,
    ma_de_bat_dau: int = 101,
    danh_sach_ma_de: Sequence[str] | None = None,
) -> list[MaDeThi]:
    """Tạo các mã đề đảo theo Khối (MCQ trước, ESSAY sau; giữ nguyên cụm Cha–Con; đảo A/B/C/D)."""
    ket_qua: list[MaDeThi] = []
    mcq_khoi_goc = _gom_khoi_cau_trong_de([c for c in de_goc if c.loai_cau == "MCQ"])
    essay_khoi_goc = _gom_khoi_cau_trong_de([c for c in de_goc if c.loai_cau != "MCQ"])
    cac_ma_so = (
        [str(m).strip() for m in danh_sach_ma_de if str(m).strip()]
        if danh_sach_ma_de is not None
        else [str(ma_de_bat_dau + i) for i in range(so_ma_de)]
    )
    da_co: set[tuple[Any, ...]] = set()

    for ma_so in cac_ma_so:
        bam = hashlib.sha256(f"{khoa_ngau_nhien}:{ma_so}".encode()).hexdigest()[:8]
        rng = random.Random(int(bam, 16))

        cac_cau_moi: list[CauHoiTrongDe] = []
        bang_dap_an: dict[int, str] = {}
        chu_ky: tuple[Any, ...] = ()
        for _ in range(SO_LAN_THU_DAO_TOI_DA):
            cac_cau_moi, bang_dap_an, chu_ky = _tao_mot_bien_the(
                mcq_khoi_goc, essay_khoi_goc, rng
            )
            if chu_ky not in da_co:
                break
        da_co.add(chu_ky)

        ket_qua.append(
            MaDeThi(ma_de=ma_so, cac_cau=cac_cau_moi, bang_dap_an=bang_dap_an)
        )
    return ket_qua


def tong_hop_thong_ke(de_goc: list[CauHoiTrongDe]) -> dict[str, Any]:
    return {
        "bloom": dict(sorted(Counter(c.ma_muc_do for c in de_goc).items())),
        "chuong": dict(
            sorted(Counter(c.ten_chuong or str(c.ma_chuong) for c in de_goc).items())
        ),
        "clo": dict(sorted(Counter(c.clo or "CHUA_GAN_CLO" for c in de_goc).items())),
        "loai_cau": dict(sorted(Counter(c.loai_cau for c in de_goc).items())),
    }