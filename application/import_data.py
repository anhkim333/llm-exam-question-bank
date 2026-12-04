from __future__ import annotations
import re
from typing import Any
import numpy as np
import psycopg2
from application.clean import clean_question
from application.db import find_by_hash, find_or_create_chapter, insert_question
from application.embed import MODEL_NAME, embed_many, embed_one
from application.reader import CAC_LUA_CHON

MAP_BLOOM: dict[str, int] = {
    "1": 1, "nhận biết": 1, "nhan biet": 1, "nhớ": 1, "nho": 1,
    "2": 2, "hiểu": 2, "hieu": 2, "thông hiểu": 2, "thong hieu": 2,
    "3": 3, "vận dụng": 3, "van dung": 3,
    "4": 4, "vận dụng cao": 4, "van dung cao": 4,
}

_RE_BLOOM_SO = re.compile(r"^([1-4])(?:\.0+)?(?:\s*[-:.)].*)?$")
_RE_CLO = re.compile(r"\b(CLO\s*\d+)\b", re.IGNORECASE)
_RE_DAP_AN_MCQ = re.compile(r"^\(?([A-D])\)?(?:\s*[.):\-].*)?$", re.IGNORECASE)


def _chuan_hoa_chuong(gia_tri: Any) -> str:
    if isinstance(gia_tri, float) and gia_tri.is_integer():
        return str(int(gia_tri))
    s = str(gia_tri or "").strip()
    if re.fullmatch(r"\d+\.0+", s):
        return s.split(".", 1)[0]
    return s


def _chuan_hoa_bloom(gia_tri: Any) -> int:
    if isinstance(gia_tri, float) and gia_tri.is_integer():
        s = str(int(gia_tri))
    else:
        s = str(gia_tri or "").strip().lower()

    if s in MAP_BLOOM:
        return MAP_BLOOM[s]
    if m := _RE_BLOOM_SO.match(s):
        return int(m.group(1))
    raise ValueError(f"Mức Bloom không hợp lệ: {gia_tri!r}.")


def _chuan_hoa_clo(gia_tri: Any) -> str:
    s = str(gia_tri or "").strip()
    if not s:
        return ""
    if m := _RE_CLO.search(s):
        return re.sub(r"\s+", "", m.group(1)).upper()
    return s


def _chuan_hoa_dap_an_mcq(gia_tri: str) -> str:
    if m := _RE_DAP_AN_MCQ.match(gia_tri.strip()):
        return m.group(1).upper()
    raise ValueError(f"Đáp án đúng '{gia_tri}' phải thuộc A, B, C, D.")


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

    ma_muc_do = _chuan_hoa_bloom(du_lieu.get("bloom") or bloom_mac_dinh)

    chuong_sach = _chuan_hoa_chuong(du_lieu.get("chuong") or chuong_mac_dinh)
    if not chuong_sach:
        raise ValueError("Thiếu thông tin chương / chủ đề.")

    loai_cau = str(du_lieu.get("loai_cau") or "ESSAY").strip().upper()
    lua_chon = {
        k: str((du_lieu.get("lua_chon") or {}).get(k) or "").strip()
        for k in CAC_LUA_CHON
    }
    dap_an_dung = str(du_lieu.get("dap_an") or "").strip()

    if loai_cau == "MCQ":
        thieu = [k for k, v in lua_chon.items() if not v]
        if thieu:
            raise ValueError(f"Câu trắc nghiệm thiếu phương án: {', '.join(thieu)}.")
        dap_an_dung = _chuan_hoa_dap_an_mcq(dap_an_dung)

    da_sach = clean_question(noi_dung_tho)
    dap_an_json: dict[str, Any] = {
        "loai_cau": loai_cau,
        "clo": _chuan_hoa_clo(du_lieu.get("clo") or clo_mac_dinh),
        "muc_do_van_dung": str(du_lieu.get("muc_do_van_dung") or "").strip(),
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
            trung = find_by_hash(ban_ghi["ma_bam"])
            return {
                "trang_thai": "TRUNG_HASH",
                "ma_cau_hoi": trung["ma_cau_hoi"] if trung else None,
            }
        raise


def luu_mot_cau(du_lieu: dict[str, Any], ma_mon_hoc: str) -> dict[str, Any]:
    """Lưu 1 câu từ Nguồn 1: chuẩn hóa -> kiểm tra hash -> tìm/tạo chương -> embed -> lưu."""
    ban_ghi = chuan_hoa_du_lieu_cau_hoi(du_lieu)
    trung = find_by_hash(ban_ghi["ma_bam"])
    if trung is not None:
        return {"trang_thai": "TRUNG_HASH", "ma_cau_hoi": trung["ma_cau_hoi"]}

    ma_chuong = find_or_create_chapter(ma_mon_hoc, ban_ghi["chuong"])
    vec = embed_one(ban_ghi["noi_dung"])
    return _chen_ban_ghi(ban_ghi, ma_chuong, vec)


def luu_nhieu_cau(
    danh_sach: list[dict[str, Any]],
    ma_mon_hoc: str,
    *,
    chuong_mac_dinh: Any = None,
    bloom_mac_dinh: Any = None,
    clo_mac_dinh: str = "",
) -> dict[str, Any]:
    """Lưu hàng loạt câu từ Nguồn 2 (Upload .xlsx / .docx), có cache chương và embed theo lô."""
    thong_ke: dict[str, Any] = {"tong": len(danh_sach), "da_luu": 0, "trung_hash": 0, "loi": []}
    hop_le: list[tuple[str, dict[str, Any]]] = []
    da_thay: set[str] = set()

    # Bước 1: Chuẩn hóa trên RAM + chặn trùng hash trước khi đụng bảng chuong hay model AI
    for idx, item in enumerate(danh_sach, start=1):
        nhan = item.get("nguon") or f"câu {idx}"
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

        if bg["ma_bam"] in da_thay or find_by_hash(bg["ma_bam"]) is not None:
            thong_ke["trung_hash"] += 1
            continue
        da_thay.add(bg["ma_bam"])
        hop_le.append((nhan, bg))

    if not hop_le:
        return thong_ke

    # Bước 2: Giải mã chương với bộ đệm cục bộ (mỗi chương chỉ hỏi DB đúng 1 lần)
    cache_chuong: dict[str, int] = {}
    san_sang: list[tuple[str, dict[str, Any], int]] = []
    for nhan, bg in hop_le:
        khoa = bg["chuong"].casefold()
        if khoa not in cache_chuong:
            try:
                cache_chuong[khoa] = find_or_create_chapter(ma_mon_hoc, bg["chuong"])
            except ValueError as err:
                thong_ke["loi"].append(f"{nhan}: {err}")
                continue
        san_sang.append((nhan, bg, cache_chuong[khoa]))

    if not san_sang:
        return thong_ke

    # Bước 3: Embed 1 lô duy nhất rồi lưu vào PostgreSQL
    vectors = embed_many([bg["noi_dung"] for _, bg, _ in san_sang])
    for (nhan, bg, ma_chuong), vec in zip(san_sang, vectors):
        try:
            kq = _chen_ban_ghi(bg, ma_chuong, vec)
            if kq["trang_thai"] == "DA_LUU":
                thong_ke["da_luu"] += 1
            else:
                thong_ke["trung_hash"] += 1
        except Exception as err:
            thong_ke["loi"].append(f"{nhan}: {err}")

    return thong_ke