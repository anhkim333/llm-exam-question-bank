from __future__ import annotations

import pytest

from core.str_processing.str import (
    IT_LIEN_QUAN,
    LIEN_QUAN,
    RAT_LIEN_QUAN,
    PhuThuocSTR,
    tim_kiem_lien_quan,
    tinh_diem_lien_quan,
)


def _ung_vien(
    ma_cau_hoi: int,
    diem_cosine: float,
    *,
    ma_mon_hoc: str = "DSA",
    ten_mon_hoc: str = "Cấu trúc dữ liệu & Giải thuật",
    ma_chuong: int = 1,
    ten_chuong: str = "Chương 1",
    ma_muc_do: int = 2,
    ten_muc_do: str = "Thông hiểu",
    clo: str = "CLO2",
    loai_cau: str = "MCQ",
    noi_dung: str = "Câu hỏi mẫu về thuật toán tìm kiếm.",
    dap_an: dict | None = None,
) -> dict:
    return {
        "ma_cau_hoi": ma_cau_hoi,
        "ma_mon_hoc": ma_mon_hoc,
        "ten_mon_hoc": ten_mon_hoc,
        "ma_chuong": ma_chuong,
        "ten_chuong": ten_chuong,
        "ma_muc_do": ma_muc_do,
        "ten_muc_do": ten_muc_do,
        "clo": clo,
        "loai_cau": loai_cau,
        "noi_dung": noi_dung,
        "dap_an": dap_an if dap_an is not None else {},
        "diem_tuong_dong": diem_cosine,
    }


def _tao_pt(danh_sach: list[dict], *, bo_ghi: dict | None = None, ten_model: str = "test-model") -> PhuThuocSTR:
    def _tim_ung_vien(vector, ma_mon_hoc, **kwargs):
        if bo_ghi is not None:
            bo_ghi["ma_mon_hoc"] = ma_mon_hoc
            bo_ghi.update(kwargs)
        return list(danh_sach)

    return PhuThuocSTR(
        ma_hoa=lambda _: [0.1] * 768,
        tim_ung_vien=_tim_ung_vien,
        ten_model=ten_model,
    )


# ---------------------------------------------------------------------------
# 1. Công thức điểm & chuẩn hóa trọng số
# ---------------------------------------------------------------------------


def test_tinh_diem_du_bloom_va_clo():
    diem, m_bloom, m_clo = tinh_diem_lien_quan(
        0.68,
        ma_muc_do_cau=3,
        clo_cau="CLO2",
        bloom_muc_tieu=3,
        clo_muc_tieu="CLO2",
    )
    assert (diem, m_bloom, m_clo) == (0.776, 1.0, 1.0)


def test_tinh_diem_khong_khop_bloom_va_clo():
    diem, m_bloom, m_clo = tinh_diem_lien_quan(
        0.78,
        ma_muc_do_cau=1,
        clo_cau="CLO1",
        bloom_muc_tieu=3,
        clo_muc_tieu="CLO2",
    )
    assert (diem, m_bloom, m_clo) == (0.546, 0.0, 0.0)


def test_chuan_hoa_trong_so_chi_chon_bloom():
    diem, m_bloom, m_clo = tinh_diem_lien_quan(
        0.80,
        ma_muc_do_cau=2,
        clo_cau="CLO1",
        bloom_muc_tieu=2,
        clo_muc_tieu=None,
    )
    # (0.70 * 0.80 + 0.15 * 1.0) / 0.85 = 0.8353
    assert (diem, m_bloom, m_clo) == (0.8353, 1.0, 0.0)


def test_chuan_hoa_trong_so_chi_chon_clo():
    diem, m_bloom, m_clo = tinh_diem_lien_quan(
        0.80,
        ma_muc_do_cau=2,
        clo_cau="CLO1",
        bloom_muc_tieu=None,
        clo_muc_tieu="CLO2",
    )
    # (0.70 * 0.80 + 0.15 * 0.0) / 0.85 = 0.6588
    assert (diem, m_bloom, m_clo) == (0.6588, 0.0, 0.0)


