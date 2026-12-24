from __future__ import annotations

from typing import Any

import numpy as np
import psycopg2

from core.clean import (
    CAC_LUA_CHON,
    LOAI_CAU_CHA,
    chuan_hoa_bloom,
    chuan_hoa_chuong,
    chuan_hoa_clo,
    chuan_hoa_dap_an_mcq,
    chuan_hoa_kieu_hien_thi,
    chuan_hoa_loai_cau,
    chuan_hoa_thu_tu_y,
    chuan_hoa_trong_so,
    clean_question,
    ghep_ngu_canh_cau_con,
    gop_mot_dong,
    o_thanh_chuoi,
    tao_ma_bam,
    tao_ma_bam_nhom,
)
from core.db import (
    chapter_belongs_to_subject,
    find_by_hash,
    find_by_hash_excluding_ids,
    find_or_create_chapter,
    get_question_unit_for_edit,
    insert_question,
    insert_question_group,
    subject_exists,
    update_question_unit,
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
    noi_dung_cha: str = "",
) -> dict[str, Any]:
    """Chuẩn hóa và kiểm tra hợp lệ 1 câu hỏi (đơn hoặc ý con) trên RAM (chưa đụng DB)."""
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
    if loai_cau in LOAI_CAU_CHA:
        raise ValueError(f"Loại câu '{loai_cau}' chỉ dành cho dòng đề dẫn Cha.")
    dap_an_dung = o_thanh_chuoi(du_lieu.get("dap_an"))

    if loai_cau == "MCQ":
        thieu = [k for k, v in lua_chon.items() if not v]
        if thieu:
            raise ValueError(f"Câu trắc nghiệm thiếu phương án: {', '.join(thieu)}.")
        dap_an_dung = chuan_hoa_dap_an_mcq(dap_an_dung, lua_chon)

    trong_so = chuan_hoa_trong_so(du_lieu.get("trong_so"))
    noi_dung_da_mcq = lua_chon[dap_an_dung] if loai_cau == "MCQ" else ""
    da_sach = clean_question(noi_dung_tho, noi_dung_da_mcq)

    if noi_dung_cha and noi_dung_cha.strip():
        cha_sach = clean_question(noi_dung_cha)["clean_text"]
        van_ban_embed = ghep_ngu_canh_cau_con(cha_sach, da_sach["clean_text"])
        ma_bam = tao_ma_bam(van_ban_embed, noi_dung_da_mcq)
    else:
        van_ban_embed = gop_mot_dong(da_sach["clean_text"])
        ma_bam = da_sach["content_hash"]

    dap_an_json: dict[str, Any] = {
        "loai_cau": loai_cau,
        "clo": chuan_hoa_clo(_lay_hoac_mac_dinh(du_lieu.get("clo"), clo_mac_dinh)),
        "muc_do_van_dung": o_thanh_chuoi(du_lieu.get("muc_do_van_dung")),
        "dap_an_dung": dap_an_dung,
    }
    if loai_cau == "MCQ":
        dap_an_json["lua_chon"] = lua_chon
    if trong_so is not None:
        dap_an_json["trong_so"] = trong_so

    return {
        "chuong": chuong_sach,
        "ma_muc_do": ma_muc_do,
        "noi_dung": da_sach["clean_text"],
        "van_ban_embed": van_ban_embed,
        "ma_bam": ma_bam,
        "dap_an": dap_an_json,
    }


