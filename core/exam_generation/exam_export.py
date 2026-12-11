from __future__ import annotations

import io
import re
import zipfile
from collections.abc import Mapping, Sequence
from typing import Any

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt

CAC_NHAN_LUA_CHON = ("A", "B", "C", "D")
FONT_MAC_DINH = "Times New Roman"


def _lay(doi_tuong: Any, khoa: str, mac_dinh: Any = "") -> Any:
    if isinstance(doi_tuong, Mapping):
        val = doi_tuong.get(khoa, mac_dinh)
        return mac_dinh if val is None else val
    val = getattr(doi_tuong, khoa, mac_dinh)
    return mac_dinh if val is None else val


def _an_toan_ten_file(chuoi: str) -> str:
    sach = re.sub(r"[^A-Za-z0-9_-]+", "_", chuoi.strip()).strip("_")
    return sach or "de_thi"


def _dat_font_run(
    run: Any, *, co_chu: int = 12, dam: bool = False, nghieng: bool = False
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


def _them_doan(
    doc: Any,
    van_ban: str = "",
    *,
    co_chu: int = 12,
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
        run = p.add_run(van_ban)
        _dat_font_run(run, co_chu=co_chu, dam=dam, nghieng=nghieng)
    return p


def _tao_tai_lieu_a4() -> Any:
    doc = Document()
    for section in doc.sections:
        section.page_width = Cm(21.0)
        section.page_height = Cm(29.7)
        section.top_margin = Cm(2.0)
        section.bottom_margin = Cm(2.0)
        section.left_margin = Cm(2.2)
        section.right_margin = Cm(2.0)
    return doc


def _xoa_vien_bang(bang: Any) -> None:
    tbl_pr = bang._tbl.tblPr
    borders = OxmlElement("w:tblBorders")
    for canh in ("top", "left", "bottom", "right", "insideH", "insideV"):
        el = OxmlElement(f"w:{canh}")
        el.set(qn("w:val"), "none")
        borders.append(el)
    tbl_pr.append(borders)


def _ve_khung_tieu_de(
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
    bang = doc.add_table(rows=1, cols=2)
    bang.alignment = WD_TABLE_ALIGNMENT.CENTER
    _xoa_vien_bang(bang)

    trai, phai = bang.rows[0].cells[0], bang.rows[0].cells[1]
    p_trai = trai.paragraphs[0]
    p_trai.alignment = WD_ALIGN_PARAGRAPH.CENTER
    _dat_font_run(p_trai.add_run(f"{ten_truong.upper()}\n"), co_chu=11, dam=True)
    _dat_font_run(p_trai.add_run(f"{ten_khoa.upper()}\n"), co_chu=11, dam=True)
    mon_hien_thi = f"{ten_mon_hoc} ({ma_mon_hoc})" if ten_mon_hoc else ma_mon_hoc
    _dat_font_run(p_trai.add_run(f"Học phần: {mon_hien_thi}"), co_chu=11, nghieng=True)

    p_phai = phai.paragraphs[0]
    p_phai.alignment = WD_ALIGN_PARAGRAPH.CENTER
    nhan_loai = "ĐÁP ÁN & HƯỚNG DẪN CHẤM" if la_dap_an else "ĐỀ THI KẾT THÚC HỌC PHẦN"
    _dat_font_run(p_phai.add_run(f"{nhan_loai}\n"), co_chu=12, dam=True)
    _dat_font_run(p_phai.add_run(f"{tieu_de}\n"), co_chu=11, dam=True)
    thong_tin = f"Thời gian làm bài: {thoi_gian_lam_bai} phút"
    if ma_de:
        thong_tin += f"  |  Mã đề: {ma_de}"
    _dat_font_run(p_phai.add_run(thong_tin), co_chu=11, nghieng=True)

    _them_doan(doc, "", khoang_sau=6.0)


def _tach_nhom_cau(cac_cau: Sequence[Any]) -> tuple[list[Any], list[Any]]:
    mcq: list[Any] = []
    essay: list[Any] = []
    for cau in cac_cau:
        loai = str(_lay(cau, "loai_cau", "ESSAY")).strip().upper()
        if loai == "MCQ":
            mcq.append(cau)
        else:
            essay.append(cau)
    return mcq, essay


def _dinh_dang_diem(diem: Any) -> str:
    try:
        so = float(diem)
    except (TypeError, ValueError):
        return ""
    return f" ({so:g} điểm)" if so > 0 else ""


def _ghi_cau_hoi_vao_de(doc: Any, cau: Any, stt_mac_dinh: int) -> None:
    stt = _lay(cau, "thu_tu", stt_mac_dinh) or stt_mac_dinh
    diem_str = _dinh_dang_diem(_lay(cau, "diem", 0.0))
    noi_dung = str(_lay(cau, "noi_dung", "")).strip()

    p = _them_doan(doc, "", khoang_truoc=4.0, khoang_sau=2.0)
    _dat_font_run(p.add_run(f"Câu {stt}{diem_str}: "), co_chu=12, dam=True)
    _dat_font_run(p.add_run(noi_dung), co_chu=12)

    loai = str(_lay(cau, "loai_cau", "ESSAY")).strip().upper()
    if loai != "MCQ":
        return

    lua_chon = _lay(cau, "lua_chon", {})
    if not isinstance(lua_chon, Mapping):
        return
    cac_muc = [
        (nhan, str(lua_chon.get(nhan) or "").strip())
        for nhan in CAC_NHAN_LUA_CHON
        if str(lua_chon.get(nhan) or "").strip()
    ]
    if not cac_muc:
        return

    if all(len(nd) <= 22 for _, nd in cac_muc):
        p_lc = _them_doan(doc, "", khoang_sau=3.0)
        p_lc.paragraph_format.left_indent = Cm(0.5)
        for idx, (nhan, nd) in enumerate(cac_muc):
            if idx > 0:
                _dat_font_run(p_lc.add_run("      "), co_chu=12)
            _dat_font_run(p_lc.add_run(f"{nhan}. "), co_chu=12, dam=True)
            _dat_font_run(p_lc.add_run(nd), co_chu=12)
    else:
        for nhan, nd in cac_muc:
            p_lc = _them_doan(doc, "", khoang_sau=1.5)
            p_lc.paragraph_format.left_indent = Cm(0.5)
            _dat_font_run(p_lc.add_run(f"{nhan}. "), co_chu=12, dam=True)
            _dat_font_run(p_lc.add_run(nd), co_chu=12)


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
    ten_truong: str = "TRƯỜNG ĐẠI HỌC",
    ten_khoa: str = "KHOA CÔNG NGHỆ THÔNG TIN",
) -> bytes:
    """Xuất file Word (.docx) đề thi phát cho sinh viên (không chứa đáp án)."""
    if not cac_cau:
        raise ValueError("Danh sách câu hỏi rỗng, không thể xuất đề thi.")

    doc = _tao_tai_lieu_a4()
    _ve_khung_tieu_de(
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
            _them_doan(doc, "PHẦN I. TRẮC NGHIỆM", co_chu=12, dam=True, khoang_truoc=4.0)
        for idx, cau in enumerate(mcq, start=1):
            _ghi_cau_hoi_vao_de(doc, cau, idx)

    if essay:
        if co_hai_phan:
            _them_doan(doc, "PHẦN II. TỰ LUẬN", co_chu=12, dam=True, khoang_truoc=8.0)
        bat_dau = len(mcq) + 1
        for idx, cau in enumerate(essay, start=bat_dau):
            _ghi_cau_hoi_vao_de(doc, cau, idx)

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
        "(Sinh viên không được sử dụng tài liệu. Giám thị không giải thích gì thêm.)",
        co_chu=11,
        nghieng=True,
        can_le=WD_ALIGN_PARAGRAPH.CENTER,
    )
    return _luu_bytes(doc)


def xuat_dap_an_docx(
    cac_cau: Sequence[Any],
    *,
    tieu_de: str = "Đề kiểm tra",
    ma_mon_hoc: str = "",
    ten_mon_hoc: str = "",
    thoi_gian_lam_bai: int = 60,
    ma_de: str = "",
    ten_truong: str = "TRƯỜNG ĐẠI HỌC",
    ten_khoa: str = "KHOA CÔNG NGHỆ THÔNG TIN",
) -> bytes:
    """Xuất file Word (.docx) đáp án & hướng dẫn chấm tách riêng."""
    if not cac_cau:
        raise ValueError("Danh sách câu hỏi rỗng, không thể xuất đáp án.")

    doc = _tao_tai_lieu_a4()
    _ve_khung_tieu_de(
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
        _them_doan(
            doc, "I. BẢNG ĐÁP ÁN TRẮC NGHIỆM", co_chu=12, dam=True, khoang_truoc=4.0
        )
        so_cot_cap = 5
        so_hang = (len(mcq) + so_cot_cap - 1) // so_cot_cap
        bang = doc.add_table(rows=so_hang + 1, cols=so_cot_cap * 2)
        bang.style = "Table Grid"
        bang.alignment = WD_TABLE_ALIGNMENT.CENTER

        for c in range(so_cot_cap):
            for offset, nhan in ((0, "Câu"), (1, "Đáp án")):
                p = bang.rows[0].cells[c * 2 + offset].paragraphs[0]
                p.alignment = WD_ALIGN_PARAGRAPH.CENTER
                _dat_font_run(p.add_run(nhan), co_chu=11, dam=True)

        for idx, cau in enumerate(mcq):
            hang = idx // so_cot_cap + 1
            cot = (idx % so_cot_cap) * 2
            stt = _lay(cau, "thu_tu", idx + 1) or (idx + 1)
            da = str(_lay(cau, "dap_an_dung", "")).strip() or "-"

            p_stt = bang.rows[hang].cells[cot].paragraphs[0]
            p_stt.alignment = WD_ALIGN_PARAGRAPH.CENTER
            _dat_font_run(p_stt.add_run(str(stt)), co_chu=11)

            p_da = bang.rows[hang].cells[cot + 1].paragraphs[0]
            p_da.alignment = WD_ALIGN_PARAGRAPH.CENTER
            _dat_font_run(p_da.add_run(da), co_chu=11, dam=True)

    if essay:
        _them_doan(
            doc, "II. HƯỚNG DẪN CHẤM TỰ LUẬN", co_chu=12, dam=True, khoang_truoc=10.0
        )
        bat_dau = len(mcq) + 1
        for idx, cau in enumerate(essay, start=bat_dau):
            stt = _lay(cau, "thu_tu", idx) or idx
            diem_str = _dinh_dang_diem(_lay(cau, "diem", 0.0))
            da = str(_lay(cau, "dap_an_dung", "")).strip() or "(Chưa nhập hướng dẫn chấm)"
            p = _them_doan(doc, "", khoang_truoc=3.0, khoang_sau=3.0)
            _dat_font_run(p.add_run(f"Câu {stt}{diem_str}: "), co_chu=12, dam=True)
            _dat_font_run(p.add_run(da), co_chu=12)

    return _luu_bytes(doc)


def xuat_bo_de_zip(
    cac_ma_de: Sequence[Any],
    *,
    tieu_de: str = "Đề kiểm tra",
    ma_mon_hoc: str = "",
    ten_mon_hoc: str = "",
    thoi_gian_lam_bai: int = 60,
    ten_truong: str = "TRƯỜNG ĐẠI HỌC",
    ten_khoa: str = "KHOA CÔNG NGHỆ THÔNG TIN",
) -> bytes:
    """Đóng gói nhiều mã đề (mỗi mã gồm file Đề thi + Đáp án .docx) thành 1 file .zip trong RAM."""
    if not cac_ma_de:
        raise ValueError("Danh sách mã đề rỗng, không thể tạo gói ZIP.")

    bo_dem = io.BytesIO()
    tien_to = _an_toan_ten_file(ma_mon_hoc or tieu_de)
    with zipfile.ZipFile(bo_dem, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
        for idx, bien_the in enumerate(cac_ma_de, start=1):
            ma_de = str(_lay(bien_the, "ma_de", str(100 + idx))).strip()
            cac_cau = _lay(bien_the, "cau_hoi", [])
            ma_sach = _an_toan_ten_file(ma_de)
            de_bytes = xuat_de_thi_docx(
                cac_cau,
                tieu_de=tieu_de,
                ma_mon_hoc=ma_mon_hoc,
                ten_mon_hoc=ten_mon_hoc,
                thoi_gian_lam_bai=thoi_gian_lam_bai,
                ma_de=ma_de,
                ten_truong=ten_truong,
                ten_khoa=ten_khoa,
            )
            da_bytes = xuat_dap_an_docx(
                cac_cau,
                tieu_de=tieu_de,
                ma_mon_hoc=ma_mon_hoc,
                ten_mon_hoc=ten_mon_hoc,
                thoi_gian_lam_bai=thoi_gian_lam_bai,
                ma_de=ma_de,
                ten_truong=ten_truong,
                ten_khoa=ten_khoa,
            )
            zf.writestr(f"{tien_to}_De_{ma_sach}.docx", de_bytes)
            zf.writestr(f"{tien_to}_DapAn_{ma_sach}.docx", da_bytes)
    return bo_dem.getvalue()