from __future__ import annotations

import io
import re
import zipfile
from collections.abc import Mapping, Sequence
from typing import Any

from docx import Document
from docx.enum.table import WD_ALIGN_VERTICAL, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt

from core.clean import CAC_LUA_CHON

FONT_MAC_DINH = "Times New Roman"
TEN_TRUONG_MAC_DINH = "TRƯỜNG ĐẠI HỌC KINH TẾ - KỸ THUẬT CÔNG NGHIỆP"
TEN_KHOA_MAC_DINH = "KHOA CÔNG NGHỆ THÔNG TIN"
_GACH_NGANG_NGAN = "──────────────"
_DO_RONG_COT_TIEU_DE_CM = (8.25, 8.95)
_SO_CAU_MOI_BANG_MCQ = 10
_DO_RONG_COT_NHAN_MCQ_CM = 2.2
_DO_RONG_COT_CAU_MCQ_CM = 1.5


def _lay(doi_tuong: Any, khoa: str, mac_dinh: Any = "") -> Any:
    if isinstance(doi_tuong, Mapping):
        val = doi_tuong.get(khoa, mac_dinh)
        return mac_dinh if val is None else val
    val = getattr(doi_tuong, khoa, mac_dinh)
    return mac_dinh if val is None else val


def _lay_truong_cau(cau: Any, khoa: str, mac_dinh: Any = "") -> Any:
    val = _lay(cau, khoa, None)
    if val not in (None, "", {}):
        return val
    dap_an = _lay(cau, "dap_an", None)
    if isinstance(dap_an, Mapping):
        nested = dap_an.get(khoa, mac_dinh)
        return mac_dinh if nested is None else nested
    return mac_dinh


_MAU_XML_CAM = re.compile(r"[\x00-\x08\x0e-\x1f\x7f\ud800-\udfff\ufffe\uffff]")


def _sach_xml(van_ban: Any) -> str:
    """Loại ký tự điều khiển không hợp lệ XML 1.0 trước khi ghi vào python-docx."""
    chuoi = "" if van_ban is None else str(van_ban)
    chuoi = chuoi.replace("\x0b", "\n").replace("\x0c", "\n")
    return _MAU_XML_CAM.sub("", chuoi)


def an_toan_ten_file(chuoi: str) -> str:
    sach = re.sub(r"[^A-Za-z0-9_-]+", "_", chuoi.strip()).strip("_")
    return sach or "de_thi"


def _dat_font_run(
    run: Any, *, co_chu: float = 12, dam: bool = False, nghieng: bool = False
) -> None:
    run.bold = dam
    run.italic = nghieng
    run.font.name = FONT_MAC_DINH
    run.font.size = Pt(co_chu)
    rpr = run._element.get_or_add_rPr()
    rfonts = rpr.find(qn("w:rFonts"))
    if rfonts is None:
        rfonts = OxmlElement("w:rFonts")
        rpr.insert(0, rfonts)
    for thuoc_tinh in ("w:ascii", "w:hAnsi", "w:eastAsia", "w:cs"):
        rfonts.set(qn(thuoc_tinh), FONT_MAC_DINH)


def _them_run(
    doan: Any,
    van_ban: Any,
    *,
    co_chu: float = 12,
    dam: bool = False,
    nghieng: bool = False,
) -> Any:
    run = doan.add_run(_sach_xml(van_ban))
    _dat_font_run(run, co_chu=co_chu, dam=dam, nghieng=nghieng)
    return run


def _them_doan(
    doc: Any,
    van_ban: str = "",
    *,
    co_chu: float = 12,
    dam: bool = False,
    nghieng: bool = False,
    can_le: Any = WD_ALIGN_PARAGRAPH.LEFT,
    khoang_truoc: float = 0.0,
    khoang_sau: float = 4.0,
) -> Any:
    p = doc.add_paragraph()
    p.alignment = can_le
    p.paragraph_format.space_before = Pt(khoang_truoc)
    p.paragraph_format.space_after = Pt(khoang_sau)
    if van_ban:
        _them_run(p, van_ban, co_chu=co_chu, dam=dam, nghieng=nghieng)
    return p


def _ghi_o_bang(o: Any, van_ban: str, *, co_chu: float = 11, dam: bool = False) -> None:
    p = o.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(0.0)
    p.paragraph_format.space_after = Pt(0.0)
    _them_run(p, van_ban, co_chu=co_chu, dam=dam)


def _tao_tai_lieu_a4() -> Any:
    doc = Document()
    for section in doc.sections:
        section.page_width = Cm(21.0)
        section.page_height = Cm(29.7)
        section.top_margin = Cm(1.8)
        section.bottom_margin = Cm(1.8)
        section.left_margin = Cm(2.0)
        section.right_margin = Cm(1.8)
    return doc


