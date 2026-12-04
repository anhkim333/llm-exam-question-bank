from __future__ import annotations

import io
import re
import unicodedata
from pathlib import Path
from typing import Any, BinaryIO

import openpyxl

CAC_LUA_CHON: tuple[str, ...] = ("A", "B", "C", "D")

COT_EXCEL: dict[str, str] = {
    "noidung": "noi_dung",
    "noidungcauhoi": "noi_dung",
    "cauhoi": "noi_dung",
    "chuong": "chuong",
    "chude": "chuong",
    "bloom": "bloom",
    "mucdobloom": "bloom",
    "mucdo": "bloom",
    "clo": "clo",
    "chuandaura": "clo",
    "mucdovandung": "muc_do_van_dung",
    "dokho": "muc_do_van_dung",
    "loaicau": "loai_cau",
    "loai": "loai_cau",
    "a": "A",
    "b": "B",
    "c": "C",
    "d": "D",
    "dapan": "dap_an",
    "dapandung": "dap_an",
}

_RE_CAU = re.compile(r"^(?:câu|cau|bài|bai)\s*(\d+)\s*[:.)]\s*(.*)$", re.IGNORECASE)
_RE_LC = re.compile(r"^([A-Da-d])\s*[.)]\s*(.+)$")
_RE_DA = re.compile(r"^(?:đáp\s*án|dap\s*an)(?:\s*đúng|\s*dung)?\s*[:=-]\s*(.+)$", re.IGNORECASE)
_RE_THE = re.compile(r"\[(chương|chuong|bloom|clo)\s*[:=]\s*([^\]]+)\]", re.IGNORECASE)


def _chuan_hoa_cot(ten: Any) -> str:
    s = str(ten or "").strip().replace("đ", "d").replace("Đ", "D")
    s = "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn")
    return re.sub(r"[^a-z0-9]+", "", s.lower())


def _o_thanh_chuoi(gia_tri: Any) -> str:
    """Chuyển ô Excel thành chuỗi sạch; ép số thực nguyên (1.0, 2.0) về '1', '2'."""
    if gia_tri is None:
        return ""
    if isinstance(gia_tri, float) and gia_tri.is_integer():
        return str(int(gia_tri))
    return str(gia_tri).strip()


def _thanh_stream(du_lieu: bytes | BinaryIO) -> BinaryIO:
    if isinstance(du_lieu, bytes):
        return io.BytesIO(du_lieu)
    du_lieu.seek(0)
    return du_lieu


def doc_excel_upload(du_lieu: bytes | BinaryIO) -> tuple[list[dict[str, Any]], list[str]]:
    """Đọc file .xlsx client tải lên theo tên cột ở dòng tiêu đề."""
    wb = openpyxl.load_workbook(_thanh_stream(du_lieu), read_only=True, data_only=True)
    try:
        rows = list(wb.worksheets[0].iter_rows(values_only=True))
    finally:
        wb.close()

    if not rows:
        return [], ["File Excel rỗng."]

    vi_tri: dict[str, int] = {}
    for idx, cell in enumerate(rows[0]):
        truong = COT_EXCEL.get(_chuan_hoa_cot(cell))
        if truong and truong not in vi_tri:
            vi_tri[truong] = idx

    if "noi_dung" not in vi_tri:
        return [], ["File Excel thiếu cột 'NoiDung' (hoặc 'Nội dung')."]

    def _lay(row: tuple[Any, ...], ten: str) -> str:
        i = vi_tri.get(ten)
        return _o_thanh_chuoi(row[i]) if i is not None and i < len(row) else ""

    ket_qua: list[dict[str, Any]] = []
    loi: list[str] = []
    for so_dong, row in enumerate(rows[1:], start=2):
        if not any(_o_thanh_chuoi(c) for c in row):
            continue
        noi_dung = _lay(row, "noi_dung")
        if not noi_dung:
            loi.append(f"Dòng {so_dong}: thiếu nội dung câu hỏi.")
            continue
        lua_chon = {k: _lay(row, k) for k in CAC_LUA_CHON}
        loai_cau = _lay(row, "loai_cau").upper() or ("MCQ" if any(lua_chon.values()) else "ESSAY")
        ket_qua.append({
            "nguon": f"excel_dong_{so_dong}",
            "noi_dung": noi_dung,
            "chuong": _lay(row, "chuong"),
            "bloom": _lay(row, "bloom"),
            "clo": _lay(row, "clo"),
            "muc_do_van_dung": _lay(row, "muc_do_van_dung"),
            "loai_cau": loai_cau,
            "lua_chon": lua_chon,
            "dap_an": _lay(row, "dap_an"),
        })
    return ket_qua, loi


