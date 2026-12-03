from __future__ import annotations

from pathlib import Path
from typing import Any

from application.clean import clean_question
from application.reader import (
    DUONG_DAN_MAC_DINH,
    SHEET_CHUONG,
    doc_danh_muc_chuong,
    doc_ngan_hang,
    ep_so_nguyen,
    tao_dap_an,
)

TEN_MON_HOC: dict[str, tuple[str, str]] = {
    "DSA": (
        "Cấu trúc dữ liệu và Giải thuật",
        "Môn học về cấu trúc dữ liệu và giải thuật",
    ),
}

BLOOM_HOP_LE = (1, 4)


def _lay_hoac_them_chuong(cur: Any, muc: dict[str, Any]) -> int:
    cur.execute(
        "SELECT ma_chuong FROM chuong WHERE ma_mon_hoc = %s AND thu_tu = %s ORDER BY ma_chuong LIMIT 1",
        (muc["ma_mon_hoc"], muc["thu_tu"]),
    )
    dong = cur.fetchone()
    if dong is not None:
        return int(dong[0])
    cur.execute(
        "INSERT INTO chuong (ma_mon_hoc, ten_chuong, thu_tu) VALUES (%s, %s, %s) RETURNING ma_chuong",
        (muc["ma_mon_hoc"], muc["ten_chuong"], muc["thu_tu"]),
    )
    dong_moi = cur.fetchone()
    if dong_moi is None:
        raise RuntimeError(f"Không lấy được ma_chuong sau khi chèn chương {muc!r}.")
    return int(dong_moi[0])


def dong_bo_mon_chuong(
    duong_dan: Path | str = DUONG_DAN_MAC_DINH,
    ten_mon_hoc: dict[str, tuple[str, str]] | None = None,
) -> dict[tuple[str, int], int]:
    from application.db import get_connection

    bang_mon = TEN_MON_HOC if ten_mon_hoc is None else ten_mon_hoc
    danh_muc = doc_danh_muc_chuong(duong_dan)
    cac_ma_mon = sorted({m["ma_mon_hoc"] for m in danh_muc})
    mon_chua_khai_bao = [m for m in cac_ma_mon if m not in bang_mon]
    if mon_chua_khai_bao:
        raise ValueError(
            f"Chưa khai báo tên môn học trong TEN_MON_HOC cho: {mon_chua_khai_bao}"
        )

    anh_xa: dict[tuple[str, int], int] = {}
    conn = get_connection()
    try:
        with conn:
            with conn.cursor() as cur:
                for ma_mon in cac_ma_mon:
                    ten_mon, mo_ta = bang_mon[ma_mon]
                    cur.execute(
                        "INSERT INTO mon_hoc (ma_mon_hoc, ten_mon_hoc, mo_ta) VALUES (%s, %s, %s) "
                        "ON CONFLICT (ma_mon_hoc) DO NOTHING",
                        (ma_mon, ten_mon, mo_ta),
                    )
                for muc in danh_muc:
                    anh_xa[(muc["ma_mon_hoc"], muc["thu_tu"])] = _lay_hoac_them_chuong(
                        cur, muc
                    )
    finally:
        conn.close()
    return anh_xa


def lay_anh_xa_ma_nguon() -> dict[int, str]:
    from application.db import get_connection

    conn = get_connection()
    try:
        with conn, conn.cursor() as cur:
            cur.execute(
                "SELECT ma_cau_hoi, dap_an->>'ma_nguon' FROM cau_hoi WHERE trang_thai = TRUE"
            )
            return {int(ma): nguon for ma, nguon in cur.fetchall() if nguon}
    finally:
        conn.close()


