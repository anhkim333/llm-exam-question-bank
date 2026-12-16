from __future__ import annotations

import hashlib
import re
import unicodedata
from typing import Any

KY_TU_WORD: dict[str, str] = {"“": '"', "”": '"', "‘": "'", "’": "'", "—": "-", "–": "-"}
CAC_LUA_CHON: tuple[str, ...] = ("A", "B", "C", "D")

BANG_BLOOM: dict[str, int] = {
    "1": 1, "nhan biet": 1, "nho": 1, "ghi nho": 1, "remember": 1, "knowledge": 1, "de": 1, "co ban": 1,
    "2": 2, "hieu": 2, "thong hieu": 2, "understand": 2, "comprehension": 2, "trung binh": 2,
    "3": 3, "van dung": 3, "ap dung": 3, "apply": 3, "application": 3, "kha": 3,
    "4": 4, "van dung cao": 4, "phan tich": 4, "danh gia": 4, "sang tao": 4,
    "analyze": 4, "analyse": 4, "evaluate": 4, "create": 4, "kho": 4, "nang cao": 4,
}

_NHOM_MCQ: set[str] = {"mcq", "tracnghiem", "tn", "multiplechoice", "singlechoice", "choice", "quiz"}
_NHOM_ESSAY: set[str] = {"essay", "tuluan", "tl", "shortanswer", "open", "code", "baitap"}
_SO_SANG_LUA_CHON: dict[str, str] = {"1": "A", "2": "B", "3": "C", "4": "D"}

_BANG_DAU_OA: dict[str, str] = {"à": "òa", "á": "óa", "ả": "ỏa", "ã": "õa", "ạ": "ọa"}
_BANG_DAU_OE: dict[str, str] = {"è": "òe", "é": "óe", "ẻ": "ỏe", "ẽ": "õe", "ẹ": "ọe"}
_BANG_DAU_UY: dict[str, str] = {"ỳ": "ùy", "ý": "úy", "ỷ": "ủy", "ỹ": "ũy", "ỵ": "ụy"}

_MAU_KY_TU_VO_HINH = re.compile(r"[\u200b-\u200d\ufeff]")
_MAU_TIEN_TO_CHU = re.compile(
    r"^(?:câu\s*hỏi|cau\s*hoi|câu|cau|bài|bai|question|q)\s*\d+\s*(?::|\.(?!\d)|\)|[-–—])\s*",
    re.IGNORECASE,
)
_MAU_TIEN_TO_SO = re.compile(r"^\d+\s*[.)]\s+")
_MAU_DAU_MOI = re.compile(r"(?:o([àáảãạ])|o([èéẻẽẹ])|(?<!q)u([ỳýỷỹỵ]))(?![\w])")
_MAU_CHUONG_SO = re.compile(r"^(?:chuong|ch\.?|chapter|bai|phan)\s*(\d+)\b", re.IGNORECASE)
_MAU_BLOOM_SO = re.compile(r"^(?:(?:muc(?:\s*do)?|level|bloom|b)\s*[:=\-]?)?\s*([1-4])(?:\s*[-:.)].*)?$")
_MAU_CLO = re.compile(r"\b(?:clo|cdr|lo)\s*(\d+)\b", re.IGNORECASE)

_MAU_TIEN_TO_DAP_AN = re.compile(
    r"^(?:dap\s*an(?:\s*dung)?|phuong\s*an(?:\s*dung)?|lua\s*chon|cau|chon|"
    r"answer|correct(?:\s*answer)?|key)\s*[:=\-]?\s*",
    re.IGNORECASE,
)
_MAU_DAP_AN_KY_TU = re.compile(r"^\(?([A-D])\)?(?:$|\s*[.):\-]\s*.*)$", re.IGNORECASE)


def _gom_vi_tri_dau(chuoi_thuong: str) -> str:
    """Quy vị trí dấu thanh tiếng Việt (oa/oe/uy cuối âm tiết) về một chuẩn trước khi băm."""
    def _thay(khop: re.Match[str]) -> str:
        if khop.group(1):
            return _BANG_DAU_OA[khop.group(1)]
        if khop.group(2):
            return _BANG_DAU_OE[khop.group(2)]
        return _BANG_DAU_UY[khop.group(3)]

    return _MAU_DAU_MOI.sub(_thay, chuoi_thuong)


