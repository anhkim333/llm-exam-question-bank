from __future__ import annotations

from dataclasses import replace
from typing import Annotated, Any

from fastapi import APIRouter, File, Form, HTTPException, Path, Query, UploadFile

from api.schemas import (
    MAX_BIGINT,
    MAX_INT32,
    CapNhatCauHoiRequest,
    CauHoiPayload,
    KiemTraTrungRequest,
    LuuDanhSachRequest,
    MonHocPayload,
)
from core import db, embed
from core.clean import (
    LOAI_CAU_CHA,
    chuan_hoa_dap_an_mcq,
    clean_question,
    ghep_ngu_canh_cau_con,
    gop_mot_dong,
    tao_ma_bam,
)
from core.exam_generation.models import tao_ma_hien_thi
from core.ingestion import import_data, reader
from core.sts_processing import sts

router = APIRouter(prefix="/api", tags=["Module 1 - Nhập liệu & Kiểm tra trùng (STS)"])

MAX_IMPORT_BYTES = 15 * 1024 * 1024  # 15 MB
MAX_IMPORT_QUESTIONS = 1000


def _chan_tham_so_nul(*gia_tri: str | None) -> None:
    if any(v is not None and "\x00" in v for v in gia_tri):
        raise HTTPException(
            status_code=400,
            detail="Tham số truy vấn chứa ký tự NUL không hợp lệ.",
        )


def _trich_dap_an_mcq(cau: dict[str, Any]) -> str:
    """Lấy nội dung chữ của phương án đúng nếu câu đọc từ file là MCQ hợp lệ."""
    if cau.get("loai_cau") != "MCQ":
        return ""
    lc = cau.get("lua_chon")
    if not isinstance(lc, dict):
        return ""
    try:
        ky_tu = chuan_hoa_dap_an_mcq(cau.get("dap_an"), lc)
    except ValueError:
        return ""
    return str(lc.get(ky_tu) or "").strip()


@router.get("/tong-quan")
def lay_tong_quan():
    """Đếm tổng số câu hỏi đang hoạt động và tổng số học phần."""
    return db.get_overview()


@router.get("/danh-muc")
def lay_danh_muc(ma_mon_hoc: Annotated[str | None, Query(max_length=20)] = None):
    """Lấy danh sách học phần (kèm số câu), chương và 4 mức Bloom cho UI."""
    _chan_tham_so_nul(ma_mon_hoc)
    return db.get_catalog(ma_mon_hoc)


@router.post("/mon-hoc", status_code=201)
def tao_mon_hoc(payload: MonHocPayload):
    """Thêm một học phần mới vào bảng mon_hoc."""
    try:
        return db.create_subject(
            payload.ma_mon_hoc, payload.ten_mon_hoc, payload.mo_ta or None
        )
    except ValueError as err:
        raise HTTPException(status_code=400, detail=str(err)) from err


@router.post("/cau-hoi/kiem-tra-trung")
def kiem_tra_trung_cau_hoi(payload: KiemTraTrungRequest):
    """Kiểm tra trùng lặp ngữ nghĩa 2 tầng (Hash + Vector Top-k) kèm hậu kiểm bẫy."""
    try:
        kq = sts.kiem_tra_trung(
            payload.noi_dung,
            payload.ma_mon_hoc,
            top_k=payload.top_k,
            ghi_log=payload.ghi_log,
            ma_cau_hoi_bo_qua=payload.ma_cau_hoi_bo_qua,
            ma_cau_cha_bo_qua=payload.ma_cau_cha_bo_qua,
            dap_an_dung_moi=payload.dap_an_dung_noi_dung,
            noi_dung_cha=payload.noi_dung_cha,
        )
        return kq.to_dict()
    except ValueError as err:
        raise HTTPException(status_code=400, detail=str(err)) from err


