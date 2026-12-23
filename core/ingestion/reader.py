from __future__ import annotations

import io
import re
import zipfile
from pathlib import Path
from typing import Any, BinaryIO
from xml.etree import ElementTree

import openpyxl
from openpyxl.utils.exceptions import InvalidFileException

from core.clean import (
    CAC_LUA_CHON,
    LOAI_CAU_CHA,
    bo_dau_thuong,
    chuan_hoa_khoa_cot,
    chuan_hoa_kieu_hien_thi,
    chuan_hoa_loai_cau,
    chuan_hoa_thu_tu_y,
    chuan_hoa_trong_so,
    o_thanh_chuoi,
)

try:
    from lxml.etree import XMLSyntaxError as _LxmlSyntaxError
except ImportError:
    _LxmlSyntaxError = ElementTree.ParseError  # type: ignore[misc, assignment]

_LOI_DOC_FILE: tuple[type[Exception], ...] = (
    zipfile.BadZipFile,
    KeyError,
    ElementTree.ParseError,
    _LxmlSyntaxError,
    OSError,
    ValueError,
)
_LOI_MO_EXCEL: tuple[type[Exception], ...] = (InvalidFileException, *_LOI_DOC_FILE)

_NHOM_COT_EXCEL: dict[str, tuple[str, ...]] = {
    "noi_dung": ("noidung", "noidungcauhoi", "cauhoi", "debai", "question", "content"),
    "chuong": ("chuong", "sochuong", "tenchuong", "chude", "chapter", "topic"),
    "bloom": ("bloom", "mucdobloom", "mucdo", "capdo", "level"),
    "clo": ("clo", "chuandaura", "cdr"),
    "muc_do_van_dung": ("mucdovandung", "dokho", "difficulty"),
    "loai_cau": ("loaicau", "loai", "loaicauhoi", "dangcau", "type"),
    "kieu_hien_thi": ("kieuhienthi", "hienthi", "kieunhom", "displaymode"),
    "ma_nhom": ("manhom", "macaucha", "nhom", "nhomcau", "group", "groupid", "parentid"),
    "thu_tu_y": ("thutuy", "y", "ycon", "suborder", "part", "sttcon"),
    "trong_so": ("trongso", "diem", "heso", "weight", "score"),
    "A": ("a", "phuongana", "luachona", "optiona"),
    "B": ("b", "phuonganb", "luachonb", "optionb"),
    "C": ("c", "phuonganc", "luachonc", "optionc"),
    "D": ("d", "phuongand", "luachond", "optiond"),
    "dap_an": ("dapan", "dapandung", "answer", "key"),
}
COT_EXCEL: dict[str, str] = {
    bi_danh: truong for truong, ds in _NHOM_COT_EXCEL.items() for bi_danh in ds
}

_MAU_CAU = re.compile(
    r"^(?:câu\s*hỏi|cau\s*hoi|câu|cau|bài|bai|question|q)\s*(\d+)(?:\s*\([^)]*\))?\s*(?::|\.(?!\d)|\)|\-|–|—)\s*(.*)$",
    re.IGNORECASE,
)
_MAU_LUA_CHON = re.compile(r"^\s*(\*?)\s*([A-D])\s*(\*?)\s*[.)]\s*(.+)$")
_MAU_LUA_CHON_NOI_TIEP = re.compile(r"(?:^|\s{2,}|\t)(\*?[A-D]\*?\s*[.)]\s*)")
_MAU_DAP_AN = re.compile(
    r"^(?:đáp\s*án|dap\s*an|answer|key)(?:\s*đúng|\s*dung)?\s*[:=\-–—]\s*(.*)$",
    re.IGNORECASE,
)
_MAU_THE = re.compile(r"\[(chương|chuong|bloom|clo|loại|loai)\s*[:=]\s*([^\]]+)\]", re.IGNORECASE)


def _thanh_stream(du_lieu: bytes | BinaryIO) -> BinaryIO:
    if isinstance(du_lieu, bytes):
        return io.BytesIO(du_lieu)
    du_lieu.seek(0)
    return du_lieu