def _chuan_hoa_chuoi_bam(van_ban: str, *, bo_dau_cau_cuoi: bool = True) -> str:
    """Chuẩn hóa chuỗi (NFC, dấu Word, ký tự vô hình, chữ thường, vị trí dấu) trước khi băm SHA-256."""
    s = _MAU_KY_TU_VO_HINH.sub("", unicodedata.normalize("NFC", van_ban))
    for ky_tu_cu, ky_tu_moi in KY_TU_WORD.items():
        s = s.replace(ky_tu_cu, ky_tu_moi)
    s = " ".join(s.split())
    chuoi = _gom_vi_tri_dau(s.casefold())
    return chuoi.strip(".?!,:; ") if bo_dau_cau_cuoi else chuoi.strip()


def tao_ma_bam(noi_dung_sach: str, dap_an_dung_mcq: str = "") -> str:
    """Tạo mã băm SHA-256; nếu là MCQ có đáp án đúng thì ghép thêm để tách câu cùng thân."""
    chuoi_bam = _chuan_hoa_chuoi_bam(noi_dung_sach, bo_dau_cau_cuoi=True)
    da_sach = _chuan_hoa_chuoi_bam(dap_an_dung_mcq, bo_dau_cau_cuoi=False)
    if da_sach:
        chuoi_bam = f"{chuoi_bam}||mcq:{da_sach}"
    return hashlib.sha256(chuoi_bam.encode("utf-8")).hexdigest()


def clean_question(noi_dung_tho: str, dap_an_dung_mcq: str = "") -> dict[str, str]:
    """Làm sạch văn bản câu hỏi (giữ dấu tiếng Việt NFC) và tạo mã băm SHA-256."""
    if not isinstance(noi_dung_tho, str):
        raise ValueError(  # noqa: TRY004
            "Câu hỏi phải là chuỗi (str), nhưng nhận được: " + type(noi_dung_tho).__name__
        )

    van_ban = _MAU_KY_TU_VO_HINH.sub("", unicodedata.normalize("NFC", noi_dung_tho))
    for ky_tu_cu, ky_tu_moi in KY_TU_WORD.items():
        van_ban = van_ban.replace(ky_tu_cu, ky_tu_moi)
    van_ban = " ".join(van_ban.split())
    if van_ban == "":
        raise ValueError("Câu hỏi rỗng hoặc chỉ gồm khoảng trắng.")

    while True:
        truoc_do = van_ban
        van_ban = _MAU_TIEN_TO_CHU.sub("", van_ban)
        van_ban = _MAU_TIEN_TO_SO.sub("", van_ban)
        if van_ban == truoc_do:
            break

    if not any(ky_tu.isalnum() for ky_tu in van_ban):
        raise ValueError("Câu hỏi không còn chữ hoặc số sau khi làm sạch: " + repr(noi_dung_tho))

    ma_bam = tao_ma_bam(van_ban, dap_an_dung_mcq)
    return {"clean_text": van_ban, "content_hash": ma_bam}


def o_thanh_chuoi(gia_tri: Any) -> str:
    """Chuyển ô dữ liệu sang chuỗi sạch; ép số thực nguyên (1.0, '2.0') về '1', '2'."""
    if gia_tri is None:
        return ""
    if isinstance(gia_tri, bool):
        return str(gia_tri)
    if isinstance(gia_tri, float) and gia_tri.is_integer():
        return str(int(gia_tri))
    chuoi = _MAU_KY_TU_VO_HINH.sub("", str(gia_tri)).strip()
    if re.fullmatch(r"\d+\.0+", chuoi):
        return chuoi.split(".", 1)[0]
    return chuoi


def bo_dau_thuong(gia_tri: Any) -> str:
    """Bỏ dấu tiếng Việt, chuẩn hóa ký tự Word, chuyển chữ thường và gộp khoảng trắng."""
    chuoi = "" if gia_tri is None else str(gia_tri).strip()
    for ky_tu_cu, ky_tu_moi in KY_TU_WORD.items():
        chuoi = chuoi.replace(ky_tu_cu, ky_tu_moi)
    chuoi = chuoi.replace("đ", "d").replace("Đ", "D")
    chuoi = "".join(
        ky_tu for ky_tu in unicodedata.normalize("NFD", chuoi)
        if unicodedata.category(ky_tu) != "Mn"
    )
    return re.sub(r"\s+", " ", chuoi.lower()).strip()