def _dinh_dang_y_con_kho(con: dict[str, Any], ma_mon: str) -> dict[str, Any]:
    raw_da = con.get("dap_an")
    dap_an: dict[str, Any] = raw_da if isinstance(raw_da, dict) else {}
    raw_lc = dap_an.get("lua_chon")
    lua_chon: dict[str, Any] = raw_lc if isinstance(raw_lc, dict) else {}
    return {
        "ma_cau_hoi": int(con["ma_cau_hoi"]),
        "ma_hien_thi": tao_ma_hien_thi(con, ma_mon),
        "ma_cau_cha": con.get("ma_cau_cha"),
        "thu_tu_y": con.get("thu_tu_y"),
        "ma_chuong": con.get("ma_chuong"),
        "thu_tu_chuong": con.get("thu_tu_chuong"),
        "ten_chuong": str(con.get("ten_chuong") or ""),
        "ma_muc_do": con.get("ma_muc_do"),
        "ten_muc_do": str(con.get("ten_muc_do") or ""),
        "clo": str(con.get("clo") or dap_an.get("clo") or ""),
        "loai_cau": str(con.get("loai_cau") or dap_an.get("loai_cau") or "ESSAY").upper(),
        "trong_so": dap_an.get("trong_so"),
        "noi_dung": str(con.get("noi_dung") or ""),
        "lua_chon": lua_chon,
        "dap_an_dung": str(dap_an.get("dap_an_dung") or ""),
    }


def _dinh_dang_don_vi_kho(item: dict[str, Any], ma_mon: str) -> dict[str, Any]:
    raw_da = item.get("dap_an")
    dap_an: dict[str, Any] = raw_da if isinstance(raw_da, dict) else {}
    raw_lc = dap_an.get("lua_chon")
    lua_chon: dict[str, Any] = raw_lc if isinstance(raw_lc, dict) else {}
    mon = str(item.get("ma_mon_hoc") or ma_mon).strip().upper()
    return {
        "ma_cau_hoi": int(item["ma_cau_hoi"]),
        "ma_hien_thi": tao_ma_hien_thi(item, mon),
        "la_nhom": bool(item.get("la_nhom")),
        "ma_mon_hoc": mon,
        "ma_chuong": item.get("ma_chuong"),
        "thu_tu_chuong": item.get("thu_tu_chuong"),
        "ten_chuong": str(item.get("ten_chuong") or ""),
        "ma_muc_do": item.get("ma_muc_do"),
        "ten_muc_do": str(item.get("ten_muc_do") or ""),
        "clo": str(item.get("clo") or dap_an.get("clo") or ""),
        "loai_cau": str(item.get("loai_cau") or dap_an.get("loai_cau") or "ESSAY").upper(),
        "kieu_hien_thi": str(item.get("kieu_hien_thi") or dap_an.get("kieu_hien_thi") or "").lower(),
        "trong_so": dap_an.get("trong_so"),
        "noi_dung": str(item.get("noi_dung") or ""),
        "lua_chon": lua_chon,
        "dap_an_dung": str(dap_an.get("dap_an_dung") or ""),
        "ngay_tao": str(item.get("ngay_tao") or ""),
        "so_de_dang_dung": int(item.get("so_de_dang_dung") or 0),
        "cac_y_con": [
            _dinh_dang_y_con_kho(c, mon) for c in (item.get("cac_y_con") or [])
        ],
    }


