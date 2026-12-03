from __future__ import annotations
import math
from pathlib import Path
from typing import Any
import openpyxl

DUONG_DAN_MAC_DINH = Path("data") / "kho_cau_hoi.xlsx"

SHEET_CAU_HOI = "NganHangCauHoi"
SHEET_CHUONG = "DanhMucChuong"
SHEET_CAP_TRUNG = "CapTrung_TestSTS"

COT_CAU_HOI: tuple[str, ...] = (
    "STT",
    "MaCauHoi",
    "MaNguon",
    "MaMonHoc",
    "Chuong",
    "Bloom",
    "CLO",
    "LoaiCau",
    "NoiDung",
    "A",
    "B",
    "C",
    "D",
    "DapAn",
)
COT_CHUONG: tuple[str, ...] = ("thu_tu", "ma_mon_hoc", "ten_chuong")
COT_CAP_TRUNG: tuple[str, ...] = (
    "MaCap",
    "Cau_A",
    "NoiDung",
    "Cau_B",
    "NoiDung",
    "Nhan_STS",
    "PhanLoai",
    "GhiChu",
)

CAC_LOAI_CAU: tuple[str, ...] = ("MCQ", "ESSAY")
CAC_LUA_CHON: tuple[str, ...] = ("A", "B", "C", "D")


def _chuoi(gia_tri: Any) -> str:
    return "" if gia_tri is None else str(gia_tri).strip()


def ep_so_nguyen(gia_tri: Any, ten_cot: str) -> int:
    if isinstance(gia_tri, bool):
        raise ValueError(
            f"Cột {ten_cot} phải là số nguyên, nhưng nhận được: {gia_tri!r}"
        )
    try:
        so = float(gia_tri)
    except (TypeError, ValueError):
        raise ValueError(
            f"Cột {ten_cot} phải là số nguyên, nhưng nhận được: {gia_tri!r}"
        ) from None
    if not math.isfinite(so) or so != int(so):
        raise ValueError(
            f"Cột {ten_cot} phải là số nguyên, nhưng nhận được: {gia_tri!r}"
        )
    return int(so)


def _doc_sheet(
    duong_dan: Path | str,
    ten_sheet: str,
    cot_mong_doi: tuple[str, ...],
) -> list[tuple[Any, ...]]:
    path = Path(duong_dan)
    if not path.is_file():
        raise FileNotFoundError(
            f"Không tìm thấy file Excel: {path}. Hãy đặt file vào thư mục data/ hoặc truyền đúng đường dẫn."
        )
    so_cot = len(cot_mong_doi)
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    try:
        if ten_sheet not in wb.sheetnames:
            raise ValueError(
                f"File {path.name} không có sheet '{ten_sheet}'. Các sheet hiện có: {wb.sheetnames}"
            )
        sheet: Any = wb[ten_sheet]
        cac_dong = [
            (tuple(d) + (None,) * so_cot)[:so_cot]
            for d in sheet.iter_rows(values_only=True)
        ]
    finally:
        wb.close()

    if not cac_dong:
        raise ValueError(f"Sheet '{ten_sheet}' rỗng.")
    tieu_de = tuple(_chuoi(o) for o in cac_dong[0])
    if tieu_de != cot_mong_doi:
        raise ValueError(
            f"Tiêu đề sheet '{ten_sheet}' sai.\n  Mong đợi: {cot_mong_doi}\n  Thực tế : {tieu_de}"
        )
    return [d for d in cac_dong[1:] if any(_chuoi(o) != "" for o in d)]


