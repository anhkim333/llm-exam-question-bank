from __future__ import annotations

import hashlib
import random
import re
from collections import Counter
from dataclasses import replace
from typing import Any

from core.clean import CAC_LUA_CHON, bo_dau_thuong
from core.exam_generation.models import (
    TEN_BLOOM_MAC_DINH,
    TONG_DIEM_MAC_DINH,
    CauHoiTrongDe,
    MaDeThi,
    tao_ma_hien_thi,
    trich_clo,
    trich_dap_an,
    trich_loai_cau,
)

_MAU_CO_DINH_LUA_CHON = re.compile(
    r"\b(tat ca( cac)? (phuong an|dap an|cau|y|deu|tren)"
    r"|ca [a-d] va [a-d]"
    r"|cac (phuong an|dap an) tren"
    r"|khong co (phuong an|dap an))\b",
    re.IGNORECASE,
)


def phan_bo_diem(so_cau: int, tong_diem: float = TONG_DIEM_MAC_DINH) -> list[float]:
    """Chia điểm đều theo thang tong_diem (2 chữ số thập phân, tổng bằng đúng tong_diem)."""
    if so_cau < 1:
        return []
    tong_phan_tram = round(tong_diem * 100)
    co_ban, phan_du = divmod(tong_phan_tram, so_cau)
    ket_qua = [co_ban] * (so_cau - phan_du) + [co_ban + 1] * phan_du
    return [round(x / 100.0, 2) for x in ket_qua]


def chuyen_sang_cau_trong_de(
    cac_cau_chon: list[dict[str, Any]],
    ma_mon_hoc: str,
    tong_diem: float,
) -> list[CauHoiTrongDe]:
    """Sắp xếp đề gốc (MCQ trước, ESSAY sau; tăng dần Bloom & Chương) và gán điểm."""
    da_xep = sorted(
        cac_cau_chon,
        key=lambda c: (
            0 if trich_loai_cau(c) == "MCQ" else 1,
            int(c["ma_muc_do"]),
            int(c.get("thu_tu_chuong") or c["ma_chuong"]),
            int(c["ma_cau_hoi"]),
        ),
    )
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
            )
        )
    return ket_qua


def co_the_dao_lua_chon(lua_chon: dict[str, str]) -> bool:
    """Không đảo A/B/C/D nếu có phương án tham chiếu vị trí kiểu 'Tất cả các phương án trên'."""
    return not any(
        _MAU_CO_DINH_LUA_CHON.search(bo_dau_thuong(noi_dung))
        for noi_dung in lua_chon.values()
    )


def sinh_cac_ma_de(
    de_goc: list[CauHoiTrongDe],
    *,
    so_ma_de: int = 1,
    khoa_ngau_nhien: int | str = 2026,
    ma_de_bat_dau: int = 101,
) -> list[MaDeThi]:
    """Tạo các mã đề đảo xác định theo khoa_ngau_nhien (MCQ trước, ESSAY sau; cập nhật đáp án)."""
    ket_qua: list[MaDeThi] = []
    mcq_goc = [c for c in de_goc if c.loai_cau == "MCQ"]
    essay_goc = [c for c in de_goc if c.loai_cau != "MCQ"]

    for i in range(so_ma_de):
        ma_so = str(ma_de_bat_dau + i)
        bam = hashlib.sha256(f"{khoa_ngau_nhien}:{ma_so}".encode()).hexdigest()[:8]
        rng = random.Random(int(bam, 16))

        mcq_dao = list(mcq_goc)
        essay_dao = list(essay_goc)
        rng.shuffle(mcq_dao)
        rng.shuffle(essay_dao)

        cac_cau_moi: list[CauHoiTrongDe] = []
        bang_dap_an: dict[int, str] = {}

        for stt, cau in enumerate(mcq_dao + essay_dao, start=1):
            lc_moi = dict(cau.lua_chon)
            da_goc = (
                cau.dap_an_dung.strip().upper()
                if cau.loai_cau == "MCQ"
                else cau.dap_an_dung
            )
            da_moi = da_goc

            if (
                cau.loai_cau == "MCQ"
                and all(lc_moi.get(k) for k in CAC_LUA_CHON)
                and co_the_dao_lua_chon(lc_moi)
            ):
                thu_tu_goc = list(CAC_LUA_CHON)
                rng.shuffle(thu_tu_goc)
                lc_moi = {
                    nhan_moi: cau.lua_chon[nhan_cu]
                    for nhan_moi, nhan_cu in zip(CAC_LUA_CHON, thu_tu_goc)
                }
                if da_goc in thu_tu_goc:
                    da_moi = CAC_LUA_CHON[thu_tu_goc.index(da_goc)]

            cac_cau_moi.append(
                replace(cau, thu_tu=stt, lua_chon=lc_moi, dap_an_dung=da_moi)
            )
            bang_dap_an[stt] = da_moi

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