def _tao_ban_ghi(
    nguon: str,
    noi_dung: str,
    lua_chon: dict[str, str],
    *,
    chuong: str = "",
    bloom: str = "",
    clo: str = "",
    muc_do_van_dung: str = "",
    loai_cau_tho: str = "",
    dap_an: str = "",
    ma_nhom: str = "",
    thu_tu_y: int | None = None,
    trong_so: float | None = None,
    kieu_hien_thi: str = "",
) -> dict[str, Any]:
    ban_ghi: dict[str, Any] = {
        "nguon": nguon,
        "noi_dung": noi_dung,
        "chuong": chuong,
        "bloom": bloom,
        "clo": clo,
        "muc_do_van_dung": muc_do_van_dung,
        "loai_cau": chuan_hoa_loai_cau(loai_cau_tho, lua_chon),
        "lua_chon": lua_chon,
        "dap_an": dap_an,
    }
    if ma_nhom:
        ban_ghi["ma_nhom"] = ma_nhom
    if thu_tu_y is not None:
        ban_ghi["thu_tu_y"] = thu_tu_y
    if trong_so is not None:
        ban_ghi["trong_so"] = trong_so
    if kieu_hien_thi:
        ban_ghi["kieu_hien_thi"] = kieu_hien_thi
    return ban_ghi


def _tach_dong_lua_chon(dong: str) -> list[str]:
    cac_phan = _MAU_LUA_CHON_NOI_TIEP.split(dong.strip())
    if len(cac_phan) <= 3:
        return [dong.strip()]
    ket_qua = [cac_phan[0].strip()] if cac_phan[0].strip() else []
    for i in range(1, len(cac_phan), 2):
        than = cac_phan[i + 1].strip() if i + 1 < len(cac_phan) else ""
        if than:
            ket_qua.append(f"{cac_phan[i].strip()} {than}")
    return ket_qua


def _tim_dong_tieu_de(
    cac_dong: list[tuple[Any, ...]],
    *,
    so_dong_quet: int = 15,
    anh_xa_cot: dict[str, str] | None = None,
) -> tuple[int, dict[str, int]] | None:
    bang = dict(COT_EXCEL)
    if anh_xa_cot:
        bang.update({chuan_hoa_khoa_cot(k): v for k, v in anh_xa_cot.items() if v})

    tot_nhat: tuple[int, int, dict[str, int]] | None = None
    for chi_so, dong in enumerate(cac_dong[:so_dong_quet]):
        vi_tri: dict[str, int] = {}
        for cot, o in enumerate(dong):
            truong = bang.get(chuan_hoa_khoa_cot(o))
            if truong and truong not in vi_tri:
                vi_tri[truong] = cot
        if "noi_dung" in vi_tri and (tot_nhat is None or len(vi_tri) > tot_nhat[0]):
            tot_nhat = (len(vi_tri), chi_so, vi_tri)
    return (tot_nhat[1], tot_nhat[2]) if tot_nhat is not None else None