def test_bo_trong_bloom_va_clo_khong_bi_tut_tran():
    diem, m_bloom, m_clo = tinh_diem_lien_quan(
        0.82,
        ma_muc_do_cau=2,
        clo_cau="CLO2",
        bloom_muc_tieu=None,
        clo_muc_tieu="",
    )
    assert (diem, m_bloom, m_clo) == (0.82, 0.0, 0.0)


def test_chuan_hoa_clo_khong_phan_biet_hoa_thuong_va_khoang_trang():
    diem, _, m_clo = tinh_diem_lien_quan(
        0.80,
        ma_muc_do_cau=2,
        clo_cau="  clo 2 ",
        bloom_muc_tieu=None,
        clo_muc_tieu="CLO2",
    )
    assert m_clo == 1.0
    assert diem == 0.8353


@pytest.mark.parametrize(
    ("cos_dau_vao", "ky_vong"),
    [(-0.5, 0.0), (0.0, 0.0), (1.25, 1.0)],
)
def test_kep_bien_diem_cosine(cos_dau_vao, ky_vong):
    diem, _, _ = tinh_diem_lien_quan(cos_dau_vao, ma_muc_do_cau=1, clo_cau="")
    assert diem == ky_vong


# ---------------------------------------------------------------------------
# 2. Xếp hạng lại (Re-ranking), cắt Top-k & hòa điểm
# ---------------------------------------------------------------------------


def test_rerank_cau_khop_bloom_clo_loi_nguoc_dong():
    ung_vien = [
        _ung_vien(1, 0.78, ma_muc_do=1, clo="CLO1"),
        _ung_vien(2, 0.68, ma_muc_do=3, clo="CLO2"),
    ]
    kq = tim_kiem_lien_quan(
        "duyệt đồ thị theo chiều rộng BFS",
        ma_mon_hoc="DSA",
        top_k=2,
        bloom_muc_tieu=3,
        clo_muc_tieu="CLO2",
        phu_thuoc=_tao_pt(ung_vien),
    )

    assert [c.ma_cau_hoi for c in kq.ket_qua] == [2, 1]
    assert kq.ket_qua[0].diem_lien_quan == 0.776
    assert kq.ket_qua[0].phan_tram_lien_quan == 77.6
    assert kq.ket_qua[1].diem_lien_quan == 0.546


def test_hoa_diem_tong_uu_tien_cosine_cao_hon():
    # Câu 10: 0.70 * 0.90 + 0 = 0.6300 (cosine 0.90)
    # Câu 20: 0.70 * 0.6857 + 0.15 = 0.6300 (cosine 0.6857)
    ung_vien = [
        _ung_vien(20, 0.6857, ma_muc_do=2, clo="CLO1"),
        _ung_vien(10, 0.90, ma_muc_do=1, clo="CLO1"),
    ]
    kq = tim_kiem_lien_quan(
        "cây nhị phân tìm kiếm",
        bloom_muc_tieu=2,
        clo_muc_tieu="CLO2",
        phu_thuoc=_tao_pt(ung_vien),
    )

    assert kq.ket_qua[0].diem_lien_quan == kq.ket_qua[1].diem_lien_quan == 0.63
    assert [c.ma_cau_hoi for c in kq.ket_qua] == [10, 20]


def test_cat_dung_top_k_tu_be_loc_tho():
    ung_vien = [_ung_vien(i, 0.50 + i * 0.01) for i in range(1, 21)]
    kq = tim_kiem_lien_quan(
        "ngăn xếp và hàng đợi",
        top_k=5,
        phu_thuoc=_tao_pt(ung_vien),
    )

    assert kq.tong_ung_vien_loc_tho == 20
    assert len(kq.ket_qua) == 5
    assert [c.ma_cau_hoi for c in kq.ket_qua] == [20, 19, 18, 17, 16]


# ---------------------------------------------------------------------------
# 3. Kích thước bể lọc thô, loại trừ câu đang xét & truyền bộ lọc cứng
# ---------------------------------------------------------------------------