def _chuan_hoa_dong_cha(
    du_lieu: dict[str, Any],
    *,
    loai_nhom: str,
    chuong_mac_dinh: Any,
    bloom_mac_dinh: Any,
) -> dict[str, Any]:
    noi_dung_tho = str(du_lieu.get("noi_dung") or "").strip()
    if not noi_dung_tho:
        raise ValueError("Nội dung đề dẫn Cha không được để trống.")
    da_sach = clean_question(noi_dung_tho)
    chuong_sach = chuan_hoa_chuong(_lay_hoac_mac_dinh(du_lieu.get("chuong"), chuong_mac_dinh))
    if not chuong_sach:
        raise ValueError("Thiếu thông tin chương cho dòng đề dẫn Cha.")
    bloom_tho = _lay_hoac_mac_dinh(du_lieu.get("bloom"), bloom_mac_dinh)
    ma_muc_do = chuan_hoa_bloom(bloom_tho) if bloom_tho not in (None, "") else 1
    kieu_hien_thi = chuan_hoa_kieu_hien_thi(
        du_lieu.get("kieu_hien_thi"), du_lieu.get("loai_cau")
    )
    if kieu_hien_thi and loai_nhom != "GROUP_ESSAY":
        raise ValueError("Cờ kieu_hien_thi='chum' chỉ áp dụng cho GROUP_ESSAY.")
    dap_an_cha: dict[str, Any] = {"loai_cau": loai_nhom}
    if loai_nhom == "GROUP_ESSAY" and kieu_hien_thi == "chum":
        dap_an_cha["kieu_hien_thi"] = "chum"
    return {
        "chuong": chuong_sach,
        "ma_muc_do": ma_muc_do,
        "noi_dung": da_sach["clean_text"],
        "ma_bam": tao_ma_bam_nhom(da_sach["clean_text"], loai_nhom, kieu_hien_thi),
        "dap_an": dap_an_cha,
    }