def _kiem_tra_va_gan_nhom(
    ban_ghi_tho: list[dict[str, Any]],
    loi: list[str],
) -> list[dict[str, Any]]:
    """Kiểm tra tính nhất quán nhóm Cha–Con (cùng MaNhom) và gắn ngữ cảnh Cha vào ý Con."""
    if not any(bg.get("ma_nhom") for bg in ban_ghi_tho):
        return ban_ghi_tho

    nhom_map: dict[str, list[dict[str, Any]]] = {}
    for bg in ban_ghi_tho:
        ma = str(bg.get("ma_nhom") or "").strip()
        if ma:
            nhom_map.setdefault(ma.upper(), []).append(bg)

    nhom_hop_le: dict[str, list[dict[str, Any]]] = {}
    for khoa, dong_nhom in nhom_map.items():
        ma_goc = str(dong_nhom[0]["ma_nhom"])
        cac_cha: list[dict[str, Any]] = []
        cac_con: list[dict[str, Any]] = []
        co_loi_nhom = False
        for dong in dong_nhom:
            la_loai_cha = dong["loai_cau"] in LOAI_CAU_CHA
            co_thu_tu = dong.get("thu_tu_y") is not None
            if la_loai_cha and co_thu_tu:
                loi.append(
                    f"Nhóm '{ma_goc}' ({dong['nguon']}): dòng đề dẫn Cha không được có ThuTuY."
                )
                co_loi_nhom = True
                continue
            if la_loai_cha or not co_thu_tu:
                cac_cha.append(dong)
            else:
                cac_con.append(dong)

        if co_loi_nhom:
            continue
        if len(cac_cha) == 0:
            loi.append(f"Nhóm '{ma_goc}': thiếu dòng đề dẫn Cha.")
            continue
        if len(cac_cha) > 1:
            loi.append(f"Nhóm '{ma_goc}': có nhiều hơn 1 dòng đề dẫn Cha.")
            continue
        if not cac_con:
            loi.append(f"Nhóm '{ma_goc}': dòng đề dẫn Cha chưa có ý con nào.")
            continue

        thu_tu_da_thay: set[int] = set()
        bi_trung_tt = False
        for con in cac_con:
            tt = int(con["thu_tu_y"])
            if tt in thu_tu_da_thay:
                loi.append(f"Nhóm '{ma_goc}': bị trùng thứ tự ý ({tt}).")
                bi_trung_tt = True
                break
            thu_tu_da_thay.add(tt)
        if bi_trung_tt:
            continue

        tap_loai_con = {con["loai_cau"] for con in cac_con}
        if len(tap_loai_con) > 1:
            loi.append(
                f"Nhóm '{ma_goc}': không được trộn lẫn câu MCQ và ESSAY trong cùng một nhóm."
            )
            continue

        loai_con = next(iter(tap_loai_con))
        loai_cha_suy = "GROUP_MCQ" if loai_con == "MCQ" else "GROUP_ESSAY"
        cha = dict(cac_cha[0])
        if cha["loai_cau"] in LOAI_CAU_CHA and cha["loai_cau"] != loai_cha_suy:
            loi.append(
                f"Nhóm '{ma_goc}': loại Cha ({cha['loai_cau']}) không khớp với loại ý con ({loai_con})."
            )
            continue
        cha["loai_cau"] = loai_cha_suy
        kieu_ht = str(cha.get("kieu_hien_thi") or "")
        if loai_cha_suy != "GROUP_ESSAY":
            kieu_ht = ""
            cha.pop("kieu_hien_thi", None)
        elif kieu_ht:
            cha["kieu_hien_thi"] = kieu_ht

        con_da_gan: list[dict[str, Any]] = []
        for con in sorted(cac_con, key=lambda c: int(c["thu_tu_y"])):
            con_moi = dict(con)
            con_moi["noi_dung_cha"] = cha["noi_dung"]
            con_moi["loai_nhom"] = loai_cha_suy
            if kieu_ht:
                con_moi["kieu_hien_thi"] = kieu_ht
            con_da_gan.append(con_moi)

        nhom_hop_le[khoa] = [cha, *con_da_gan]

    ket_qua: list[dict[str, Any]] = []
    da_xuat_nhom: set[str] = set()
    for bg in ban_ghi_tho:
        ma = str(bg.get("ma_nhom") or "").strip()
        if not ma:
            ket_qua.append(bg)
            continue
        khoa = ma.upper()
        if khoa in nhom_hop_le and khoa not in da_xuat_nhom:
            da_xuat_nhom.add(khoa)
            ket_qua.extend(nhom_hop_le[khoa])
    return ket_qua


def _doc_bang_du_lieu(
    cac_dong: list[tuple[Any, ...]],
    vi_tri_tieu_de: int,
    vi_tri_cot: dict[str, int],
    *,
    tien_to_nguon: str,
) -> tuple[list[dict[str, Any]], list[str]]:
    def _lay(dong: tuple[Any, ...], ten: str) -> str:
        idx = vi_tri_cot.get(ten)
        return o_thanh_chuoi(dong[idx]) if idx is not None and idx < len(dong) else ""

    ket_qua: list[dict[str, Any]] = []
    loi: list[str] = []
    for so_dong, dong in enumerate(cac_dong[vi_tri_tieu_de + 1 :], start=vi_tri_tieu_de + 2):
        if not any(o_thanh_chuoi(o) for o in dong):
            continue
        noi_dung = _lay(dong, "noi_dung")
        if not noi_dung:
            loi.append(f"Dòng {so_dong}: thiếu nội dung câu hỏi.")
            continue

        ma_nhom = _lay(dong, "ma_nhom")
        loai_cau_tho = _lay(dong, "loai_cau")
        try:
            thu_tu_y = chuan_hoa_thu_tu_y(_lay(dong, "thu_tu_y"))
            trong_so = chuan_hoa_trong_so(_lay(dong, "trong_so"))
            kieu_hien_thi = chuan_hoa_kieu_hien_thi(_lay(dong, "kieu_hien_thi"), loai_cau_tho)
        except ValueError as err:
            loi.append(f"Dòng {so_dong}: {err}")
            continue

        if not ma_nhom and thu_tu_y is not None:
            loi.append(f"Dòng {so_dong}: có ThuTuY ({thu_tu_y}) nhưng thiếu MaNhom.")
            continue

        ban_ghi = _tao_ban_ghi(
            f"{tien_to_nguon}_dong_{so_dong}",
            noi_dung,
            {nhan: _lay(dong, nhan) for nhan in CAC_LUA_CHON},
            chuong=_lay(dong, "chuong"),
            bloom=_lay(dong, "bloom"),
            clo=_lay(dong, "clo"),
            muc_do_van_dung=_lay(dong, "muc_do_van_dung"),
            loai_cau_tho=loai_cau_tho,
            dap_an=_lay(dong, "dap_an"),
            ma_nhom=ma_nhom,
            thu_tu_y=thu_tu_y,
            trong_so=trong_so,
            kieu_hien_thi=kieu_hien_thi,
        )
        if not ma_nhom and ban_ghi["loai_cau"] in LOAI_CAU_CHA:
            loi.append(
                f"Dòng {so_dong}: loại câu {ban_ghi['loai_cau']} bắt buộc phải có MaNhom."
            )
            continue
        ket_qua.append(ban_ghi)
    return _kiem_tra_va_gan_nhom(ket_qua, loi), loi


