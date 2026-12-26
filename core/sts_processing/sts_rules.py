from __future__ import annotations

import re
import unicodedata

TU_PHU_DINH: tuple[str, ...] = (
    "không bắt buộc",
    "không phải",
    "ngoại trừ",
    "không",
    "chưa",
)

CUM_TU_LOAI_TRU: tuple[str, ...] = ("không gian",)

NHOM_DOI_LAP: tuple[tuple[str, tuple[tuple[str, ...], ...]], ...] = (
    ("đúng/sai", (("đúng",), ("sai",))),
    ("tăng dần/giảm dần", (("tăng dần",), ("giảm dần",))),
    ("lớn nhất/nhỏ nhất", (("lớn nhất",), ("nhỏ nhất",))),
    ("chiều rộng(BFS)/chiều sâu(DFS)", (("chiều rộng", "bfs"), ("chiều sâu", "dfs"))),
    ("LIFO/FIFO", (("lifo",), ("fifo",))),
    ("tốt nhất/xấu nhất", (("tốt nhất",), ("xấu nhất",))),
    (
        "tiền thứ tự/trung thứ tự/hậu thứ tự",
        (
            ("tiền thứ tự", "preorder", "pre-order", "nlr"),
            ("trung thứ tự", "inorder", "in-order", "lnr"),
            ("hậu thứ tự", "postorder", "post-order", "lrn"),
        ),
    ),
)


def _bien_dich_tu(tu: str) -> re.Pattern[str]:
    phan = r"\s+".join(re.escape(p) for p in tu.split())
    return re.compile(rf"(?<!\w){phan}(?!\w)")


_MAU_LOAI_TRU: tuple[re.Pattern[str], ...] = tuple(
    _bien_dich_tu(cum) for cum in CUM_TU_LOAI_TRU
)
_MAU_PHU_DINH: tuple[tuple[str, re.Pattern[str]], ...] = tuple(
    (tu, _bien_dich_tu(tu)) for tu in TU_PHU_DINH
)
_MAU_DOI_LAP: tuple[
    tuple[str, tuple[tuple[str, tuple[re.Pattern[str], ...]], ...]], ...
] = tuple(
    (
        ten,
        tuple(
            (dong_nghia[0], tuple(_bien_dich_tu(tu) for tu in dong_nghia))
            for dong_nghia in cac_phuong_an
        ),
    )
    for ten, cac_phuong_an in NHOM_DOI_LAP
)

_MAU_NGHI_VAN_CUOI = re.compile(r"(?<=\S)\s+(?:(?:hay|phải)\s+)?không\s*[?.!]*$")
MAU_SO = re.compile(r"(?<![\w.)])-\d+(?:\.\d+)?(?!\w)|(?<![\w.])\d+(?:\.\d+)?(?!\w)")
_MAU_SO_LA_MA = re.compile(r"(?<!\w)(?:i|ii|iii|iv|v|vi)(?!\w)")
_MAU_NHAN_Y_NGOAC = re.compile(r"\(([a-f])\)|(?:^|[\s,;])([a-f])\)")
_MAU_NHAN_Y_DON = re.compile(r"(?<!\w)([a-f])(?!\w)")
_MAU_DINH_DANH_ASCII = re.compile(r"\b[a-z][a-z0-9_]{2,}\b")
_MAU_TOKEN_TU = re.compile(r"\w+")


def _chuan_hoa(van_ban: str) -> str:
    return " ".join(unicodedata.normalize("NFC", van_ban).casefold().split())


def _tim_phu_dinh(van_ban_chuan: str) -> list[str]:
    text = _MAU_NGHI_VAN_CUOI.sub(" ", van_ban_chuan)
    for mau_loai_tru in _MAU_LOAI_TRU:
        text = mau_loai_tru.sub(" ", text)

    tim_thay: list[str] = []
    for tu, mau in _MAU_PHU_DINH:
        if mau.search(text):
            tim_thay.append(tu)
            text = mau.sub(" ", text)
    return tim_thay


def _phuong_an_xuat_hien(
    van_ban_chuan: str,
    cac_phuong_an: tuple[tuple[str, tuple[re.Pattern[str], ...]], ...],
) -> set[int]:
    return {
        i
        for i, (_, cac_mau) in enumerate(cac_phuong_an)
        if any(mau.search(van_ban_chuan) for mau in cac_mau)
    }


def _chuan_hoa_so(chuoi_so: str) -> str:
    am = chuoi_so.startswith("-")
    khong_dau = chuoi_so[1:] if am else chuoi_so
    phan_nguyen, _, phan_le = khong_dau.partition(".")
    phan_nguyen = phan_nguyen.lstrip("0") or "0"
    phan_le = phan_le.rstrip("0")
    ket_qua = f"{phan_nguyen}.{phan_le}" if phan_le else phan_nguyen
    if am and ket_qua != "0":
        return f"-{ket_qua}"
    return ket_qua


def _trich_so(van_ban: str) -> set[str]:
    return {_chuan_hoa_so(s) for s in MAU_SO.findall(van_ban)}


def _canh_bao_phu_dinh(a_chuan: str, b_chuan: str) -> list[str]:
    phu_dinh_a, phu_dinh_b = _tim_phu_dinh(a_chuan), _tim_phu_dinh(b_chuan)
    if bool(phu_dinh_a) == bool(phu_dinh_b):
        return []
    ben_co, tu = ("A", phu_dinh_a) if phu_dinh_a else ("B", phu_dinh_b)
    return [f"Lệch phủ định: chỉ câu {ben_co} có «{', '.join(tu)}»"]