def _chen_ban_ghi(
    ban_ghi: dict[str, Any],
    ma_chuong: int,
    vec: np.ndarray,
    ma_mon_hoc: str = "",
    *,
    ma_cau_cha: int | None = None,
    thu_tu_y: int | None = None,
) -> dict[str, Any]:
    """Chèn 1 câu hỏi (đơn hoặc ý con) vào PostgreSQL và bắt gọn lỗi trùng hash (23505)."""
    try:
        if ma_cau_cha is None and thu_tu_y is None:
            ma_moi = insert_question(
                ma_chuong,
                ban_ghi["ma_muc_do"],
                ban_ghi["noi_dung"],
                ban_ghi["ma_bam"],
                vec,
                MODEL_NAME,
                ban_ghi["dap_an"],
            )
        else:
            ma_moi = insert_question(
                ma_chuong,
                ban_ghi["ma_muc_do"],
                ban_ghi["noi_dung"],
                ban_ghi["ma_bam"],
                vec,
                MODEL_NAME,
                ban_ghi["dap_an"],
                ma_cau_cha=ma_cau_cha,
                thu_tu_y=thu_tu_y,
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


def _lay_hoac_tao_cha(
    ban_ghi_cha: dict[str, Any],
    ma_chuong: int,
    ma_mon: str,
) -> int:
    da_co = find_by_hash(ban_ghi_cha["ma_bam"], ma_mon)
    if da_co is not None:
        return int(da_co["ma_cau_hoi"])
    try:
        return insert_question(
            ma_chuong,
            ban_ghi_cha["ma_muc_do"],
            ban_ghi_cha["noi_dung"],
            ban_ghi_cha["ma_bam"],
            None,
            None,
            ban_ghi_cha["dap_an"],
        )
    except psycopg2.IntegrityError as err:
        if err.pgcode == "23505":
            trung = find_by_hash(ban_ghi_cha["ma_bam"], ma_mon)
            if trung is not None:
                return int(trung["ma_cau_hoi"])
        raise


def _luu_nhom_mot_cau(du_lieu: dict[str, Any], ma_mon_hoc: str, loai_nhom: str) -> dict[str, Any]:
    """Lưu nhóm Cha–Con từ API nhập tay trong 1 transaction DB duy nhất."""
    ma_mon = str(ma_mon_hoc or "").strip().upper()
    if not ma_mon or not subject_exists(ma_mon):
        raise ValueError(
            f"Học phần '{ma_mon or ma_mon_hoc}' chưa tồn tại trong cơ sở dữ liệu. Hãy tạo học phần trước."
        )
    cac_y_con = du_lieu.get("cac_y_con")
    if not isinstance(cac_y_con, list) or not cac_y_con:
        raise ValueError(f"Loại câu '{loai_nhom}' bắt buộc phải có ít nhất 1 ý con.")

    noi_dung_cha_tho = str(du_lieu.get("noi_dung") or "").strip()
    loai_con_mac_dinh = "MCQ" if loai_nhom == "GROUP_MCQ" else "ESSAY"
    chuong_cha = du_lieu.get("chuong")
    bloom_cha = du_lieu.get("bloom")
    clo_cha = str(du_lieu.get("clo") or "")

    con_chuan: list[tuple[int, dict[str, Any]]] = []
    da_thay_hash: set[str] = set()
    for idx, y_con in enumerate(cac_y_con, start=1):
        if not isinstance(y_con, dict):
            raise ValueError(f"Ý con thứ {idx} không hợp lệ.")  # noqa: TRY004
        muc_con = dict(y_con)
        if not muc_con.get("loai_cau"):
            muc_con["loai_cau"] = loai_con_mac_dinh
        bg_c = chuan_hoa_du_lieu_cau_hoi(
            muc_con,
            chuong_mac_dinh=chuong_cha,
            bloom_mac_dinh=bloom_cha,
            clo_mac_dinh=clo_cha,
            noi_dung_cha=noi_dung_cha_tho,
        )
        if bg_c["dap_an"]["loai_cau"] != loai_con_mac_dinh:
            raise ValueError(
                f"Ý con thứ {idx} có loại {bg_c['dap_an']['loai_cau']} không khớp nhóm {loai_nhom}."
            )
        if bg_c["ma_bam"] in da_thay_hash:
            raise ValueError(f"Ý con thứ {idx} bị trùng lặp nội dung với ý con trước đó.")
        da_thay_hash.add(bg_c["ma_bam"])
        tt_y = chuan_hoa_thu_tu_y(muc_con.get("thu_tu_y")) or idx
        con_chuan.append((tt_y, bg_c))

    bg_cha = _chuan_hoa_dong_cha(
        du_lieu,
        loai_nhom=loai_nhom,
        chuong_mac_dinh=chuong_cha or con_chuan[0][1]["chuong"],
        bloom_mac_dinh=bloom_cha or con_chuan[0][1]["ma_muc_do"],
    )

    con_moi = [
        (tt_y, bg_c)
        for tt_y, bg_c in con_chuan
        if find_by_hash(bg_c["ma_bam"], ma_mon) is None
    ]
    if not con_moi:
        trung = find_by_hash(con_chuan[0][1]["ma_bam"], ma_mon)
        return {
            "trang_thai": "TRUNG_HASH",
            "ma_cau_hoi": trung["ma_cau_hoi"] if trung else None,
        }

    vectors = embed_many([bg_c["van_ban_embed"] for _, bg_c in con_moi])
    ds_con_db = [
        {
            "chuong": bg_c["chuong"],
            "ma_muc_do": bg_c["ma_muc_do"],
            "noi_dung": bg_c["noi_dung"],
            "ma_bam": bg_c["ma_bam"],
            "vector": vec,
            "ten_model": MODEL_NAME,
            "dap_an": bg_c["dap_an"],
            "thu_tu_y": tt_y,
        }
        for (tt_y, bg_c), vec in zip(con_moi, vectors)
    ]
    kq = insert_question_group(ma_mon, bg_cha, ds_con_db)
    return {
        "trang_thai": "DA_LUU",
        "ma_cau_hoi": kq["ma_cau_cha"],
        "ma_cau_cha": kq["ma_cau_cha"],
        "cac_ma_con": kq["cac_ma_con"],
    }


def luu_mot_cau(du_lieu: dict[str, Any], ma_mon_hoc: str) -> dict[str, Any]:
    """Lưu 1 câu đơn hoặc 1 nhóm Cha–Con từ Nguồn 1 (API nhập tay)."""
    loai_nhom = chuan_hoa_loai_cau(
        du_lieu.get("loai_cau"),
        du_lieu.get("lua_chon") if isinstance(du_lieu.get("lua_chon"), dict) else None,
    )
    if loai_nhom in LOAI_CAU_CHA:
        return _luu_nhom_mot_cau(du_lieu, ma_mon_hoc, loai_nhom)

    ban_ghi = chuan_hoa_du_lieu_cau_hoi(du_lieu)
    trung = find_by_hash(ban_ghi["ma_bam"], ma_mon_hoc)
    if trung is not None:
        return {"trang_thai": "TRUNG_HASH", "ma_cau_hoi": trung["ma_cau_hoi"]}

    ma_chuong = find_or_create_chapter(ma_mon_hoc, ban_ghi["chuong"])
    vec = embed_one(ban_ghi["van_ban_embed"])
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

    thong_ke: dict[str, Any] = {"tong": 0, "da_luu": 0, "trung_hash": 0, "loi": []}
    hop_le_don: list[tuple[str, dict[str, Any]]] = []
    nhom_tho: dict[str, list[tuple[str, dict[str, Any]]]] = {}
    da_thay: set[str] = set()

    for idx, item in enumerate(danh_sach, start=1):
        nhan = str(item.get("nguon") or f"câu {idx}")
        ma_nhom = o_thanh_chuoi(item.get("ma_nhom"))
        if ma_nhom:
            nhom_tho.setdefault(ma_nhom.upper(), []).append((nhan, item))
            continue

        thong_ke["tong"] += 1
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
        hop_le_don.append((nhan, bg))

    nhom_hop_le: list[tuple[str, dict[str, Any], list[tuple[str, int, dict[str, Any]]]]] = []
    for khoa_nhom, ds_dong in nhom_tho.items():
        ma_goc = o_thanh_chuoi(ds_dong[0][1].get("ma_nhom")) or khoa_nhom
        cac_cha: list[tuple[str, dict[str, Any]]] = []
        cac_con: list[tuple[str, int, dict[str, Any]]] = []
        loi_nhom = False
        for nhan, dong in ds_dong:
            loai_dong = chuan_hoa_loai_cau(
                dong.get("loai_cau"),
                dong.get("lua_chon") if isinstance(dong.get("lua_chon"), dict) else None,
            )
            try:
                thu_tu_y = chuan_hoa_thu_tu_y(dong.get("thu_tu_y"))
            except ValueError as err:
                thong_ke["loi"].append(f"{nhan}: {err}")
                loi_nhom = True
                continue
            if loai_dong in LOAI_CAU_CHA and thu_tu_y is not None:
                thong_ke["loi"].append(f"{nhan}: dòng đề dẫn Cha không được có ThuTuY.")
                loi_nhom = True
                continue
            if loai_dong in LOAI_CAU_CHA or thu_tu_y is None:
                cac_cha.append((nhan, dong))
            else:
                cac_con.append((nhan, thu_tu_y, dong))

        thong_ke["tong"] += len(cac_con)
        if loi_nhom:
            continue
        if len(cac_cha) == 0 and cac_con:
            noi_dung_cha_meta = str(cac_con[0][2].get("noi_dung_cha") or "").strip()
            if noi_dung_cha_meta and all(
                str(c[2].get("noi_dung_cha") or "").strip() == noi_dung_cha_meta
                for c in cac_con
            ):
                dong_cha_ao: dict[str, Any] = {
                    "noi_dung": noi_dung_cha_meta,
                    "loai_cau": cac_con[0][2].get("loai_nhom") or "",
                    "kieu_hien_thi": cac_con[0][2].get("kieu_hien_thi") or "",
                    "chuong": cac_con[0][2].get("chuong") or chuong_mac_dinh,
                    "bloom": cac_con[0][2].get("bloom") or bloom_mac_dinh,
                }
                cac_cha.append((f"nhóm {ma_goc}", dong_cha_ao))
        if len(cac_cha) != 1:
            thong_ke["loi"].append(
                f"Nhóm '{ma_goc}': cần đúng 1 dòng đề dẫn Cha (nhận {len(cac_cha)})."
            )
            continue
        if not cac_con:
            thong_ke["loi"].append(f"Nhóm '{ma_goc}': dòng đề dẫn Cha chưa có ý con nào.")
            continue

        nhan_cha, dong_cha = cac_cha[0]
        noi_dung_cha_tho = str(dong_cha.get("noi_dung") or "").strip()
        if not noi_dung_cha_tho:
            thong_ke["loi"].append(f"{nhan_cha}: nội dung đề dẫn Cha không được để trống.")
            continue

        con_chuan: list[tuple[str, int, dict[str, Any]]] = []
        thu_tu_seen: set[int] = set()
        for nhan_c, tt_y, dong_c in sorted(cac_con, key=lambda x: x[1]):
            if tt_y in thu_tu_seen:
                thong_ke["loi"].append(f"{nhan_c}: trùng thứ tự ý ({tt_y}) trong nhóm '{ma_goc}'.")
                loi_nhom = True
                break
            thu_tu_seen.add(tt_y)
            try:
                bg_c = chuan_hoa_du_lieu_cau_hoi(
                    dong_c,
                    chuong_mac_dinh=chuong_mac_dinh,
                    bloom_mac_dinh=bloom_mac_dinh,
                    clo_mac_dinh=clo_mac_dinh,
                    noi_dung_cha=noi_dung_cha_tho,
                )
            except ValueError as err:
                thong_ke["loi"].append(f"{nhan_c}: {err}")
                loi_nhom = True
                continue
            con_chuan.append((nhan_c, tt_y, bg_c))

        if loi_nhom or not con_chuan:
            continue

        tap_loai = {bg["dap_an"]["loai_cau"] for _, _, bg in con_chuan}
        if len(tap_loai) > 1:
            thong_ke["loi"].append(
                f"Nhóm '{ma_goc}': không được trộn lẫn câu MCQ và ESSAY trong cùng một nhóm."
            )
            continue

        loai_nhom = "GROUP_MCQ" if next(iter(tap_loai)) == "MCQ" else "GROUP_ESSAY"
        loai_cha_khai_bao = chuan_hoa_loai_cau(dong_cha.get("loai_cau"))
        if loai_cha_khai_bao in LOAI_CAU_CHA and loai_cha_khai_bao != loai_nhom:
            thong_ke["loi"].append(
                f"Nhóm '{ma_goc}': loại Cha ({loai_cha_khai_bao}) không khớp ý con."
            )
            continue

        try:
            bg_cha = _chuan_hoa_dong_cha(
                dong_cha,
                loai_nhom=loai_nhom,
                chuong_mac_dinh=chuong_mac_dinh or con_chuan[0][2]["chuong"],
                bloom_mac_dinh=bloom_mac_dinh or con_chuan[0][2]["ma_muc_do"],
            )
        except ValueError as err:
            thong_ke["loi"].append(f"{nhan_cha}: {err}")
            continue

        con_can_luu: list[tuple[str, int, dict[str, Any]]] = []
        for nhan_c, tt_y, bg_c in con_chuan:
            if bg_c["ma_bam"] in da_thay or find_by_hash(bg_c["ma_bam"], ma_mon) is not None:
                thong_ke["trung_hash"] += 1
                continue
            da_thay.add(bg_c["ma_bam"])
            con_can_luu.append((nhan_c, tt_y, bg_c))

        if con_can_luu:
            nhom_hop_le.append((nhan_cha, bg_cha, con_can_luu))

    van_ban_can_embed = [bg["van_ban_embed"] for _, bg in hop_le_don] + [
        bg_c["van_ban_embed"] for _, _, ds_c in nhom_hop_le for _, _, bg_c in ds_c
    ]
    if not van_ban_can_embed:
        return thong_ke

    vectors = embed_many(van_ban_can_embed)
    cache_chuong: dict[str, int] = {}

    def _lay_chuong(chuong_str: str) -> int:
        khoa = chuong_str.casefold()
        if khoa not in cache_chuong:
            cache_chuong[khoa] = find_or_create_chapter(ma_mon, chuong_str)
        return cache_chuong[khoa]

    vi_tri_vec = 0
    for nhan, bg in hop_le_don:
        vec = vectors[vi_tri_vec]
        vi_tri_vec += 1
        try:
            ma_ch = _lay_chuong(bg["chuong"])
            kq = _chen_ban_ghi(bg, ma_ch, vec, ma_mon)
            if kq["trang_thai"] == "DA_LUU":
                thong_ke["da_luu"] += 1
            else:
                thong_ke["trung_hash"] += 1
        except (psycopg2.OperationalError, psycopg2.InterfaceError):
            raise
        except (ValueError, psycopg2.Error) as err:
            thong_ke["loi"].append(f"{nhan}: {err}")

    for nhan_cha, bg_cha, ds_con in nhom_hop_le:
        vecs_con = vectors[vi_tri_vec : vi_tri_vec + len(ds_con)]
        vi_tri_vec += len(ds_con)
        try:
            ma_ch_cha = _lay_chuong(bg_cha["chuong"])
            ma_cha_id = _lay_hoac_tao_cha(bg_cha, ma_ch_cha, ma_mon)
        except (psycopg2.OperationalError, psycopg2.InterfaceError):
            raise
        except (ValueError, psycopg2.Error) as err:
            thong_ke["loi"].append(f"{nhan_cha}: {err}")
            continue

        for (nhan_c, tt_y, bg_c), vec in zip(ds_con, vecs_con):
            try:
                ma_ch_con = _lay_chuong(bg_c["chuong"])
                kq = _chen_ban_ghi(
                    bg_c,
                    ma_ch_con,
                    vec,
                    ma_mon,
                    ma_cau_cha=ma_cha_id,
                    thu_tu_y=tt_y,
                )
                if kq["trang_thai"] == "DA_LUU":
                    thong_ke["da_luu"] += 1
                else:
                    thong_ke["trung_hash"] += 1
            except (psycopg2.OperationalError, psycopg2.InterfaceError):
                raise
            except (ValueError, psycopg2.Error) as err:
                thong_ke["loi"].append(f"{nhan_c}: {err}")

    return thong_ke


def _chuan_hoa_cap_nhat_cau_la(
    du_lieu: dict[str, Any],
    *,
    loai_cau_goc: str,
    dap_an_cu: dict[str, Any],
    noi_dung_cha_sach: str = "",
) -> dict[str, Any]:
    """Chuẩn hóa dữ liệu cập nhật cho 1 câu đơn hoặc 1 ý con, bảo toàn loại câu và khóa phụ JSONB."""
    noi_dung_tho = str(du_lieu.get("noi_dung") or "").strip()
    if not noi_dung_tho:
        raise ValueError("Nội dung câu hỏi không được để trống.")

    ma_muc_do = chuan_hoa_bloom(du_lieu.get("bloom"))
    trong_so = chuan_hoa_trong_so(du_lieu.get("trong_so"))
    clo = chuan_hoa_clo(du_lieu.get("clo"))

    dap_an_moi = dict(dap_an_cu) if isinstance(dap_an_cu, dict) else {}
    dap_an_moi["loai_cau"] = loai_cau_goc
    dap_an_moi["clo"] = clo

    noi_dung_da_mcq = ""
    if loai_cau_goc == "MCQ":
        lua_chon_tho = du_lieu.get("lua_chon")
        lua_chon_map = lua_chon_tho if isinstance(lua_chon_tho, dict) else {}
        lua_chon = {k: o_thanh_chuoi(lua_chon_map.get(k)) for k in CAC_LUA_CHON}
        thieu = [k for k, v in lua_chon.items() if not v]
        if thieu:
            raise ValueError(f"Câu trắc nghiệm thiếu phương án: {', '.join(thieu)}.")
        dap_an_dung = chuan_hoa_dap_an_mcq(du_lieu.get("dap_an"), lua_chon)
        dap_an_moi["lua_chon"] = lua_chon
        dap_an_moi["dap_an_dung"] = dap_an_dung
        noi_dung_da_mcq = lua_chon[dap_an_dung]
    else:
        dap_an_moi.pop("lua_chon", None)
        dap_an_moi["dap_an_dung"] = o_thanh_chuoi(du_lieu.get("dap_an"))

    if trong_so is not None:
        dap_an_moi["trong_so"] = trong_so
    else:
        dap_an_moi.pop("trong_so", None)

    da_sach = clean_question(noi_dung_tho, noi_dung_da_mcq)
    if noi_dung_cha_sach:
        van_ban_embed = ghep_ngu_canh_cau_con(noi_dung_cha_sach, da_sach["clean_text"])
        ma_bam = tao_ma_bam(van_ban_embed, noi_dung_da_mcq)
    else:
        van_ban_embed = gop_mot_dong(da_sach["clean_text"])
        ma_bam = da_sach["content_hash"]

    return {
        "ma_muc_do": ma_muc_do,
        "noi_dung": da_sach["clean_text"],
        "van_ban_embed": van_ban_embed,
        "ma_bam": ma_bam,
        "dap_an": dap_an_moi,
    }


def cap_nhat_cau_hoi(ma_cau_hoi: int, du_lieu: dict[str, Any]) -> dict[str, Any]:
    """Cập nhật an toàn câu đơn hoặc khối nhóm Cha–Con (giữ loại câu & số ý con, tự re-hash & re-embed)."""
    don_vi = get_question_unit_for_edit(ma_cau_hoi)
    if don_vi is None:
        raise LookupError("Không tìm thấy câu hỏi hoặc câu hỏi đã bị xóa.")
    if don_vi.get("ma_cau_cha") is not None:
        raise ValueError(
            f"Không thể sửa lẻ ý con (#{ma_cau_hoi}). "
            f"Vui lòng sửa ở đơn vị câu hỏi nhóm gốc (#{don_vi['ma_cau_cha']})."
        )

    ma_mon = str(don_vi.get("ma_mon_hoc") or "").strip().upper()
    ma_chuong = int(du_lieu.get("ma_chuong") or 0)
    if not chapter_belongs_to_subject(ma_chuong, ma_mon):
        raise ValueError(
            f"Chương #{ma_chuong} không tồn tại hoặc không thuộc học phần '{ma_mon}'."
        )

    if not don_vi["la_nhom"]:
        cac_y_con_vao = du_lieu.get("cac_y_con")
        if cac_y_con_vao:
            raise ValueError("Câu hỏi đơn không được truyền danh sách ý con (cac_y_con).")

        loai_goc = str(don_vi.get("loai_cau") or "ESSAY").upper()
        chuan = _chuan_hoa_cap_nhat_cau_la(
            du_lieu,
            loai_cau_goc=loai_goc,
            dap_an_cu=don_vi.get("dap_an") or {},
        )
        trung = find_by_hash_excluding_ids(chuan["ma_bam"], ma_mon, [int(ma_cau_hoi)])
        if trung is not None:
            raise ValueError(
                f"Nội dung câu hỏi bị trùng với câu đã có trong học phần (#{trung['ma_cau_hoi']})."
            )

        can_embed = (chuan["noi_dung"] != str(don_vi.get("noi_dung") or "")) or (
            not bool(don_vi.get("co_vector", True))
        )
        vec = embed_one(chuan["van_ban_embed"]) if can_embed else None
        don_vi_moi = update_question_unit(
            int(ma_cau_hoi),
            {
                "ma_chuong": ma_chuong,
                "ma_muc_do": chuan["ma_muc_do"],
                "noi_dung": chuan["noi_dung"],
                "dap_an": chuan["dap_an"],
                "ma_bam": chuan["ma_bam"],
                "vector": vec,
                "ten_model": MODEL_NAME if vec is not None else None,
            },
        )
        return {
            "trang_thai": "DA_CAP_NHAT",
            "ma_cau_hoi": int(ma_cau_hoi),
            "la_nhom": False,
            "da_tinh_lai_vector": can_embed,
            "don_vi": don_vi_moi,
        }

    # --- Nhánh khối nhóm Cha–Con (GROUP_MCQ / GROUP_ESSAY) ---
    cac_y_con_cu: list[dict[str, Any]] = list(don_vi.get("cac_y_con") or [])
    cac_y_con_vao = du_lieu.get("cac_y_con")
    if not isinstance(cac_y_con_vao, list) or not cac_y_con_vao:
        raise ValueError("Khối câu hỏi nhóm bắt buộc phải truyền danh sách cac_y_con.")

    map_con_cu = {int(c["ma_cau_hoi"]): c for c in cac_y_con_cu}
    ids_vao = [int(c["ma_cau_hoi"]) for c in cac_y_con_vao]
    if len(ids_vao) != len(set(ids_vao)) or set(ids_vao) != set(map_con_cu):
        raise ValueError(
            "Danh sách ý con phải khớp chính xác các ý con hiện có của nhóm "
            "(không hỗ trợ thêm hoặc bớt ý con khi sửa)."
        )

    noi_dung_cha_tho = str(du_lieu.get("noi_dung") or "").strip()
    if not noi_dung_cha_tho:
        raise ValueError("Nội dung Đề dẫn Cha không được để trống.")
    cha_sach = clean_question(noi_dung_cha_tho)["clean_text"]

    loai_nhom = str(don_vi.get("loai_cau") or "GROUP_ESSAY").upper()
    kieu_hien_thi = str(don_vi.get("kieu_hien_thi") or "").lower()
    ma_bam_cha = tao_ma_bam_nhom(cha_sach, loai_nhom, kieu_hien_thi)
    trung_cha = find_by_hash_excluding_ids(ma_bam_cha, ma_mon, [int(ma_cau_hoi)])
    if trung_cha is not None:
        raise ValueError(
            f"Đề dẫn Cha bị trùng với một nhóm câu hỏi đã tồn tại (#{trung_cha['ma_cau_hoi']})."
        )

    loai_con_goc = "MCQ" if loai_nhom == "GROUP_MCQ" else "ESSAY"
    map_con_vao = {int(c["ma_cau_hoi"]): c for c in cac_y_con_vao}
    tat_ca_id_nhom = [int(ma_cau_hoi), *map_con_cu.keys()]

    ds_con_chuan: list[dict[str, Any]] = []
    da_thay_hash_con: set[str] = set()
    co_y_con_doi_noi_dung = False

    for idx, con_cu in enumerate(cac_y_con_cu, start=1):
        cid = int(con_cu["ma_cau_hoi"])
        con_vao = map_con_vao[cid]
        try:
            chuan_c = _chuan_hoa_cap_nhat_cau_la(
                con_vao,
                loai_cau_goc=loai_con_goc,
                dap_an_cu=con_cu.get("dap_an") or {},
                noi_dung_cha_sach=cha_sach,
            )
        except ValueError as err:
            raise ValueError(f"Ý con #{idx}: {err}") from err

        if chuan_c["ma_bam"] in da_thay_hash_con:
            raise ValueError(f"Ý con #{idx} bị trùng lặp nội dung với ý con khác trong cùng nhóm.")
        da_thay_hash_con.add(chuan_c["ma_bam"])

        trung_con = find_by_hash_excluding_ids(chuan_c["ma_bam"], ma_mon, tat_ca_id_nhom)
        if trung_con is not None:
            raise ValueError(
                f"Ý con #{idx} bị trùng với câu hỏi đã tồn tại trong học phần (#{trung_con['ma_cau_hoi']})."
            )

        if (chuan_c["noi_dung"] != str(con_cu.get("noi_dung") or "")) or (
            not bool(con_cu.get("co_vector", True))
        ):
            co_y_con_doi_noi_dung = True

        ds_con_chuan.append(
            {
                "ma_cau_hoi": cid,
                "ma_chuong": ma_chuong,
                "ma_muc_do": chuan_c["ma_muc_do"],
                "noi_dung": chuan_c["noi_dung"],
                "van_ban_embed": chuan_c["van_ban_embed"],
                "ma_bam": chuan_c["ma_bam"],
                "dap_an": chuan_c["dap_an"],
                "vector": None,
                "ten_model": None,
            }
        )

    can_reembed_nhom = (cha_sach != str(don_vi.get("noi_dung") or "")) or co_y_con_doi_noi_dung
    if can_reembed_nhom:
        vectors = embed_many([c["van_ban_embed"] for c in ds_con_chuan])
        for con_item, vec in zip(ds_con_chuan, vectors):
            con_item["vector"] = vec
            con_item["ten_model"] = MODEL_NAME

    dap_an_cha = dict(don_vi.get("dap_an") or {})
    dap_an_cha["loai_cau"] = loai_nhom
    if loai_nhom == "GROUP_ESSAY" and kieu_hien_thi == "chum":
        dap_an_cha["kieu_hien_thi"] = "chum"

    don_vi_moi = update_question_unit(
        int(ma_cau_hoi),
        {
            "ma_chuong": ma_chuong,
            "ma_muc_do": ds_con_chuan[0]["ma_muc_do"],
            "noi_dung": cha_sach,
            "dap_an": dap_an_cha,
            "ma_bam": ma_bam_cha,
            "vector": None,
            "ten_model": None,
        },
        ds_con_chuan,
    )
    return {
        "trang_thai": "DA_CAP_NHAT",
        "ma_cau_hoi": int(ma_cau_hoi),
        "la_nhom": True,
        "da_tinh_lai_vector": can_reembed_nhom,
        "don_vi": don_vi_moi,
    }