def _gom_khoi_cau_word(cac_dong: list[str]) -> list[tuple[str, list[str]]]:
    cac_khoi: list[tuple[str, list[str]]] = []
    so_cau: str | None = None
    dem: list[str] = []
    for dong in cac_dong:
        if khop := _MAU_CAU.match(dong):
            if so_cau is not None:
                cac_khoi.append((so_cau, dem))
            so_cau = khop.group(1)
            du = khop.group(2).strip()
            dem = [du] if du else []
        elif so_cau is not None:
            dem.append(dong)
    if so_cau is not None:
        cac_khoi.append((so_cau, dem))
    return cac_khoi


def _phan_tich_khoi_word(ma_cau: str, dong_cau: list[str]) -> tuple[dict[str, Any] | None, str | None]:
    dong_de: list[str] = []
    dong_dap_an: list[str] = []
    lua_chon = {nhan: "" for nhan in CAC_LUA_CHON}
    da_sao = ""
    dang_doc_dap_an = False

    for dong in dong_cau:
        if khop_da := _MAU_DAP_AN.match(dong):
            dang_doc_dap_an = True
            phan = khop_da.group(1).strip()
            if phan:
                dong_dap_an.append(phan)
            continue
        if dang_doc_dap_an:
            dong_dap_an.append(dong)
            continue
        for doan in _tach_dong_lua_chon(dong):
            if khop_lc := _MAU_LUA_CHON.match(doan):
                ky_tu = khop_lc.group(2)
                lua_chon[ky_tu] = khop_lc.group(4).strip()
                if (khop_lc.group(1) or khop_lc.group(3)) and not da_sao:
                    da_sao = ky_tu
            else:
                dong_de.append(doan)

    dap_an = "\n".join(dong_dap_an).strip()

    van_de = "\n".join(dong_de)
    the = {"chuong": "", "bloom": "", "clo": "", "loai": ""}
    for khoa_tho, gia_tri in _MAU_THE.findall(van_de):
        khoa = bo_dau_thuong(khoa_tho)
        if khoa in the:
            the[khoa] = gia_tri.strip()
    noi_dung = _MAU_THE.sub("", van_de).strip()
    if not noi_dung:
        return None, f"Câu {ma_cau}: thiếu nội dung câu hỏi."

    return _tao_ban_ghi(
        f"word_cau_{ma_cau}",
        noi_dung,
        lua_chon,
        chuong=the["chuong"],
        bloom=the["bloom"],
        clo=the["clo"],
        loai_cau_tho=the["loai"],
        dap_an=dap_an or da_sao,
    ), None