def _chuan_bi_cau(
    cau: dict[str, Any], anh_xa_chuong: dict[tuple[str, int], int]
) -> dict[str, Any]:
    chuong = ep_so_nguyen(cau["chuong"], "Chuong")
    bloom = ep_so_nguyen(cau["bloom"], "Bloom")
    if not (BLOOM_HOP_LE[0] <= bloom <= BLOOM_HOP_LE[1]):
        raise ValueError(
            f"Cột Bloom phải nằm trong khoảng {BLOOM_HOP_LE[0]}..{BLOOM_HOP_LE[1]}, nhưng nhận được: {bloom}"
        )
    ma_chuong = anh_xa_chuong.get((cau["ma_mon_hoc"], chuong))
    if ma_chuong is None:
        raise ValueError(
            f"Không có chương {chuong} của môn {cau['ma_mon_hoc']!r} trong {SHEET_CHUONG}."
        )
    da_sach = clean_question(cau["noi_dung"])
    return {
        "ma_chuong": ma_chuong,
        "ma_muc_do": bloom,
        "noi_dung": da_sach["clean_text"],
        "ma_bam": da_sach["content_hash"],
        "dap_an": tao_dap_an(cau),
        "ma_cau_hoi_excel": cau["ma_cau_hoi_excel"],
        "ma_nguon": cau["ma_nguon"],
    }


def _ghi_loi(thong_ke: dict[str, Any], cau: dict[str, Any], ly_do: Exception) -> None:
    thong_ke["loi"] += 1
    thong_ke["chi_tiet_loi"].append(
        f"{cau['ma_cau_hoi_excel'] or cau['ma_nguon']}: {ly_do}"
    )


def _loc_cau_chua_co(
    cac_cau: list[dict[str, Any]],
    anh_xa_chuong: dict[tuple[str, int], int],
    thong_ke: dict[str, Any],
) -> list[dict[str, Any]]:
    from application.db import find_by_hash

    can_nap: list[dict[str, Any]] = []
    da_thay: set[str] = set()
    for cau in cac_cau:
        try:
            ban_ghi = _chuan_bi_cau(cau, anh_xa_chuong)
        except (ValueError, TypeError) as loi:
            _ghi_loi(thong_ke, cau, loi)
            continue
        if ban_ghi["ma_bam"] in da_thay or find_by_hash(ban_ghi["ma_bam"]) is not None:
            thong_ke["bo_qua_trung_hash"] += 1
            continue
        da_thay.add(ban_ghi["ma_bam"])
        can_nap.append(ban_ghi)
    return can_nap


def _nap_theo_lo(can_nap: list[dict[str, Any]], thong_ke: dict[str, Any]) -> None:
    import psycopg2

    from application.db import insert_question
    from application.embed import MODEL_NAME, embed_many

    if not can_nap:
        return
    vectors = embed_many([b["noi_dung"] for b in can_nap])
    for ban_ghi, vector in zip(can_nap, vectors):
        try:
            insert_question(
                ban_ghi["ma_chuong"],
                ban_ghi["ma_muc_do"],
                ban_ghi["noi_dung"],
                ban_ghi["ma_bam"],
                vector,
                MODEL_NAME,
                ban_ghi["dap_an"],
            )
            thong_ke["da_nap"] += 1
        except psycopg2.IntegrityError as loi:
            if loi.pgcode == "23505" or type(loi).__name__ == "UniqueViolation":
                thong_ke["bo_qua_trung_hash"] += 1
            else:
                _ghi_loi(thong_ke, ban_ghi, loi)
        except (ValueError, psycopg2.Error) as loi:
            _ghi_loi(thong_ke, ban_ghi, loi)


def nap_ngan_hang(
    duong_dan: Path | str = DUONG_DAN_MAC_DINH,
    *,
    tien_to_nguon: str | None = None,
    ten_mon_hoc: dict[str, tuple[str, str]] | None = None,
) -> dict[str, Any]:
    anh_xa_chuong = dong_bo_mon_chuong(duong_dan, ten_mon_hoc=ten_mon_hoc)
    cac_cau = doc_ngan_hang(duong_dan, tien_to_nguon)
    thong_ke: dict[str, Any] = {
        "tong_doc": len(cac_cau),
        "da_nap": 0,
        "bo_qua_trung_hash": 0,
        "loi": 0,
        "chi_tiet_loi": [],
    }
    can_nap = _loc_cau_chua_co(cac_cau, anh_xa_chuong, thong_ke)
    _nap_theo_lo(can_nap, thong_ke)
    return thong_ke


def in_thong_ke(thong_ke: dict[str, Any]) -> None:
    print(
        f"tong_doc={thong_ke['tong_doc']}  da_nap={thong_ke['da_nap']}  "
        f"bo_qua_trung_hash={thong_ke['bo_qua_trung_hash']}  loi={thong_ke['loi']}"
    )
    for dong in thong_ke["chi_tiet_loi"]:
        print("  LỖI:", dong)