@router.get("/cau-hoi")
def danh_sach_cau_hoi(
    ma_mon_hoc: Annotated[str, Query(min_length=1, max_length=20)],
    chuong: Annotated[int | None, Query(ge=1, le=MAX_INT32)] = None,
    bloom: Annotated[int | None, Query(ge=1, le=4)] = None,
    loai_cau: Annotated[str | None, Query(max_length=30)] = None,
    tu_khoa: Annotated[str | None, Query(max_length=500)] = None,
    trang: Annotated[int, Query(ge=1, le=MAX_INT32)] = 1,
    kich_thuoc_trang: Annotated[int, Query(ge=1, le=50)] = 20,
):
    """Duyệt kho câu hỏi chỉ-đọc theo trang ở cấp đơn vị gốc, kèm đủ ý con của nhóm Cha–Con."""
    _chan_tham_so_nul(ma_mon_hoc, loai_cau, tu_khoa)
    ma_mon = ma_mon_hoc.strip().upper()
    if not ma_mon:
        raise HTTPException(status_code=400, detail="Mã học phần không được để trống.")
    try:
        kq = db.list_questions(
            ma_mon,
            ma_chuong=chuong,
            bloom=bloom,
            loai_cau=loai_cau,
            tu_khoa=tu_khoa,
            trang=trang,
            kich_thuoc_trang=kich_thuoc_trang,
        )
    except ValueError as err:
        raise HTTPException(status_code=400, detail=str(err)) from err

    return {
        "tong_don_vi": kq["tong_don_vi"],
        "tong_cau_hoi": kq["tong_cau_hoi"],
        "trang": kq["trang"],
        "kich_thuoc_trang": kq["kich_thuoc_trang"],
        "tong_trang": kq["tong_trang"],
        "danh_sach": [
            _dinh_dang_don_vi_kho(item, ma_mon) for item in kq["danh_sach"]
        ],
    }


@router.post("/cau-hoi", status_code=201)
def them_mot_cau_hoi(payload: CauHoiPayload):
    """Lưu một câu hỏi nhập tay vào PostgreSQL."""
    try:
        return import_data.luu_mot_cau(payload.model_dump(), payload.ma_mon_hoc)
    except ValueError as err:
        raise HTTPException(status_code=400, detail=str(err)) from err


@router.put("/cau-hoi/{ma_cau_hoi}")
def cap_nhat_cau_hoi(
    payload: CapNhatCauHoiRequest,
    ma_cau_hoi: Annotated[int, Path(ge=1, le=MAX_BIGINT)],
):
    """Cập nhật an toàn nội dung/metadata câu đơn hoặc khối nhóm và tự động re-hash / re-embed."""
    try:
        kq = import_data.cap_nhat_cau_hoi(ma_cau_hoi, payload.model_dump())
    except LookupError as err:
        raise HTTPException(status_code=404, detail=str(err)) from err
    except ValueError as err:
        raise HTTPException(status_code=400, detail=str(err)) from err

    don_vi = kq["don_vi"]
    ma_mon = str(don_vi.get("ma_mon_hoc") or "")
    return {
        "trang_thai": kq["trang_thai"],
        "ma_cau_hoi": kq["ma_cau_hoi"],
        "la_nhom": kq["la_nhom"],
        "da_tinh_lai_vector": kq["da_tinh_lai_vector"],
        "don_vi": _dinh_dang_don_vi_kho(don_vi, ma_mon),
    }


@router.delete("/cau-hoi/{ma_cau_hoi}")
def xoa_mem_cau_hoi(ma_cau_hoi: Annotated[int, Path(ge=1, le=MAX_BIGINT)]):
    """Xóa mềm câu đơn hoặc toàn bộ khối nhóm Cha–Con (giữ nguyên đề thi đã lưu)."""
    try:
        kq = db.soft_delete_question(ma_cau_hoi)
    except ValueError as err:
        raise HTTPException(status_code=400, detail=str(err)) from err
    if kq is None:
        raise HTTPException(
            status_code=404,
            detail="Không tìm thấy câu hỏi hoặc câu hỏi đã bị xóa.",
        )
    return kq