def _dat_vien_bang(bang: Any, *, vien_duoi: bool = False) -> None:
    borders = OxmlElement("w:tblBorders")
    for canh in ("top", "left", "bottom", "right", "insideH", "insideV"):
        el = OxmlElement(f"w:{canh}")
        if canh == "bottom" and vien_duoi:
            el.set(qn("w:val"), "single")
            el.set(qn("w:sz"), "6")
            el.set(qn("w:color"), "000000")
        else:
            el.set(qn("w:val"), "none")
        borders.append(el)
    bang._tbl.tblPr.append(borders)


def _tach_dong_ten_truong(ten_truong: str) -> tuple[str, ...]:
    sach = " ".join(_sach_xml(ten_truong).strip().upper().split())
    if not sach:
        return ()
    tien_to = "TRƯỜNG ĐẠI HỌC "
    if sach.startswith(tien_to):
        phan_sau = sach[len(tien_to) :].strip()
        if phan_sau:
            return ("TRƯỜNG ĐẠI HỌC", phan_sau)
    return (sach,)


def _dat_bo_cuc_bang_co_dinh(bang: Any, do_rong_cm: tuple[float, ...]) -> None:
    bang.autofit = False
    tbl_pr = bang._tbl.tblPr
    tong_dxa = sum(round(w * 1440 / 2.54) for w in do_rong_cm)
    tbl_w = tbl_pr.find(qn("w:tblW"))
    if tbl_w is None:
        tbl_w = OxmlElement("w:tblW")
        tbl_pr.append(tbl_w)
    tbl_w.set(qn("w:w"), str(tong_dxa))
    tbl_w.set(qn("w:type"), "dxa")

    layout = tbl_pr.find(qn("w:tblLayout"))
    if layout is None:
        layout = OxmlElement("w:tblLayout")
        tbl_pr.append(layout)
    layout.set(qn("w:type"), "fixed")

    for idx, rong_cm in enumerate(do_rong_cm):
        bang.columns[idx].width = Cm(rong_cm)
        for row in bang.rows:
            cell = row.cells[idx]
            cell.width = Cm(rong_cm)
            tc_pr = cell._tc.get_or_add_tcPr()
            tc_w = tc_pr.find(qn("w:tcW"))
            if tc_w is None:
                tc_w = OxmlElement("w:tcW")
                tc_pr.append(tc_w)
            tc_w.set(qn("w:w"), str(round(rong_cm * 1440 / 2.54)))
            tc_w.set(qn("w:type"), "dxa")


def _them_truong_word(doan: Any, ma_truong: str, *, co_chu: float = 11) -> None:
    r_begin = doan.add_run()
    _dat_font_run(r_begin, co_chu=co_chu)
    fld_begin = OxmlElement("w:fldChar")
    fld_begin.set(qn("w:fldCharType"), "begin")
    r_begin._r.append(fld_begin)

    r_instr = doan.add_run()
    _dat_font_run(r_instr, co_chu=co_chu)
    instr = OxmlElement("w:instrText")
    instr.set(qn("xml:space"), "preserve")
    instr.text = f" {ma_truong} "
    r_instr._r.append(instr)

    r_sep = doan.add_run()
    _dat_font_run(r_sep, co_chu=co_chu)
    fld_sep = OxmlElement("w:fldChar")
    fld_sep.set(qn("w:fldCharType"), "separate")
    r_sep._r.append(fld_sep)

    _them_run(doan, "1", co_chu=co_chu)

    r_end = doan.add_run()
    _dat_font_run(r_end, co_chu=co_chu)
    fld_end = OxmlElement("w:fldChar")
    fld_end.set(qn("w:fldCharType"), "end")
    r_end._r.append(fld_end)


def _bat_tu_cap_nhat_truong(doc: Any) -> None:
    settings_el = doc.settings.element
    upd = settings_el.find(qn("w:updateFields"))
    if upd is None:
        upd = OxmlElement("w:updateFields")
        settings_el.append(upd)
    upd.set(qn("w:val"), "true")


