from __future__ import annotations

from typing import Any

import numpy as np
import psycopg2

from core.clean import (
    CAC_LUA_CHON,
    chuan_hoa_bloom,
    chuan_hoa_chuong,
    chuan_hoa_clo,
    chuan_hoa_dap_an_mcq,
    chuan_hoa_loai_cau,
    clean_question,
    o_thanh_chuoi,
)
from core.db import (
    find_by_hash,
    find_or_create_chapter,
    insert_question,
    subject_exists,
)
from core.embed import MODEL_NAME, embed_many, embed_one


def _lay_hoac_mac_dinh(gia_tri: Any, mac_dinh: Any) -> Any:
    if gia_tri is None:
        return mac_dinh
    if isinstance(gia_tri, str) and not gia_tri.strip():
        return mac_dinh
    return gia_tri


def chuan_hoa_du_lieu_cau_hoi(
    du_lieu: dict[str, Any],
    *,
    chuong_mac_dinh: Any = None,
    bloom_mac_dinh: Any = None,
    clo_mac_dinh: str = "",
) -> dict[str, Any]:
    """Chuẩn hóa và kiểm tra hợp lệ 1 câu hỏi hoàn toàn trên RAM (chưa đụng DB)."""
    noi_dung_tho = str(du_lieu.get("noi_dung") or "").strip()
    if not noi_dung_tho:
        raise ValueError("Nội dung câu hỏi không được để trống.")

    ma_muc_do = chuan_hoa_bloom(_lay_hoac_mac_dinh(du_lieu.get("bloom"), bloom_mac_dinh))

    chuong_sach = chuan_hoa_chuong(_lay_hoac_mac_dinh(du_lieu.get("chuong"), chuong_mac_dinh))
    if not chuong_sach:
        raise ValueError("Thiếu thông tin chương / chủ đề.")

    lua_chon_tho = du_lieu.get("lua_chon")
    lua_chon_map = lua_chon_tho if isinstance(lua_chon_tho, dict) else {}
    lua_chon = {k: o_thanh_chuoi(lua_chon_map.get(k)) for k in CAC_LUA_CHON}

    loai_cau = chuan_hoa_loai_cau(du_lieu.get("loai_cau"), lua_chon)
    dap_an_dung = o_thanh_chuoi(du_lieu.get("dap_an"))

    if loai_cau == "MCQ":
        thieu = [k for k, v in lua_chon.items() if not v]
        if thieu:
            raise ValueError(f"Câu trắc nghiệm thiếu phương án: {', '.join(thieu)}.")
        dap_an_dung = chuan_hoa_dap_an_mcq(dap_an_dung, lua_chon)

    noi_dung_da_mcq = lua_chon[dap_an_dung] if loai_cau == "MCQ" else ""
    da_sach = clean_question(noi_dung_tho, noi_dung_da_mcq)
    dap_an_json: dict[str, Any] = {
        "loai_cau": loai_cau,
        "clo": chuan_hoa_clo(_lay_hoac_mac_dinh(du_lieu.get("clo"), clo_mac_dinh)),
        "muc_do_van_dung": o_thanh_chuoi(du_lieu.get("muc_do_van_dung")),
        "dap_an_dung": dap_an_dung,
    }
    if loai_cau == "MCQ":
        dap_an_json["lua_chon"] = lua_chon

    return {
        "chuong": chuong_sach,
        "ma_muc_do": ma_muc_do,
        "noi_dung": da_sach["clean_text"],
        "ma_bam": da_sach["content_hash"],
        "dap_an": dap_an_json,
    }


def _chen_ban_ghi(
    ban_ghi: dict[str, Any],
    ma_chuong: int,
    vec: np.ndarray,
    ma_mon_hoc: str = "",
) -> dict[str, Any]:
    """Chèn 1 câu hỏi vào PostgreSQL và bắt gọn lỗi trùng hash (23505)."""
    try:
        ma_moi = insert_question(
            ma_chuong,
            ban_ghi["ma_muc_do"],
            ban_ghi["noi_dung"],
            ban_ghi["ma_bam"],
            vec,
            MODEL_NAME,
            ban_ghi["dap_an"],
        )
        return {"trang_thai": "DA_LUU", "ma_cau_hoi": ma_moi}
    except psycopg2.IntegrityError as err:
        if err.pgcode == "23505":
            trung = find_by_hash(ban_ghi["ma_bam"], ma_mon_hoc or None)
            return {
                "trang_thai": "TRUNG_HASH",
                "ma_cau_hoi": trung["ma_cau_hoi"] if trung else None,
            }
        raise