def _canh_bao_doi_lap(a_chuan: str, b_chuan: str) -> list[str]:
    ket_qua: list[str] = []
    for ten, cac_phuong_an in _MAU_DOI_LAP:
        co_a = _phuong_an_xuat_hien(a_chuan, cac_phuong_an)
        co_b = _phuong_an_xuat_hien(b_chuan, cac_phuong_an)
        chi_a, chi_b = co_a - co_b, co_b - co_a
        if chi_a and chi_b:
            tu_a = "/".join(cac_phuong_an[i][0] for i in sorted(chi_a))
            tu_b = "/".join(cac_phuong_an[i][0] for i in sorted(chi_b))
            ket_qua.append(
                f"Lệch cặp đối lập «{ten}»: câu A có «{tu_a}», câu B có «{tu_b}»"
            )
    return ket_qua


def _canh_bao_so_lieu(cau_a: str, cau_b: str) -> list[str]:
    so_a, so_b = _trich_so(cau_a), _trich_so(cau_b)
    if so_a == so_b:
        return []
    chi_a = ", ".join(sorted(so_a - so_b, key=float)) or "-"
    chi_b = ", ".join(sorted(so_b - so_a, key=float)) or "-"
    return [f"Lệch số liệu: chỉ câu A có [{chi_a}], chỉ câu B có [{chi_b}]"]


def kiem_tra_bay(cau_a: str, cau_b: str) -> list[str]:
    for ten, gia_tri in (("cau_a", cau_a), ("cau_b", cau_b)):
        if not isinstance(gia_tri, str):
            raise TypeError(
                f"{ten} phải là chuỗi (str), nhưng nhận được: {type(gia_tri).__name__}"
            )
    a_chuan, b_chuan = _chuan_hoa(cau_a), _chuan_hoa(cau_b)
    return (
        _canh_bao_phu_dinh(a_chuan, b_chuan)
        + _canh_bao_doi_lap(a_chuan, b_chuan)
        + _canh_bao_so_lieu(cau_a, cau_b)
    )


def _chuan_hoa_dap_an_ngan(van_ban: str) -> str:
    return re.sub(r"[^\w+\-*/<>^=!]+", "", _chuan_hoa(van_ban))


def _khac_tap_nhan_y_chu(a_chuan: str, b_chuan: str) -> bool:
    ngoac_a = {m.group(1) or m.group(2) for m in _MAU_NHAN_Y_NGOAC.finditer(a_chuan)}
    ngoac_b = {m.group(1) or m.group(2) for m in _MAU_NHAN_Y_NGOAC.finditer(b_chuan)}
    if (ngoac_a or ngoac_b) and ngoac_a != ngoac_b:
        return True
    don_a = set(_MAU_NHAN_Y_DON.findall(a_chuan))
    don_b = set(_MAU_NHAN_Y_DON.findall(b_chuan))
    return bool(don_a and don_b and don_a != don_b)


def canh_bao_dap_an_mcq(dap_an_moi: str, dap_an_kho: str) -> list[str]:
    """Cảnh báo khi hai câu MCQ có nội dung đáp án đúng khác hẳn nhau."""
    a_chuan, b_chuan = _chuan_hoa(dap_an_moi), _chuan_hoa(dap_an_kho)
    if not a_chuan or not b_chuan or a_chuan == b_chuan:
        return []
    a, b = _chuan_hoa_dap_an_ngan(dap_an_moi), _chuan_hoa_dap_an_ngan(dap_an_kho)
    if a and b:
        if a == b:
            return []
        co_lech_nghiem_trong = bool(
            _canh_bao_phu_dinh(a_chuan, b_chuan)
            or _canh_bao_so_lieu(dap_an_moi, dap_an_kho)
            or set(_MAU_SO_LA_MA.findall(a_chuan)) != set(_MAU_SO_LA_MA.findall(b_chuan))
            or _khac_tap_nhan_y_chu(a_chuan, b_chuan)
        )
        ngan, dai = (a, b) if len(a) <= len(b) else (b, a)
        if not co_lech_nghiem_trong and len(ngan) >= 4 and ngan in dai:
            return []
    return [
        f"Khác đáp án đúng MCQ: mới «{dap_an_moi.strip()}» vs kho «{dap_an_kho.strip()}»"
    ]


def canh_bao_ngu_canh_cha(cha_moi: str, cha_kho: str) -> list[str]:
    """Cảnh báo khi hai câu con có cùng lời hỏi nhưng đề dẫn Cha khác nhau."""
    a_chuan, b_chuan = _chuan_hoa(cha_moi), _chuan_hoa(cha_kho)
    if not a_chuan or not b_chuan or a_chuan == b_chuan:
        return []
    bay_cha = kiem_tra_bay(cha_moi, cha_kho)
    if bay_cha:
        return [f"Ngữ cảnh Cha khác biệt ({r})" for r in bay_cha]
    id_a = set(_MAU_DINH_DANH_ASCII.findall(a_chuan))
    id_b = set(_MAU_DINH_DANH_ASCII.findall(b_chuan))
    if id_a != id_b and (id_a - id_b) and (id_b - id_a):
        return ["Khác ngữ cảnh đề dẫn Cha (khác định danh kỹ thuật)"]
    tok_a, tok_b = set(_MAU_TOKEN_TU.findall(a_chuan)), set(_MAU_TOKEN_TU.findall(b_chuan))
    hop = tok_a | tok_b
    if hop and (len(tok_a & tok_b) / len(hop)) < 0.75:
        return ["Khác ngữ cảnh đề dẫn Cha"]
    return []