def test_tu_dong_lay_be_loc_tho_du_rong_va_bo_qua_cau_hien_tai():
    bo_ghi: dict = {}
    ung_vien = [_ung_vien(7, 0.95), _ung_vien(8, 0.80)]

    kq = tim_kiem_lien_quan(
        "sắp xếp nhanh QuickSort",
        ma_mon_hoc="DSA",
        top_k=15,
        ma_chuong=4,
        loai_cau="MCQ",
        ma_cau_hoi_bo_qua=7,
        phu_thuoc=_tao_pt(ung_vien, bo_ghi=bo_ghi, ten_model="bge-m3"),
    )

    # max(50, 15 * 5) + 1 = 76
    assert bo_ghi["top_k"] == 76
    assert bo_ghi["ma_mon_hoc"] == "DSA"
    assert bo_ghi["ma_chuong"] == 4
    assert bo_ghi["loai_cau"] == "MCQ"
    assert bo_ghi["ten_model"] == "bge-m3"
    assert [c.ma_cau_hoi for c in kq.ket_qua] == [8]
    assert kq.tong_ung_vien_loc_tho == 1


# ---------------------------------------------------------------------------
# 4. Mã hiển thị, nhãn mức liên quan, xuất dict & kiểm tra tham số sai
# ---------------------------------------------------------------------------


def test_ma_hien_thi_uu_tien_ma_excel_roi_moi_fallback():
    ung_vien = [
        _ung_vien(24, 0.85, ma_mon_hoc="DSA", dap_an={}),
        _ung_vien(25, 0.90, ma_mon_hoc="DSA", dap_an={"ma_cau_hoi_excel": "De1_Q25"}),
    ]
    kq = tim_kiem_lien_quan("hàng đợi ưu tiên", phu_thuoc=_tao_pt(ung_vien))

    assert kq.ket_qua[0].ma_hien_thi == "De1_Q25"
    assert kq.ket_qua[1].ma_hien_thi == "DSA-0024"


@pytest.mark.parametrize(
    ("diem", "nhan_ky_vong"),
    [
        (0.75, RAT_LIEN_QUAN),
        (0.7499, LIEN_QUAN),
        (0.50, LIEN_QUAN),
        (0.4999, IT_LIEN_QUAN),
        (0.0, IT_LIEN_QUAN),
    ],
)
def test_gan_nhan_muc_lien_quan_tai_bien(diem, nhan_ky_vong):
    kq = tim_kiem_lien_quan("độ phức tạp thuật toán", phu_thuoc=_tao_pt([_ung_vien(1, diem)]))
    assert kq.ket_qua[0].muc_lien_quan == nhan_ky_vong


def test_to_dict_tra_ve_du_truong_chuan_json():
    kq = tim_kiem_lien_quan("danh sách liên kết đơn", phu_thuoc=_tao_pt([_ung_vien(12, 0.81)]))
    data = kq.to_dict()

    assert data["ma_mon_hoc"] == "DSA"
    assert data["tong_ung_vien_loc_tho"] == 1
    assert data["ket_qua"][0]["ma_cau_hoi"] == 12
    assert data["ket_qua"][0]["ma_hien_thi"] == "DSA-0012"
    assert data["ket_qua"][0]["muc_lien_quan"] == RAT_LIEN_QUAN


@pytest.mark.parametrize("top_k_sai", [0, -3])
def test_top_k_khong_hop_le_bao_loi(top_k_sai):
    with pytest.raises(ValueError):
        tim_kiem_lien_quan("thuật toán Dijkstra", top_k=top_k_sai, phu_thuoc=_tao_pt([]))


@pytest.mark.parametrize("bloom_sai", [0, 5, -1])
def test_bloom_muc_tieu_ngoai_pham_vi_bao_loi(bloom_sai):
    with pytest.raises(ValueError):
        tim_kiem_lien_quan("thuật toán Dijkstra", bloom_muc_tieu=bloom_sai, phu_thuoc=_tao_pt([]))


def test_truy_van_rong_bao_loi():
    with pytest.raises(ValueError):
        tim_kiem_lien_quan("   ???   ", phu_thuoc=_tao_pt([]))