def _ve_khung_tieu_de_uneti(
    doc: Any,
    *,
    tieu_de: str,
    ma_mon_hoc: str,
    ten_mon_hoc: str,
    thoi_gian_lam_bai: int,
    ma_de: str,
    ten_truong: str,
    ten_khoa: str,
    la_dap_an: bool,
) -> None:
    _bat_tu_cap_nhat_truong(doc)

    bang = doc.add_table(rows=1, cols=2)
    bang.alignment = WD_TABLE_ALIGNMENT.CENTER
    _dat_vien_bang(bang, vien_duoi=False)
    _dat_bo_cuc_bang_co_dinh(bang, _DO_RONG_COT_TIEU_DE_CM)

    p_trai = bang.rows[0].cells[0].paragraphs[0]
    p_trai.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_trai.paragraph_format.space_after = Pt(2.0)
    cac_dong_truong = _tach_dong_ten_truong(ten_truong)
    if cac_dong_truong:
        _them_run(p_trai, "\n".join(cac_dong_truong) + "\n", co_chu=11, dam=True)
    _them_run(p_trai, f"{_GACH_NGANG_NGAN}\n", co_chu=11)
    khoa_hien_thi = _sach_xml(ten_khoa).strip().upper()
    if khoa_hien_thi:
        _them_run(p_trai, khoa_hien_thi, co_chu=11, dam=True)

    p_phai = bang.rows[0].cells[1].paragraphs[0]
    p_phai.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_phai.paragraph_format.space_after = Pt(2.0)
    nhan_loai = "ĐÁP ÁN & HƯỚNG DẪN CHẤM" if la_dap_an else "ĐỀ THI HẾT HỌC PHẦN"
    _them_run(p_phai, f"{nhan_loai}\n", co_chu=12, dam=True)

    ten_hoc_phan = (
        _sach_xml(ten_mon_hoc).strip()
        or _sach_xml(ma_mon_hoc).strip()
        or _sach_xml(tieu_de).strip()
    ).upper()
    if ten_hoc_phan:
        _them_run(p_phai, f"{ten_hoc_phan}\n", co_chu=11, dam=True)
    _them_run(p_phai, "Hệ đào tạo: ĐẠI HỌC\n", co_chu=11, dam=True)
    _them_run(
        p_phai,
        f"Thời gian làm bài: {thoi_gian_lam_bai} phút, không kể thời gian phát đề\n",
        co_chu=11,
    )
    nhan_so_trang = "Đáp án" if la_dap_an else "Đề thi"
    _them_run(p_phai, f"{nhan_so_trang} gồm ", co_chu=11)
    _them_truong_word(p_phai, "NUMPAGES", co_chu=11)
    _them_run(p_phai, " trang\n", co_chu=11)
    _them_run(p_phai, _GACH_NGANG_NGAN, co_chu=11)

    ma_de_sach = _sach_xml(ma_de).strip()
    if ma_de_sach:
        _them_doan(
            doc,
            f"ĐỀ SỐ {ma_de_sach}",
            co_chu=13,
            dam=True,
            can_le=WD_ALIGN_PARAGRAPH.CENTER,
            khoang_truoc=6.0,
            khoang_sau=6.0,
        )


def _ve_khung_chu_ky_uneti(doc: Any) -> None:
    _them_doan(doc, "", khoang_sau=4.0)
    bang = doc.add_table(rows=1, cols=2)
    bang.alignment = WD_TABLE_ALIGNMENT.CENTER
    _dat_vien_bang(bang, vien_duoi=False)

    p_trai = bang.rows[0].cells[0].paragraphs[0]
    p_trai.alignment = WD_ALIGN_PARAGRAPH.CENTER
    _them_run(p_trai, "DUYỆT ĐỀ (KHOA / BỘ MÔN)\n", co_chu=11, dam=True)
    _them_run(p_trai, "(Ký và ghi rõ họ tên)", co_chu=10, nghieng=True)

    p_phai = bang.rows[0].cells[1].paragraphs[0]
    p_phai.alignment = WD_ALIGN_PARAGRAPH.CENTER
    _them_run(p_phai, "GIẢNG VIÊN RA ĐỀ\n", co_chu=11, dam=True)
    _them_run(p_phai, "(Ký và ghi rõ họ tên)", co_chu=10, nghieng=True)


def _tach_nhom_cau(cac_cau: Sequence[Any]) -> tuple[list[Any], list[Any]]:
    mcq: list[Any] = []
    essay: list[Any] = []
    for cau in cac_cau:
        loai = str(_lay_truong_cau(cau, "loai_cau", "ESSAY")).strip().upper()
        (mcq if loai == "MCQ" else essay).append(cau)
    return mcq, essay


def _tong_diem_nhom(cac_cau: Sequence[Any]) -> float:
    tong = 0.0
    for cau in cac_cau:
        try:
            tong += float(_lay(cau, "diem", 0.0) or 0.0)
        except (TypeError, ValueError):
            continue
    return round(tong, 2)


def _dinh_dang_diem(diem: Any) -> str:
    try:
        so = float(diem)
    except (TypeError, ValueError):
        return ""
    return f" ({so:g} điểm)" if so > 0 else ""


def _nhan_y_con(chi_so: int) -> str:
    return chr(ord("a") + chi_so) if 0 <= chi_so < 26 else f"y{chi_so + 1}"


def _la_tu_luan_chum(ds_cau: Sequence[Any]) -> bool:
    return any(
        str(_lay_truong_cau(cau, "kieu_hien_thi", "")).strip().lower() == "chum"
        for cau in ds_cau
    )