def doc_word_upload(du_lieu: bytes | BinaryIO) -> tuple[list[dict[str, Any]], list[str]]:
    """Đọc file .docx client tải lên theo mẫu: Câu N: ... / A. B. C. D. / Đáp án: ..."""
    from docx import Document

    doc = Document(_thanh_stream(du_lieu))
    lines = [line.strip() for p in doc.paragraphs for line in p.text.splitlines() if line.strip()]

    khoi: list[tuple[str, list[str]]] = []
    so_cau: str | None = None
    buf: list[str] = []
    for line in lines:
        if m := _RE_CAU.match(line):
            if so_cau is not None:
                khoi.append((so_cau, buf))
            so_cau = m.group(1)
            du = m.group(2).strip()
            buf = [du] if du else []
        elif so_cau is not None:
            buf.append(line)
    if so_cau is not None:
        khoi.append((so_cau, buf))

    if not khoi:
        return [], ["Không tìm thấy câu hỏi nào theo mẫu 'Câu 1: ...' trong file Word."]

    ket_qua: list[dict[str, Any]] = []
    loi: list[str] = []
    for stt, dong_cau in khoi:
        de_lines: list[str] = []
        lua_chon = {k: "" for k in CAC_LUA_CHON}
        dap_an = ""
        for line in dong_cau:
            if m_da := _RE_DA.match(line):
                dap_an = m_da.group(1).strip()
            elif m_lc := _RE_LC.match(line):
                lua_chon[m_lc.group(1).upper()] = m_lc.group(2).strip()
            else:
                de_lines.append(line)

        de_text = "\n".join(de_lines)
        meta = {"chuong": "", "bloom": "", "clo": ""}
        for k, v in _RE_THE.findall(de_text):
            khoa = "chuong" if k.lower() in ("chương", "chuong") else k.lower()
            meta[khoa] = v.strip()
        noi_dung = _RE_THE.sub("", de_text).strip()

        if not noi_dung:
            loi.append(f"Câu {stt}: thiếu nội dung câu hỏi.")
            continue

        ket_qua.append({
            "nguon": f"word_cau_{stt}",
            "noi_dung": noi_dung,
            "chuong": meta["chuong"],
            "bloom": meta["bloom"],
            "clo": meta["clo"],
            "muc_do_van_dung": "",
            "loai_cau": "MCQ" if any(lua_chon.values()) else "ESSAY",
            "lua_chon": lua_chon,
            "dap_an": dap_an,
        })
    return ket_qua, loi


def doc_file_client(du_lieu: bytes | BinaryIO, ten_file: str) -> tuple[list[dict[str, Any]], list[str]]:
    """Cổng đọc chung cho file client tải lên (.xlsx hoặc .docx)."""
    duoi = Path(ten_file).suffix.lower()
    if duoi == ".xlsx":
        return doc_excel_upload(du_lieu)
    if duoi == ".docx":
        return doc_word_upload(du_lieu)
    if duoi == ".xlsm":
        raise ValueError("Không hỗ trợ file Excel chứa macro (.xlsm). Hãy lưu thành .xlsx.")
    if duoi == ".doc":
        raise ValueError("Không hỗ trợ file Word cũ (.doc). Hãy lưu thành .docx.")
    raise ValueError(f"Chỉ hỗ trợ file .xlsx hoặc .docx (nhận được: {duoi or 'không rõ'}).")