def chuan_hoa_khoa_cot(ten_cot: Any) -> str:
    """Chuẩn hóa tên cột/nhãn về chuỗi chữ thường không dấu, chỉ giữ a-z0-9."""
    return re.sub(r"[^a-z0-9]+", "", bo_dau_thuong(ten_cot))


def chuan_hoa_loai_cau(gia_tri: Any, lua_chon: dict[str, str] | None = None) -> str:
    """Quy loại câu hỏi về chuẩn 'MCQ' hoặc 'ESSAY'."""
    khoa = chuan_hoa_khoa_cot(gia_tri)
    if khoa in _NHOM_MCQ:
        return "MCQ"
    if khoa in _NHOM_ESSAY:
        return "ESSAY"
    if lua_chon and any(str(noi_dung_lc or "").strip() for noi_dung_lc in lua_chon.values()):
        return "MCQ"
    return "ESSAY"


def chuan_hoa_chuong(gia_tri: Any) -> str:
    """Chuẩn hóa chương: '01', '1.0', 'Chương 1: Ngăn xếp', 'Ch. 1' -> '1' để khớp thu_tu trong DB."""
    chuoi = o_thanh_chuoi(gia_tri)
    if not chuoi:
        return ""
    if chuoi.isdigit():
        return str(int(chuoi))
    if khop := _MAU_CHUONG_SO.match(bo_dau_thuong(chuoi)):
        return str(int(khop.group(1)))
    return chuoi


def chuan_hoa_bloom(gia_tri: Any) -> int:
    """Chuẩn hóa mức Bloom (số 1..4, chữ Việt/Anh, 'Bloom: 2', '2 – Thông hiểu', 'Mức 3'...) về int 1..4."""
    chuoi = bo_dau_thuong(o_thanh_chuoi(gia_tri))
    if chuoi in BANG_BLOOM:
        return BANG_BLOOM[chuoi]
    if khop := _MAU_BLOOM_SO.match(chuoi):
        return int(khop.group(1))
    raise ValueError(f"Mức Bloom không hợp lệ: {gia_tri!r}.")


def chuan_hoa_clo(gia_tri: Any) -> str:
    """Chuẩn hóa chuẩn đầu ra ('clo 2', 'CLO01', 'CĐR 2 - ...', 'LO2') về 'CLO2'."""
    chuoi = o_thanh_chuoi(gia_tri)
    if not chuoi:
        return ""
    if khop := _MAU_CLO.search(bo_dau_thuong(chuoi)):
        return f"CLO{int(khop.group(1))}"
    return chuoi.upper()


def chuan_hoa_dap_an_mcq(gia_tri: Any, lua_chon: dict[str, str] | None = None) -> str:
    """Chuẩn hóa đáp án MCQ: nhận 'B', '(B)', 'Đáp án – B', 'B. LIFO', nội dung phương án, hoặc 1..4."""
    chuoi_tho = o_thanh_chuoi(gia_tri)
    if not chuoi_tho:
        raise ValueError("Thiếu đáp án đúng (cần thuộc A, B, C, D).")

    chuoi_khong_dau = bo_dau_thuong(chuoi_tho)
    chuoi_rut_gon = _MAU_TIEN_TO_DAP_AN.sub("", chuoi_khong_dau).strip()

    if khop := _MAU_DAP_AN_KY_TU.match(chuoi_rut_gon):
        return khop.group(1).upper()

    if lua_chon:
        cac_nhan_khop = [
            nhan for nhan in CAC_LUA_CHON
            if bo_dau_thuong(lua_chon.get(nhan, "")) == chuoi_khong_dau
        ]
        if len(cac_nhan_khop) == 1:
            return cac_nhan_khop[0]
        if chuoi_rut_gon != chuoi_khong_dau:
            cac_nhan_khop_rut = [
                nhan for nhan in CAC_LUA_CHON
                if bo_dau_thuong(lua_chon.get(nhan, "")) == chuoi_rut_gon
            ]
            if len(cac_nhan_khop_rut) == 1:
                return cac_nhan_khop_rut[0]

    if chuoi_rut_gon in _SO_SANG_LUA_CHON:
        return _SO_SANG_LUA_CHON[chuoi_rut_gon]

    raise ValueError(f"Đáp án đúng '{gia_tri}' phải thuộc A, B, C, D.")