def _dat_style_khung_ngu_lieu(bang: Any) -> None:
    """Định dạng bảng 1 ô cho khối ngữ liệu câu chùm: nền xám nhạt, viền trái đậm, chống tách trang."""
    tbl_pr = bang._tbl.tblPr
    borders = OxmlElement("w:tblBorders")
    cau_hinh_vien = {
        "top": ("single", "4", "CBD5E1"),
        "left": ("single", "20", "1E3A5F"),
        "bottom": ("single", "4", "CBD5E1"),
        "right": ("single", "4", "CBD5E1"),
        "insideH": ("none", None, None),
        "insideV": ("none", None, None),
    }
    for canh, (val, sz, color) in cau_hinh_vien.items():
        el = OxmlElement(f"w:{canh}")
        el.set(qn("w:val"), val)
        if sz is not None:
            el.set(qn("w:sz"), sz)
        if color is not None:
            el.set(qn("w:color"), color)
        borders.append(el)
    tbl_pr.append(borders)

    row = bang.rows[0]
    tr_pr = row._tr.get_or_add_trPr()
    tr_pr.append(OxmlElement("w:cantSplit"))

    tc_pr = row.cells[0]._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), "F3F4F6")
    tc_pr.append(shd)

    tc_mar = OxmlElement("w:tcMar")
    for canh, dxa in (("top", "110"), ("left", "180"), ("bottom", "110"), ("right", "140")):
        mar_el = OxmlElement(f"w:{canh}")
        mar_el.set(qn("w:w"), dxa)
        mar_el.set(qn("w:type"), "dxa")
        tc_mar.append(mar_el)
    tc_pr.append(tc_mar)


def _ghi_ngu_lieu_chum(
    doc: Any, noi_dung_cha: str, bat_dau: int, so_cau: int
) -> None:
    if not _sach_xml(noi_dung_cha).strip():
        return
    ket_thuc = bat_dau + so_cau - 1
    nhan_dan = (
        f"Dùng ngữ liệu sau cho các câu {bat_dau}–{ket_thuc}:"
        if so_cau > 1
        else f"Dùng ngữ liệu sau cho câu {bat_dau}:"
    )
    p_dem = _them_doan(doc, "", khoang_truoc=0.0, khoang_sau=2.0)
    p_dem.paragraph_format.line_spacing = Pt(4.0)

    bang = doc.add_table(rows=1, cols=1)
    bang.alignment = WD_TABLE_ALIGNMENT.CENTER
    _dat_bo_cuc_bang_co_dinh(bang, (sum(_DO_RONG_COT_TIEU_DE_CM),))
    _dat_style_khung_ngu_lieu(bang)

    o = bang.rows[0].cells[0]
    p_tieu_de = o.paragraphs[0]
    p_tieu_de.alignment = WD_ALIGN_PARAGRAPH.LEFT
    p_tieu_de.paragraph_format.space_before = Pt(0.0)
    p_tieu_de.paragraph_format.space_after = Pt(3.0 if noi_dung_cha else 0.0)
    p_tieu_de.paragraph_format.keep_with_next = bool(noi_dung_cha)
    _them_run(p_tieu_de, nhan_dan, co_chu=12, dam=True, nghieng=False)

    if noi_dung_cha:
        p_dan = o.add_paragraph()
        p_dan.alignment = WD_ALIGN_PARAGRAPH.LEFT
        p_dan.paragraph_format.space_before = Pt(0.0)
        p_dan.paragraph_format.space_after = Pt(0.0)
        _them_run(p_dan, noi_dung_cha, co_chu=12, dam=False, nghieng=False)


def _ep_int_an_toan(gia_tri: Any) -> int | None:
    if gia_tri is None or isinstance(gia_tri, bool):
        return None
    if isinstance(gia_tri, int):
        return gia_tri
    chuoi = str(gia_tri).strip()
    if not chuoi:
        return None
    try:
        return int(chuoi)
    except ValueError:
        return None


def _khoa_sap_xep_y_con(cau: Any) -> tuple[int, int, int, int]:
    thu_tu_y = _ep_int_an_toan(_lay(cau, "thu_tu_y", None))
    ma_cau = _ep_int_an_toan(_lay(cau, "ma_cau_hoi", None))
    return (
        1 if thu_tu_y is None else 0,
        thu_tu_y if thu_tu_y is not None else 0,
        1 if ma_cau is None else 0,
        ma_cau if ma_cau is not None else 0,
    )