@router.post("/cau-hoi/import/xem-truoc")
def xem_truoc_file_import(
    file: Annotated[UploadFile, File(...)],
    ma_mon_hoc: Annotated[str, Form()] = "DSA",
    kiem_tra_sts: Annotated[bool, Form()] = True,
):
    """Đọc file .xlsx / .docx tải lên từ client và quét trùng STS từng câu trước khi lưu."""
    _chan_tham_so_nul(ma_mon_hoc, file.filename)
    ma_mon = ma_mon_hoc.strip().upper()
    if not ma_mon or len(ma_mon) > 20:
        raise HTTPException(
            status_code=400,
            detail="Mã học phần không được để trống và tối đa 20 ký tự.",
        )

    try:
        noi_dung_bytes = file.file.read(MAX_IMPORT_BYTES + 1)
    finally:
        file.file.close()

    if not noi_dung_bytes:
        raise HTTPException(status_code=400, detail="File tải lên rỗng.")
    if len(noi_dung_bytes) > MAX_IMPORT_BYTES:
        gioi_han_mb = MAX_IMPORT_BYTES // (1024 * 1024)
        raise HTTPException(
            status_code=413,
            detail=f"File vượt quá giới hạn {gioi_han_mb} MB.",
        )

    if not db.subject_exists(ma_mon):
        raise HTTPException(
            status_code=400,
            detail=f"Học phần '{ma_mon}' chưa tồn tại trong cơ sở dữ liệu. Hãy tạo học phần trước.",
        )

    try:
        cac_cau, loi_doc = reader.doc_file_client(
            noi_dung_bytes, file.filename or ""
        )
    except ValueError as err:
        raise HTTPException(status_code=400, detail=str(err)) from err

    if len(cac_cau) > MAX_IMPORT_QUESTIONS:
        raise HTTPException(
            status_code=422,
            detail=(
                f"Mỗi lần chỉ nhập tối đa {MAX_IMPORT_QUESTIONS} câu hỏi "
                f"(file hiện có {len(cac_cau)} câu)."
            ),
        )

    ban_nhap: list[dict[str, Any]] = []
    da_thay_hash: dict[str, tuple[int, str, str]] = {}
    ds_van_ban_sts: list[str] = []

    for idx, cau in enumerate(cac_cau, start=1):
        loai_cau = str(cau.get("loai_cau") or "").strip().upper()
        if loai_cau in LOAI_CAU_CHA:
            try:
                clean_question(str(cau.get("noi_dung") or ""))
            except ValueError as err:
                loi_doc.append(f"Câu {idx}: {err}")
                continue
            ban_nhap.append(
                {
                    "idx_goc": idx,
                    "cau_hoi": cau,
                    "kiem_tra_sts": None,
                    "sts_input": None,
                }
            )
            continue

        dap_an_mcq = _trich_dap_an_mcq(cau)
        noi_dung_cha = str(cau.get("noi_dung_cha") or "").strip()
        try:
            da_sach = clean_question(str(cau.get("noi_dung") or ""), dap_an_mcq)
            if noi_dung_cha:
                cha_sach = clean_question(noi_dung_cha)["clean_text"]
                van_ban_embed = ghep_ngu_canh_cau_con(cha_sach, da_sach["clean_text"])
                ma_bam = tao_ma_bam(van_ban_embed, dap_an_mcq)
            else:
                van_ban_embed = gop_mot_dong(da_sach["clean_text"])
                ma_bam = da_sach["content_hash"]
        except ValueError as err:
            loi_doc.append(f"Câu {idx}: {err}")
            continue

        cau_sach = da_sach["clean_text"]
        ma_nhom_cau = str(cau.get("ma_nhom") or "").strip().upper()
        sts_info = None
        sts_input: tuple[str, str] | None = None
        trung_noi_bo = da_thay_hash.get(ma_bam)
        if trung_noi_bo is not None and not (
            ma_nhom_cau and ma_nhom_cau == trung_noi_bo[2]
        ):
            thu_tu_goc, noi_dung_goc, _ = trung_noi_bo
            sts_info = sts.KetQuaKiemTra(
                ket_luan=sts.TRUNG,
                trung_hash=True,
                thuat_toan="HASH_NOI_BO",
                diem_cao_nhat=1.0,
                ung_vien=[
                    sts.UngVien(
                        ma_cau_hoi=0,
                        noi_dung=noi_dung_goc,
                        diem_cosine=1.0,
                        ket_luan=sts.TRUNG,
                        ket_luan_tho=sts.TRUNG,
                        ma_hien_thi=f"FILE-#{thu_tu_goc}",
                        phan_tram_tuong_dong=100.0,
                        ten_chuong="Trùng trong cùng file import",
                    )
                ],
                noi_dung_da_lam_sach=cau_sach,
            ).to_dict()
        else:
            da_thay_hash.setdefault(
                ma_bam, (len(ban_nhap) + 1, cau_sach, ma_nhom_cau)
            )
            if kiem_tra_sts:
                sts_input = (dap_an_mcq, noi_dung_cha)
                ds_van_ban_sts.append(van_ban_embed)

        ban_nhap.append(
            {
                "idx_goc": idx,
                "cau_hoi": cau,
                "kiem_tra_sts": sts_info,
                "sts_input": sts_input,
            }
        )

    pt_lo: sts.PhuThuoc | None = None
    if kiem_tra_sts and ds_van_ban_sts:
        ds_duy_nhat = list(dict.fromkeys(ds_van_ban_sts))
        cache_vec: dict[str, Any] = {}
        da_embed_lo = False

        def _ma_hoa_theo_lo(van_ban: str) -> Any:
            nonlocal da_embed_lo
            if not da_embed_lo:
                da_embed_lo = True
                cac_vec = embed.embed_many(ds_duy_nhat)
                for vb, vec in zip(ds_duy_nhat, cac_vec):
                    cache_vec[vb] = vec
            if van_ban in cache_vec:
                return cache_vec[van_ban]
            vec_phu = embed.embed_many([van_ban])[0]
            cache_vec[van_ban] = vec_phu
            return vec_phu

        pt_lo = replace(sts.tao_phu_thuoc_that(), ma_hoa=_ma_hoa_theo_lo)

    ket_qua_tung_cau: list[dict[str, Any]] = []
    for muc in ban_nhap:
        sts_info = muc["kiem_tra_sts"]
        if muc["sts_input"] is not None:
            dap_an_mcq, noi_dung_cha = muc["sts_input"]
            try:
                sts_info = sts.kiem_tra_trung(
                    muc["cau_hoi"]["noi_dung"],
                    ma_mon,
                    top_k=3,
                    ghi_log=False,
                    dap_an_dung_moi=dap_an_mcq,
                    noi_dung_cha=noi_dung_cha,
                    phu_thuoc=pt_lo,
                ).to_dict()
            except ValueError as err:
                loi_doc.append(f"Câu {muc['idx_goc']}: {err}")
                continue

        ket_qua_tung_cau.append(
            {
                "thu_tu": len(ket_qua_tung_cau) + 1,
                "cau_hoi": muc["cau_hoi"],
                "kiem_tra_sts": sts_info,
            }
        )

    return {
        "ten_file": file.filename,
        "tong_doc_duoc": len(ket_qua_tung_cau),
        "loi_doc_file": loi_doc,
        "danh_sach": ket_qua_tung_cau,
    }


@router.post("/cau-hoi/import/luu")
def luu_file_import(payload: LuuDanhSachRequest):
    """Lưu danh sách câu hỏi đã duyệt sau bước xem trước file import."""
    if not payload.danh_sach:
        raise HTTPException(
            status_code=400,
            detail="Danh sách câu hỏi cần lưu đang rỗng.",
        )
    if len(payload.danh_sach) > MAX_IMPORT_QUESTIONS:
        raise HTTPException(
            status_code=422,
            detail=(
                f"Chỉ cho phép lưu tối đa {MAX_IMPORT_QUESTIONS} câu hỏi mỗi lần "
                f"(nhận được {len(payload.danh_sach)} câu)."
            ),
        )

    try:
        return import_data.luu_nhieu_cau(
            payload.danh_sach,
            payload.ma_mon_hoc,
            chuong_mac_dinh=payload.chuong_mac_dinh,
            bloom_mac_dinh=payload.bloom_mac_dinh,
            clo_mac_dinh=payload.clo_mac_dinh,
        )
    except ValueError as err:
        raise HTTPException(status_code=400, detail=str(err)) from err