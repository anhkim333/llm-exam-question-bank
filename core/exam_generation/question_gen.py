from __future__ import annotations

import logging
import random
from typing import Any

from core.exam_generation.models import (
    NGUONG_TUONG_DONG_MAC_DINH,
    SO_BUOC_DUYET_TOI_DA,
    SO_DE_LOAI_TRU_MAC_DINH,
    TONG_DIEM_MAC_DINH,
    CauHoiTrongDe,
    ExamUnit,
    KetQuaSinhDe,
    MaDeThi,
    MaTranDeThi,
    PhuThuocSinhDe,
    gom_thanh_khoi,
    kiem_tra_ma_tran,
)
from core.exam_generation.solver import (
    giai_chon_cau,
    khoi_hop_le_tinh,
    kiem_tra_kha_thi,
    xay_do_thi_xung_dot,
)
from core.exam_generation.variants import (
    chuyen_sang_cau_trong_de,
    co_the_dao_lua_chon,
    phan_bo_diem,
    sinh_cac_ma_de,
    tong_hop_thong_ke,
)

logger = logging.getLogger(__name__)

__all__ = [
    "NGUONG_TUONG_DONG_MAC_DINH",
    "SO_BUOC_DUYET_TOI_DA",
    "SO_DE_LOAI_TRU_MAC_DINH",
    "TONG_DIEM_MAC_DINH",
    "CauHoiTrongDe",
    "ExamUnit",
    "KetQuaSinhDe",
    "MaDeThi",
    "MaTranDeThi",
    "PhuThuocSinhDe",
    "co_the_dao_lua_chon",
    "gom_thanh_khoi",
    "kiem_tra_kha_thi",
    "kiem_tra_ma_tran",
    "phan_bo_diem",
    "sinh_cac_ma_de",
    "sinh_de_tu_dong",
    "tao_phu_thuoc_that",
]


def tao_phu_thuoc_that() -> PhuThuocSinhDe:
    from core import db

    return PhuThuocSinhDe(
        lay_ung_vien=db.get_exam_candidates,
        lay_cap_xung_dot=db.get_conflict_pairs,
        lay_cap_giong_nhat=db.get_max_pair_similarity,
    )


def _ket_qua_that_bai(
    ma_tran: MaTranDeThi,
    *,
    seed: int,
    so_ung_vien: int,
    so_cap_xung_dot: int,
    loi_kha_thi: list[str],
) -> KetQuaSinhDe:
    return KetQuaSinhDe(
        kha_thi=False,
        ma_mon_hoc=ma_tran.ma_mon_hoc,
        tieu_de=ma_tran.tieu_de,
        thoi_gian_lam_bai=ma_tran.thoi_gian_lam_bai,
        tong_so_cau=ma_tran.tong_so_cau,
        tong_diem=ma_tran.tong_diem,
        seed=seed,
        nguong_tuong_dong_toi_da=ma_tran.nguong_tuong_dong_toi_da,
        so_ung_vien_hop_le=so_ung_vien,
        so_cap_xung_dot=so_cap_xung_dot,
        loi_kha_thi=loi_kha_thi,
    )


def _loc_ung_vien_tinh(
    ung_vien: list[dict[str, Any]],
    ma_tran: MaTranDeThi,
) -> list[dict[str, Any]]:
    """Loại sớm theo cấp Khối nguyên tử: chỉ giữ khối mà toàn bộ ý con thỏa ràng buộc tĩnh."""
    ket_qua: list[dict[str, Any]] = []
    for khoi in gom_thanh_khoi(ung_vien):
        if khoi_hop_le_tinh(khoi, ma_tran):
            ket_qua.extend(khoi.cac_cau)
    return ket_qua