def _gom_khoi_xuat(cac_cau: Sequence[Any]) -> list[tuple[int | None, str, list[Any]]]:
    """Gom mọi ý con có cùng ma_cau_cha về vị trí xuất hiện đầu tiên của nhóm."""
    cac_khoi: list[tuple[int | None, str, list[Any]]] = []
    vi_tri_nhom: dict[int, int] = {}
    for cau in cac_cau:
        cha_id = _ep_int_an_toan(_lay(cau, "ma_cau_cha", None))
        noi_dung_cha = str(_lay(cau, "noi_dung_cha", "")).strip()
        if cha_id is not None and cha_id in vi_tri_nhom:
            idx = vi_tri_nhom[cha_id]
            old_id, old_nd, ds_y = cac_khoi[idx]
            ds_y.append(cau)
            if not old_nd and noi_dung_cha:
                cac_khoi[idx] = (old_id, noi_dung_cha, ds_y)
        else:
            if cha_id is not None:
                vi_tri_nhom[cha_id] = len(cac_khoi)
            cac_khoi.append((cha_id, noi_dung_cha, [cau]))

    for cha_id, _, ds_y in cac_khoi:
        if cha_id is not None and len(ds_y) > 1:
            ds_y.sort(key=_khoa_sap_xep_y_con)
    return cac_khoi


def _ghi_cau_hoi_vao_de(doc: Any, cau: Any, stt_hien_thi: int) -> None:
    diem_str = _dinh_dang_diem(_lay(cau, "diem", 0.0))
    noi_dung = str(_lay(cau, "noi_dung", "")).strip()

    p = _them_doan(doc, "", khoang_truoc=4.0, khoang_sau=2.0)
    _them_run(p, f"Câu {stt_hien_thi}{diem_str}: ", co_chu=12, dam=True)
    _them_run(p, noi_dung, co_chu=12)

    if str(_lay_truong_cau(cau, "loai_cau", "ESSAY")).strip().upper() != "MCQ":
        return

    lua_chon = _lay_truong_cau(cau, "lua_chon", {})
    if not isinstance(lua_chon, Mapping):
        return
    cac_muc = [
        (nhan, str(lua_chon.get(nhan) or "").strip())
        for nhan in CAC_LUA_CHON
        if str(lua_chon.get(nhan) or "").strip()
    ]
    if not cac_muc:
        return

    mot_dong = all(len(nd) <= 22 for _, nd in cac_muc)
    p_chung = _them_doan(doc, "", khoang_sau=3.0) if mot_dong else None
    if p_chung is not None:
        p_chung.paragraph_format.left_indent = Cm(0.5)

    for idx, (nhan, nd) in enumerate(cac_muc):
        if p_chung is not None:
            if idx > 0:
                _them_run(p_chung, "      ", co_chu=12)
            doan = p_chung
        else:
            doan = _them_doan(doc, "", khoang_sau=1.5)
            doan.paragraph_format.left_indent = Cm(0.5)
        _them_run(doan, f"{nhan}. ", co_chu=12, dam=True)
        _them_run(doan, nd, co_chu=12)


def _luu_bytes(doc: Any) -> bytes:
    bo_dem = io.BytesIO()
    doc.save(bo_dem)
    return bo_dem.getvalue()