def doc_danh_muc_chuong(
    duong_dan: Path | str = DUONG_DAN_MAC_DINH,
) -> list[dict[str, Any]]:
    ket_qua: list[dict[str, Any]] = []
    for thu_tu, ma_mon, ten in _doc_sheet(duong_dan, SHEET_CHUONG, COT_CHUONG):
        ma_mon_sach = _chuoi(ma_mon)
        ten_sach = _chuoi(ten)
        if not ma_mon_sach or not ten_sach:
            raise ValueError(
                f"Dòng trong {SHEET_CHUONG} bị thiếu ma_mon_hoc hoặc ten_chuong: {(thu_tu, ma_mon, ten)!r}"
            )
        ket_qua.append(
            {
                "thu_tu": ep_so_nguyen(thu_tu, "thu_tu"),
                "ma_mon_hoc": ma_mon_sach,
                "ten_chuong": ten_sach,
            }
        )
    return ket_qua


def doc_ngan_hang(
    duong_dan: Path | str = DUONG_DAN_MAC_DINH,
    tien_to_nguon: str | None = None,
) -> list[dict[str, Any]]:
    ket_qua: list[dict[str, Any]] = []
    for d in _doc_sheet(duong_dan, SHEET_CAU_HOI, COT_CAU_HOI):
        ma_nguon = _chuoi(d[2])
        if tien_to_nguon and not ma_nguon.startswith(tien_to_nguon):
            continue
        ket_qua.append(
            {
                "ma_cau_hoi_excel": _chuoi(d[1]),
                "ma_nguon": ma_nguon,
                "ma_mon_hoc": _chuoi(d[3]),
                "chuong": d[4],
                "bloom": d[5],
                "clo": _chuoi(d[6]),
                "loai_cau": _chuoi(d[7]).upper(),
                "noi_dung": d[8],
                "lua_chon": {k: _chuoi(v) for k, v in zip(CAC_LUA_CHON, d[9:13])},
                "dap_an": _chuoi(d[13]),
            }
        )
    return ket_qua


def doc_cap_test_sts(
    duong_dan: Path | str = DUONG_DAN_MAC_DINH,
) -> list[dict[str, str]]:
    ket_qua: list[dict[str, str]] = []
    for d in _doc_sheet(duong_dan, SHEET_CAP_TRUNG, COT_CAP_TRUNG):
        ket_qua.append(
            {
                "ma_cap": _chuoi(d[0]),
                "ma_nguon_a": _chuoi(d[1]),
                "noi_dung_a": _chuoi(d[2]),
                "ma_nguon_b": _chuoi(d[3]),
                "noi_dung_b": _chuoi(d[4]),
                "nhan_sts": _chuoi(d[5]),
                "phan_loai": _chuoi(d[6]),
                "ghi_chu": _chuoi(d[7]),
            }
        )
    return ket_qua


def tao_dap_an(cau: dict[str, Any]) -> dict[str, Any]:
    if cau["loai_cau"] not in CAC_LOAI_CAU:
        raise ValueError(
            f"LoaiCau phải là MCQ hoặc ESSAY, nhưng nhận được: {cau['loai_cau']!r}"
        )
    dap_an: dict[str, Any] = {
        "ma_cau_hoi_excel": cau["ma_cau_hoi_excel"],
        "ma_nguon": cau["ma_nguon"],
        "loai_cau": cau["loai_cau"],
        "clo": cau["clo"],
    }
    if cau["loai_cau"] == "MCQ":
        thieu = [k for k in CAC_LUA_CHON if not cau["lua_chon"].get(k)]
        if thieu:
            raise ValueError(f"MCQ thiếu lựa chọn: {thieu}")
        lua_chon = {k: cau["lua_chon"][k] for k in CAC_LUA_CHON}
        dap_an_dung = cau["dap_an"].upper()
        if dap_an_dung not in lua_chon:
            raise ValueError(
                f"MCQ có DapAn {cau['dap_an']!r} không nằm trong các lựa chọn {list(lua_chon)}"
            )
        dap_an["lua_chon"] = lua_chon
        dap_an["dap_an_dung"] = dap_an_dung
    else:
        dap_an["dap_an_dung"] = cau["dap_an"]
    return dap_an