def luu_mot_cau(du_lieu: dict[str, Any], ma_mon_hoc: str) -> dict[str, Any]:
    """Lưu 1 câu từ Nguồn 1: chuẩn hóa -> kiểm tra hash -> tìm/tạo chương -> embed -> lưu."""
    ban_ghi = chuan_hoa_du_lieu_cau_hoi(du_lieu)
    trung = find_by_hash(ban_ghi["ma_bam"], ma_mon_hoc)
    if trung is not None:
        return {"trang_thai": "TRUNG_HASH", "ma_cau_hoi": trung["ma_cau_hoi"]}

    ma_chuong = find_or_create_chapter(ma_mon_hoc, ban_ghi["chuong"])
    vec = embed_one(ban_ghi["noi_dung"])
    return _chen_ban_ghi(ban_ghi, ma_chuong, vec, ma_mon_hoc)


def luu_nhieu_cau(
    danh_sach: list[dict[str, Any]],
    ma_mon_hoc: str,
    *,
    chuong_mac_dinh: Any = None,
    bloom_mac_dinh: Any = None,
    clo_mac_dinh: str = "",
) -> dict[str, Any]:
    """Lưu hàng loạt câu từ Nguồn 2 (Upload .xlsx / .docx), có cache chương và embed theo lô."""
    ma_mon = str(ma_mon_hoc or "").strip().upper()
    if not ma_mon or not subject_exists(ma_mon):
        raise ValueError(
            f"Học phần '{ma_mon or ma_mon_hoc}' chưa tồn tại trong cơ sở dữ liệu. Hãy tạo học phần trước."
        )

    thong_ke: dict[str, Any] = {"tong": len(danh_sach), "da_luu": 0, "trung_hash": 0, "loi": []}
    hop_le: list[tuple[str, dict[str, Any]]] = []
    da_thay: set[str] = set()

    for idx, item in enumerate(danh_sach, start=1):
        nhan = str(item.get("nguon") or f"câu {idx}")
        try:
            bg = chuan_hoa_du_lieu_cau_hoi(
                item,
                chuong_mac_dinh=chuong_mac_dinh,
                bloom_mac_dinh=bloom_mac_dinh,
                clo_mac_dinh=clo_mac_dinh,
            )
        except ValueError as err:
            thong_ke["loi"].append(f"{nhan}: {err}")
            continue

        if bg["ma_bam"] in da_thay or find_by_hash(bg["ma_bam"], ma_mon) is not None:
            thong_ke["trung_hash"] += 1
            continue
        da_thay.add(bg["ma_bam"])
        hop_le.append((nhan, bg))

    if not hop_le:
        return thong_ke

    vectors = embed_many([bg["noi_dung"] for _, bg in hop_le])
    cache_chuong: dict[str, int] = {}
    for (nhan, bg), vec in zip(hop_le, vectors):
        khoa = bg["chuong"].casefold()
        if khoa not in cache_chuong:
            try:
                cache_chuong[khoa] = find_or_create_chapter(ma_mon, bg["chuong"])
            except ValueError as err:
                thong_ke["loi"].append(f"{nhan}: {err}")
                continue
        try:
            kq = _chen_ban_ghi(bg, cache_chuong[khoa], vec, ma_mon)
            if kq["trang_thai"] == "DA_LUU":
                thong_ke["da_luu"] += 1
            else:
                thong_ke["trung_hash"] += 1
        except psycopg2.OperationalError:
            raise
        except (ValueError, psycopg2.Error) as err:
            thong_ke["loi"].append(f"{nhan}: {err}")

    return thong_ke