def xuat_de_thi_docx(
    cac_cau: Sequence[Any],
    *,
    tieu_de: str = "Đề kiểm tra",
    ma_mon_hoc: str = "",
    ten_mon_hoc: str = "",
    thoi_gian_lam_bai: int = 60,
    ma_de: str = "",
    ten_truong: str = TEN_TRUONG_MAC_DINH,
    ten_khoa: str = TEN_KHOA_MAC_DINH,
) -> bytes:
    """Xuất file Word (.docx) đề thi theo biểu mẫu UNETI phát cho sinh viên (không lộ đáp án)."""
    if not cac_cau:
        raise ValueError("Danh sách câu hỏi rỗng, không thể xuất đề thi.")

    doc = _tao_tai_lieu_a4()
    _ve_khung_tieu_de_uneti(
        doc,
        tieu_de=tieu_de,
        ma_mon_hoc=ma_mon_hoc,
        ten_mon_hoc=ten_mon_hoc,
        thoi_gian_lam_bai=thoi_gian_lam_bai,
        ma_de=ma_de,
        ten_truong=ten_truong,
        ten_khoa=ten_khoa,
        la_dap_an=False,
    )

    mcq, essay = _tach_nhom_cau(cac_cau)
    co_hai_phan = bool(mcq) and bool(essay)

    if mcq:
        if co_hai_phan:
            diem_mcq = _dinh_dang_diem(_tong_diem_nhom(mcq))
            _them_doan(
                doc, f"PHẦN I. TRẮC NGHIỆM{diem_mcq}", co_chu=12, dam=True, khoang_truoc=4.0
            )
        stt_mcq = 1
        for ma_cha, noi_dung_cha, ds_cau in _gom_khoi_xuat(mcq):
            if ma_cha is not None:
                _ghi_ngu_lieu_chum(doc, noi_dung_cha, stt_mcq, len(ds_cau))
            for cau in ds_cau:
                _ghi_cau_hoi_vao_de(doc, cau, stt_mcq)
                stt_mcq += 1

    if essay:
        if co_hai_phan:
            diem_essay = _dinh_dang_diem(_tong_diem_nhom(essay))
            _them_doan(
                doc, f"PHẦN II. TỰ LUẬN{diem_essay}", co_chu=12, dam=True, khoang_truoc=8.0
            )
        stt_essay = len(mcq) + 1
        for ma_cha, noi_dung_cha, ds_cau in _gom_khoi_xuat(essay):
            if ma_cha is None:
                _ghi_cau_hoi_vao_de(doc, ds_cau[0], stt_essay)
                stt_essay += 1
            elif _la_tu_luan_chum(ds_cau):
                _ghi_ngu_lieu_chum(doc, noi_dung_cha, stt_essay, len(ds_cau))
                for cau in ds_cau:
                    _ghi_cau_hoi_vao_de(doc, cau, stt_essay)
                    stt_essay += 1
            else:
                diem_khoi = _dinh_dang_diem(_tong_diem_nhom(ds_cau))
                p_cha = _them_doan(doc, "", khoang_truoc=4.0, khoang_sau=2.0)
                _them_run(p_cha, f"Câu {stt_essay}{diem_khoi}: ", co_chu=12, dam=True)
                _them_run(p_cha, noi_dung_cha, co_chu=12)
                for idx_y, cau in enumerate(ds_cau):
                    diem_y = _dinh_dang_diem(_lay(cau, "diem", 0.0))
                    noi_dung_y = str(_lay(cau, "noi_dung", "")).strip()
                    p_y = _them_doan(doc, "", khoang_sau=2.0)
                    p_y.paragraph_format.left_indent = Cm(0.5)
                    _them_run(p_y, f"{_nhan_y_con(idx_y)}){diem_y} ", co_chu=12, dam=True)
                    _them_run(p_y, noi_dung_y, co_chu=12)
                stt_essay += 1

    _them_doan(
        doc,
        "--- HẾT ---",
        co_chu=12,
        dam=True,
        can_le=WD_ALIGN_PARAGRAPH.CENTER,
        khoang_truoc=10.0,
        khoang_sau=2.0,
    )
    _them_doan(
        doc,
        "(Cán bộ coi thi không giải thích gì thêm.)",
        co_chu=11,
        nghieng=True,
        can_le=WD_ALIGN_PARAGRAPH.CENTER,
    )
    _ve_khung_chu_ky_uneti(doc)
    return _luu_bytes(doc)


def _doc_diem_cau(cau: Any) -> float:
    try:
        so = float(_lay(cau, "diem", 0.0) or 0.0)
    except (TypeError, ValueError):
        return 0.0
    return round(so, 2) if so > 0 else 0.0


def _dinh_dang_so_diem_vn(diem: float) -> str:
    return f"{diem:g}".replace(".", ",")


def _dat_vien_bang_dap_an(bang: Any) -> None:
    tbl_pr = bang._tbl.tblPr
    cu = tbl_pr.find(qn("w:tblBorders"))
    if cu is not None:
        tbl_pr.remove(cu)
    borders = OxmlElement("w:tblBorders")
    for canh in ("top", "left", "bottom", "right", "insideH", "insideV"):
        el = OxmlElement(f"w:{canh}")
        el.set(qn("w:val"), "single")
        el.set(qn("w:sz"), "4")
        el.set(qn("w:space"), "0")
        el.set(qn("w:color"), "000000")
        borders.append(el)
    tbl_pr.append(borders)


def _dat_style_o_bang_dap_an(o: Any, *, nen_xam: bool = False) -> None:
    tc_pr = o._tc.get_or_add_tcPr()
    if nen_xam:
        shd = OxmlElement("w:shd")
        shd.set(qn("w:val"), "clear")
        shd.set(qn("w:color"), "auto")
        shd.set(qn("w:fill"), "F3F4F6")
        tc_pr.append(shd)
    tc_mar = OxmlElement("w:tcMar")
    for canh, dxa in (("top", "90"), ("bottom", "90"), ("left", "60"), ("right", "60")):
        mar_el = OxmlElement(f"w:{canh}")
        mar_el.set(qn("w:w"), dxa)
        mar_el.set(qn("w:type"), "dxa")
        tc_mar.append(mar_el)
    tc_pr.append(tc_mar)
    o.vertical_alignment = WD_ALIGN_VERTICAL.CENTER