def doc_excel_upload(
    du_lieu: bytes | BinaryIO,
    *,
    ten_sheet: str | None = None,
    anh_xa_cot: dict[str, str] | None = None,
) -> tuple[list[dict[str, Any]], list[str]]:
    """Đọc file .xlsx tải lên; tự dò đúng sheet và dòng tiêu đề cột."""
    stream = _thanh_stream(du_lieu)
    try:
        wb = openpyxl.load_workbook(stream, read_only=True, data_only=True)
    except _LOI_MO_EXCEL as err:
        raise ValueError(f"Không thể đọc file Excel (file hỏng hoặc sai định dạng .xlsx): {err}") from err

    try:
        if ten_sheet:
            if ten_sheet not in wb.sheetnames:
                return [], [f"Không tìm thấy sheet '{ten_sheet}' trong file Excel."]
            cac_sheet = [wb[ten_sheet]]
        else:
            cac_sheet = list(wb.worksheets)

        duoc_chon: tuple[int, int, dict[str, int], list[tuple[Any, ...]]] | None = None
        co_du_lieu = False
        for trang in cac_sheet:
            cac_dong = list(trang.iter_rows(values_only=True))
            co_du_lieu = co_du_lieu or bool(cac_dong)
            tim = _tim_dong_tieu_de(cac_dong, anh_xa_cot=anh_xa_cot)
            if tim is not None and (duoc_chon is None or len(tim[1]) > duoc_chon[0]):
                duoc_chon = (len(tim[1]), tim[0], tim[1], cac_dong)
    finally:
        wb.close()

    if not co_du_lieu:
        return [], ["File Excel rỗng."]
    if duoc_chon is None:
        return [], ["Không tìm thấy cột nội dung câu hỏi trong 15 dòng đầu của các sheet Excel."]

    ket_qua, loi = _doc_bang_du_lieu(duoc_chon[3], duoc_chon[1], duoc_chon[2], tien_to_nguon="excel")
    if not ket_qua and not loi:
        return [], ["Không tìm thấy dòng câu hỏi nào bên dưới dòng tiêu đề Excel."]
    return ket_qua, loi


def doc_word_upload(
    du_lieu: bytes | BinaryIO,
    *,
    anh_xa_cot: dict[str, str] | None = None,
) -> tuple[list[dict[str, Any]], list[str]]:
    """Đọc file .docx: hỗ trợ bảng có dòng tiêu đề và đoạn văn Câu N: / A. B. C. D. / Đáp án:."""
    from docx import Document
    from docx.opc.exceptions import PackageNotFoundError

    stream = _thanh_stream(du_lieu)
    loi_mo_word: tuple[type[Exception], ...] = (PackageNotFoundError, *_LOI_DOC_FILE)
    try:
        tai_lieu = Document(stream)
    except loi_mo_word as err:
        raise ValueError(f"Không thể đọc file Word (file hỏng hoặc sai định dạng .docx): {err}") from err

    ket_qua: list[dict[str, Any]] = []
    loi: list[str] = []
    for stt_bang, bang in enumerate(tai_lieu.tables, start=1):
        cac_dong = [tuple(o.text.strip() for o in hang.cells) for hang in bang.rows]
        if tim := _tim_dong_tieu_de(cac_dong, so_dong_quet=5, anh_xa_cot=anh_xa_cot):
            kq_b, loi_b = _doc_bang_du_lieu(cac_dong, tim[0], tim[1], tien_to_nguon=f"word_bang_{stt_bang}")
            ket_qua.extend(kq_b)
            loi.extend(loi_b)

    cac_dong_van = [
        dong.strip() for doan in tai_lieu.paragraphs for dong in doan.text.splitlines() if dong.strip()
    ]
    for ma_cau, dong_cau in _gom_khoi_cau_word(cac_dong_van):
        ban_ghi, bao_loi = _phan_tich_khoi_word(ma_cau, dong_cau)
        if ban_ghi is not None:
            ket_qua.append(ban_ghi)
        elif bao_loi is not None:
            loi.append(bao_loi)

    if not ket_qua and not loi:
        return [], ["Không tìm thấy câu hỏi nào trong file Word (cần theo mẫu 'Câu 1: ...' hoặc bảng có cột 'Nội dung')."]
    return ket_qua, loi


def doc_file_client(
    du_lieu: bytes | BinaryIO,
    ten_file: str,
    *,
    ten_sheet: str | None = None,
    anh_xa_cot: dict[str, str] | None = None,
) -> tuple[list[dict[str, Any]], list[str]]:
    """Cổng đọc chung cho file client tải lên (.xlsx hoặc .docx)."""
    duoi = Path(ten_file).suffix.lower()
    if duoi == ".xlsx":
        return doc_excel_upload(du_lieu, ten_sheet=ten_sheet, anh_xa_cot=anh_xa_cot)
    if duoi == ".docx":
        return doc_word_upload(du_lieu, anh_xa_cot=anh_xa_cot)
    if duoi == ".xlsm":
        raise ValueError("Không hỗ trợ file Excel chứa macro (.xlsm). Hãy lưu thành .xlsx.")
    if duoi == ".doc":
        raise ValueError("Không hỗ trợ file Word cũ (.doc). Hãy lưu thành .docx.")
    raise ValueError(f"Chỉ hỗ trợ file .xlsx hoặc .docx (nhận được: {duoi or 'không rõ'}).")