def sinh_de_tu_dong(
    ma_tran_tho: MaTranDeThi,
    *,
    phu_thuoc: PhuThuocSinhDe | None = None,
) -> KetQuaSinhDe:
    """Điều phối Giai đoạn 1 (Xem trước): Pre-check -> Xung đột -> Giải chọn -> Đảo mã đề."""
    ma_tran = kiem_tra_ma_tran(ma_tran_tho)
    seed_chay = (
        ma_tran.seed
        if ma_tran.seed is not None
        else random.SystemRandom().randint(1, 999_999_999)
    )
    pt = phu_thuoc or tao_phu_thuoc_that()

    ung_vien_tho = pt.lay_ung_vien(
        ma_tran.ma_mon_hoc,
        loai_cau=ma_tran.loai_cau,
        exclude_last_n_exams=ma_tran.loai_tru_n_de_gan_nhat,
    )
    ung_vien = _loc_ung_vien_tinh(ung_vien_tho, ma_tran)

    loi_kha_thi = kiem_tra_kha_thi(ung_vien, ma_tran)
    if loi_kha_thi:
        return _ket_qua_that_bai(
            ma_tran,
            seed=seed_chay,
            so_ung_vien=len(ung_vien),
            so_cap_xung_dot=0,
            loi_kha_thi=loi_kha_thi,
        )

    cac_id = [int(u["ma_cau_hoi"]) for u in ung_vien]
    cac_cap_xung_dot = (
        pt.lay_cap_xung_dot(cac_id, ma_tran.nguong_tuong_dong_toi_da)
        if len(cac_id) >= 2
        else []
    )
    do_thi_xung_dot = xay_do_thi_xung_dot(cac_cap_xung_dot)

    trang_thai_giai: dict[str, bool] = {}
    cac_cau_chon = giai_chon_cau(
        ung_vien,
        do_thi_xung_dot,
        ma_tran,
        seed_chay,
        trang_thai_dung=trang_thai_giai,
    )
    if cac_cau_chon is None:
        if trang_thai_giai.get("het_ngan_sach"):
            thong_diep = (
                "Hết thời gian/ngân sách tìm kiếm tổ hợp câu hỏi cho ma trận hiện tại. "
                "Hãy thử bấm sinh lại hoặc giảm bớt số ràng buộc Chương/CLO/Bloom."
            )
        else:
            thong_diep = (
                "Không tìm được tổ hợp câu hỏi thỏa đồng thời ma trận và ràng buộc tránh trùng ý "
                f"(có {len(cac_cap_xung_dot)} cặp vượt ngưỡng {ma_tran.nguong_tuong_dong_toi_da:.2f}). "
                "Hãy thử nới ngưỡng tương đồng, giảm số đề loại trừ hoặc nới khoảng Chương/CLO."
            )
        return _ket_qua_that_bai(
            ma_tran,
            seed=seed_chay,
            so_ung_vien=len(ung_vien),
            so_cap_xung_dot=len(cac_cap_xung_dot),
            loi_kha_thi=[thong_diep],
        )

    de_goc = chuyen_sang_cau_trong_de(
        cac_cau_chon, ma_tran.ma_mon_hoc, ma_tran.tong_diem
    )
    cac_ma_de = sinh_cac_ma_de(
        de_goc, so_ma_de=ma_tran.so_ma_de, khoa_ngau_nhien=seed_chay
    )

    cap_giong_nhat: dict[str, Any] | None = None
    diem_max: float | None = None
    if pt.lay_cap_giong_nhat is not None and len(de_goc) >= 2:
        cap_giong_nhat = pt.lay_cap_giong_nhat([c.ma_cau_hoi for c in de_goc])
        if cap_giong_nhat is not None:
            diem_max = round(float(cap_giong_nhat["diem_tuong_dong"]), 4)

    logger.info(
        "sinh_de_tu_dong: mon=%s, tong=%d, uv=%d, xung_dot=%d, ma_de=%d, seed=%d",
        ma_tran.ma_mon_hoc,
        len(de_goc),
        len(ung_vien),
        len(cac_cap_xung_dot),
        len(cac_ma_de),
        seed_chay,
    )
    return KetQuaSinhDe(
        kha_thi=True,
        ma_mon_hoc=ma_tran.ma_mon_hoc,
        tieu_de=ma_tran.tieu_de,
        thoi_gian_lam_bai=ma_tran.thoi_gian_lam_bai,
        tong_so_cau=len(de_goc),
        tong_diem=ma_tran.tong_diem,
        seed=seed_chay,
        nguong_tuong_dong_toi_da=ma_tran.nguong_tuong_dong_toi_da,
        so_ung_vien_hop_le=len(ung_vien),
        so_cap_xung_dot=len(cac_cap_xung_dot),
        diem_tuong_dong_cao_nhat_trong_de=diem_max,
        cap_giong_nhat_trong_de=cap_giong_nhat,
        de_goc=de_goc,
        cac_ma_de=cac_ma_de,
        thong_ke=tong_hop_thong_ke(de_goc),
    )