def _ve_bang_dap_an_mcq(doc: Any, mcq: Sequence[Any]) -> None:
    ds_diem = [_doc_diem_cau(cau) for cau in mcq]
    cac_muc_diem = set(ds_diem)
    diem_khac_nhau = len(cac_muc_diem) > 1
    diem_deu = next(iter(cac_muc_diem)) if len(cac_muc_diem) == 1 else 0.0
    co_chu_thich_diem = not diem_khac_nhau and diem_deu > 0

    p_muc = _them_doan(
        doc,
        "I. BẢNG ĐÁP ÁN TRẮC NGHIỆM",
        co_chu=12,
        dam=True,
        khoang_truoc=4.0,
        khoang_sau=2.0 if co_chu_thich_diem else 4.0,
    )
    p_muc.paragraph_format.keep_with_next = True

    if co_chu_thich_diem:
        p_chu_thich = _them_doan(
            doc,
            f"Mỗi câu trắc nghiệm đúng được {_dinh_dang_so_diem_vn(diem_deu)} điểm.",
            co_chu=11,
            nghieng=True,
            khoang_truoc=0.0,
            khoang_sau=4.0,
        )
        p_chu_thich.paragraph_format.keep_with_next = True

    so_hang = 3 if diem_khac_nhau else 2
    nhan_hang = ("Câu", "Đáp án", "Điểm") if diem_khac_nhau else ("Câu", "Đáp án")

    for bat_dau in range(0, len(mcq), _SO_CAU_MOI_BANG_MCQ):
        if bat_dau > 0:
            p_dem = _them_doan(doc, "", khoang_truoc=0.0, khoang_sau=4.0)
            p_dem.paragraph_format.line_spacing = Pt(6.0)

        khoi = mcq[bat_dau : bat_dau + _SO_CAU_MOI_BANG_MCQ]
        so_cau_khoi = len(khoi)
        bang = doc.add_table(rows=so_hang, cols=so_cau_khoi + 1)
        bang.alignment = WD_TABLE_ALIGNMENT.CENTER
        do_rong_cm = (_DO_RONG_COT_NHAN_MCQ_CM,) + (_DO_RONG_COT_CAU_MCQ_CM,) * so_cau_khoi
        _dat_bo_cuc_bang_co_dinh(bang, do_rong_cm)
        _dat_vien_bang_dap_an(bang)

        for row in bang.rows:
            tr_pr = row._tr.get_or_add_trPr()
            tr_pr.append(OxmlElement("w:cantSplit"))

        for r_idx, nhan in enumerate(nhan_hang):
            o_nhan = bang.rows[r_idx].cells[0]
            _dat_style_o_bang_dap_an(o_nhan, nen_xam=True)
            _ghi_o_bang(o_nhan, nhan, dam=True)

        for idx_trong_khoi, cau in enumerate(khoi):
            cot = idx_trong_khoi + 1
            stt_cau = bat_dau + idx_trong_khoi + 1
            da = str(_lay_truong_cau(cau, "dap_an_dung", "")).strip() or "-"

            o_cau = bang.rows[0].cells[cot]
            _dat_style_o_bang_dap_an(o_cau, nen_xam=True)
            _ghi_o_bang(o_cau, str(stt_cau), dam=True)

            o_da = bang.rows[1].cells[cot]
            _dat_style_o_bang_dap_an(o_da, nen_xam=False)
            _ghi_o_bang(o_da, da, dam=True)

            if diem_khac_nhau:
                diem_cau = ds_diem[bat_dau + idx_trong_khoi]
                chuoi_diem = _dinh_dang_so_diem_vn(diem_cau) if diem_cau > 0 else "-"
                o_diem = bang.rows[2].cells[cot]
                _dat_style_o_bang_dap_an(o_diem, nen_xam=False)
                _ghi_o_bang(o_diem, chuoi_diem, dam=False)


def xuat_dap_an_docx(
    cac_cau: Sequence[Any],
    *,
    tieu_de: str = "Đề kiểm tra",
    ma_mon_hoc: str = "",
    ten_mon_hoc: str = "",
    thoi_gian_lam_bai: int = 60,
    ma_de: str = "",
    ten_truong: str = TEN_TRUONG_MAC_DINH,
    ten_khoa: str = TEN_KHOA_MAC_DINH,
) -> bytes:
    """Xuất file Word (.docx) đáp án & hướng dẫn chấm theo biểu mẫu UNETI."""
    if not cac_cau:
        raise ValueError("Danh sách câu hỏi rỗng, không thể xuất đáp án.")

    doc = _tao_tai_lieu_a4()
    _ve_khung_tieu_de_uneti(
        doc,
        tieu_de=tieu_de,
        ma_mon_hoc=ma_mon_hoc,
        ten_mon_hoc=ten_mon_hoc,
        thoi_gian_lam_bai=thoi_gian_lam_bai,
        ma_de=ma_de,
        ten_truong=ten_truong,
        ten_khoa=ten_khoa,
        la_dap_an=True,
    )

    mcq, essay = _tach_nhom_cau(cac_cau)

    if mcq:
        mcq_theo_khoi = [cau for _, _, ds_cau in _gom_khoi_xuat(mcq) for cau in ds_cau]
        _ve_bang_dap_an_mcq(doc, mcq_theo_khoi)

    if essay:
        tieu_muc = "II. HƯỚNG DẪN CHẤM TỰ LUẬN" if mcq else "I. HƯỚNG DẪN CHẤM TỰ LUẬN"
        _them_doan(doc, tieu_muc, co_chu=12, dam=True, khoang_truoc=10.0)
        stt_essay = len(mcq) + 1
        for ma_cha, _, ds_cau in _gom_khoi_xuat(essay):
            if ma_cha is None or _la_tu_luan_chum(ds_cau):
                for cau in ds_cau:
                    diem_str = _dinh_dang_diem(_lay(cau, "diem", 0.0))
                    da = (
                        str(_lay_truong_cau(cau, "dap_an_dung", "")).strip()
                        or "(Chưa nhập hướng dẫn chấm)"
                    )
                    p = _them_doan(doc, "", khoang_truoc=3.0, khoang_sau=3.0)
                    _them_run(p, f"Câu {stt_essay}{diem_str}: ", co_chu=12, dam=True)
                    _them_run(p, da, co_chu=12)
                    stt_essay += 1
            else:
                diem_khoi = _dinh_dang_diem(_tong_diem_nhom(ds_cau))
                p_cha = _them_doan(doc, "", khoang_truoc=3.0, khoang_sau=2.0)
                _them_run(p_cha, f"Câu {stt_essay}{diem_khoi}:", co_chu=12, dam=True)
                for idx_y, cau in enumerate(ds_cau):
                    diem_y = _dinh_dang_diem(_lay(cau, "diem", 0.0))
                    da = (
                        str(_lay_truong_cau(cau, "dap_an_dung", "")).strip()
                        or "(Chưa nhập hướng dẫn chấm)"
                    )
                    p_y = _them_doan(doc, "", khoang_sau=2.0)
                    p_y.paragraph_format.left_indent = Cm(0.5)
                    _them_run(p_y, f"{_nhan_y_con(idx_y)}){diem_y}: ", co_chu=12, dam=True)
                    _them_run(p_y, da, co_chu=12)
                stt_essay += 1

    _ve_khung_chu_ky_uneti(doc)
    return _luu_bytes(doc)


def xuat_bo_de_zip(
    cac_ma_de: Sequence[Any],
    *,
    tieu_de: str = "Đề kiểm tra",
    ma_mon_hoc: str = "",
    ten_mon_hoc: str = "",
    thoi_gian_lam_bai: int = 60,
    ten_truong: str = TEN_TRUONG_MAC_DINH,
    ten_khoa: str = TEN_KHOA_MAC_DINH,
) -> bytes:
    """Đóng gói nhiều mã đề (mỗi mã gồm file Đề thi + Đáp án .docx) thành 1 file .zip trong RAM."""
    if not cac_ma_de:
        raise ValueError("Danh sách mã đề rỗng, không thể tạo gói ZIP.")

    bo_dem = io.BytesIO()
    tien_to = an_toan_ten_file(ma_mon_hoc or tieu_de)
    thong_tin_chung: dict[str, Any] = {
        "tieu_de": tieu_de,
        "ma_mon_hoc": ma_mon_hoc,
        "ten_mon_hoc": ten_mon_hoc,
        "thoi_gian_lam_bai": thoi_gian_lam_bai,
        "ten_truong": ten_truong,
        "ten_khoa": ten_khoa,
    }
    ma_da_dung: set[str] = set()
    with zipfile.ZipFile(bo_dem, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
        for idx, bien_the in enumerate(cac_ma_de, start=1):
            ma_de = str(_lay(bien_the, "ma_de", "")).strip() or str(100 + idx)
            cac_cau = _lay(bien_the, "cac_cau", None) or _lay(bien_the, "cau_hoi", [])
            ma_goc = an_toan_ten_file(ma_de)
            ma_sach = ma_goc
            if ma_sach.lower() in ma_da_dung:
                ma_sach = f"{ma_goc}_{idx}"
                thu = 2
                while ma_sach.lower() in ma_da_dung:
                    ma_sach = f"{ma_goc}_{idx}_{thu}"
                    thu += 1
            ma_da_dung.add(ma_sach.lower())
            zf.writestr(
                f"{tien_to}_De_{ma_sach}.docx",
                xuat_de_thi_docx(cac_cau, ma_de=ma_de, **thong_tin_chung),
            )
            zf.writestr(
                f"{tien_to}_DapAn_{ma_sach}.docx",
                xuat_dap_an_docx(cac_cau, ma_de=ma_de, **thong_tin_chung),
            )
    return bo_dem.getvalue()