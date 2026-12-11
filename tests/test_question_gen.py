from __future__ import annotations
from collections import Counter
import pytest

from core.exam_generation.question_gen import(
    MaTranDeThi,
    PhuThuocSinhDe,
    kiem_tra_ma_tran,
    phan_bo_diem,
    sinh_de_tu_dong,
)


def _uv(
    ma: int,
    *,
    bloom: int = 1,
    chuong: int = 1,
    clo: str = "CLO1",
    loai: str = "MCQ",
    da_dung: int = 0,
    dap_an_dung: str = "B",
    lua_chon: dict[str, str] | None = None,
) -> dict:
    if loai == "MCQ":
        lc = lua_chon or {"A": f"A-{ma}", "B": f"B-{ma}", "C": f"C-{ma}", "D": f"D-{ma}"}
        dap_an = {"loai_cau": "MCQ", "clo": clo, "lua_chon": lc, "dap_an_dung": dap_an_dung}
    else:
        dap_an = {"loai_cau": "ESSAY", "clo": clo, "dap_an_dung": f"Hướng dẫn {ma}"}
    return {
        "ma_cau_hoi": ma,
        "ma_mon_hoc": "DSA",
        "ten_mon_hoc": "Cấu trúc dữ liệu và Giải thuật",
        "ma_chuong": chuong,
        "thu_tu_chuong": chuong,
        "ten_chuong": f"Chương {chuong}",
        "ma_muc_do": bloom,
        "ten_muc_do": {1: "Nhận biết", 2: "Thông hiểu", 3: "Vận dụng", 4: "Vận dụng cao"}[bloom],
        "clo": clo,
        "loai_cau": loai,
        "noi_dung": f"Nội dung câu hỏi #{ma}",
        "dap_an": dap_an,
        "so_lan_da_dung": da_dung,
    }


def _pt(ung_vien: list[dict], xung_dot: list[tuple[int, int, float]] | None = None, cap_max: dict | None = None):
    return PhuThuocSinhDe(
        lay_ung_vien=lambda mon, loai_cau=None, exclude_last_n_exams=0: [
            u for u in ung_vien if loai_cau is None or u["loai_cau"] == loai_cau
        ],
        lay_cap_xung_dot=lambda ids, nguong: list(xung_dot or []),
        lay_cap_giong_nhat=lambda ids: cap_max,
    )


@pytest.mark.parametrize(
    "ma_tran_sai",
    [
        MaTranDeThi("", "Đề 1", 5),
        MaTranDeThi("DSA", "", 5),
        MaTranDeThi("DSA", "Đề 1", 0),
        MaTranDeThi("DSA", "Đề 1", 5, phan_bo_bloom={1: 2, 2: 2}),
        MaTranDeThi("DSA", "Đề 1", 5, phan_bo_bloom={5: 5}),
        MaTranDeThi("DSA", "Đề 1", 5, rang_buoc_chuong={1: (4, 5), 2: (3, 5)}),
        MaTranDeThi("DSA", "Đề 1", 5, rang_buoc_clo={"CLO1": (3, 2)}),
        MaTranDeThi("DSA", "Đề 1", 5, nguong_tuong_dong_toi_da=1.5),
        MaTranDeThi("DSA", "Đề 1", 5, so_ma_de=0),
        MaTranDeThi("DSA", "Đề 1", 5, loai_cau="MCQ", so_cau_loai={"MCQ": 3, "ESSAY": 2}),
    ],
)
def test_kiem_tra_ma_tran_sai_bao_loi(ma_tran_sai):
    with pytest.raises(ValueError):
        kiem_tra_ma_tran(ma_tran_sai)


def test_precheck_bao_thieu_cau_theo_bloom_va_chuong():
    uv = [_uv(i, bloom=1, chuong=1) for i in range(1, 6)] + [_uv(6, bloom=4, chuong=2)]
    kq = sinh_de_tu_dong(
        MaTranDeThi(
            "DSA",
            "Đề thiếu câu",
            6,
            phan_bo_bloom={1: 4, 4: 2},
            rang_buoc_chuong={2: (2, 3)},
        ),
        phu_thuoc=_pt(uv),
    )
    assert kq.kha_thi is False
    assert any("Bloom 4" in s for s in kq.loi_kha_thi)
    assert any("Chương 2" in s for s in kq.loi_kha_thi)


def test_tranh_cap_xung_dot_trong_cung_de():
    uv = [_uv(1, bloom=1), _uv(2, bloom=1), _uv(3, bloom=1)]
    kq = sinh_de_tu_dong(
        MaTranDeThi("DSA", "Đề tránh trùng", 2, phan_bo_bloom={1: 2}, seed=99),
        phu_thuoc=_pt(
            uv,
            xung_dot=[(1, 2, 0.88)],
            cap_max={"ma_cau_a": 1, "ma_cau_b": 3, "diem_tuong_dong": 0.42},
        ),
    )
    assert kq.kha_thi is True
    ids = {c.ma_cau_hoi for c in kq.de_goc}
    assert not ({1, 2} <= ids)
    assert 3 in ids
    assert kq.diem_tuong_dong_cao_nhat_trong_de == 0.42


def test_xung_dot_day_khong_co_nghiem_bao_ro():
    uv = [_uv(1, bloom=1), _uv(2, bloom=1), _uv(3, bloom=1)]
    kq = sinh_de_tu_dong(
        MaTranDeThi("DSA", "Đề xung đột dày", 2, phan_bo_bloom={1: 2}, seed=1),
        phu_thuoc=_pt(uv, xung_dot=[(1, 2, 0.90), (2, 3, 0.90), (1, 3, 0.90)]),
    )
    assert kq.kha_thi is False
    assert kq.so_cap_xung_dot == 3
    assert len(kq.loi_kha_thi) == 1


def test_uu_tien_cau_it_dung_gan_day():
    uv = [_uv(1, da_dung=5), _uv(2, da_dung=4), _uv(3, da_dung=0), _uv(4, da_dung=0)]
    kq = sinh_de_tu_dong(
        MaTranDeThi("DSA", "Đề ưu tiên mới", 2, seed=7),
        phu_thuoc=_pt(uv),
    )
    assert kq.kha_thi is True
    assert {c.ma_cau_hoi for c in kq.de_goc} == {3, 4}


def test_giai_ma_tran_day_du_va_tai_lap_theo_seed():
    uv = [
        _uv(i, bloom=(i % 2) + 1, chuong=(i % 2) + 1, clo=f"CLO{(i % 2) + 1}", loai="MCQ")
        for i in range(1, 9)
    ] + [
        _uv(i, bloom=3, chuong=2, clo="CLO2", loai="ESSAY")
        for i in range(9, 13)
    ]
    mt = MaTranDeThi(
        "DSA",
        "Đề giữa kỳ",
        6,
        phan_bo_bloom={1: 2, 2: 2, 3: 2},
        rang_buoc_chuong={1: (1, 3), 2: (3, 5)},
        rang_buoc_clo={"CĐR 2": (2, 5)},
        so_cau_loai={"MCQ": 4, "ESSAY": 2},
        so_ma_de=3,
        seed=20261211,
    )
    kq1 = sinh_de_tu_dong(mt, phu_thuoc=_pt(uv))
    kq2 = sinh_de_tu_dong(mt, phu_thuoc=_pt(uv))

    assert kq1.kha_thi is True
    assert kq1.to_dict() == kq2.to_dict()
    assert [c.loai_cau for c in kq1.de_goc] == ["MCQ", "MCQ", "MCQ", "MCQ", "ESSAY", "ESSAY"]
    assert Counter(c.ma_muc_do for c in kq1.de_goc) == {1: 2, 2: 2, 3: 2}
    assert [md.ma_de for md in kq1.cac_ma_de] == ["101", "102", "103"]

    # Kiểm tra đảo đáp án MCQ vẫn khớp đúng nội dung đáp án gốc ("B-<id>")
    for md in kq1.cac_ma_de:
        assert [c.loai_cau for c in md.cac_cau] == ["MCQ", "MCQ", "MCQ", "MCQ", "ESSAY", "ESSAY"]
        for c in md.cac_cau:
            if c.loai_cau == "MCQ":
                assert c.lua_chon[c.dap_an_dung] == f"B-{c.ma_cau_hoi}"
                assert md.bang_dap_an[c.thu_tu] == c.dap_an_dung


def test_khong_dao_phuong_an_co_tat_ca_cac_phuong_an_tren():
    uv = [
        _uv(
            26,
            loai="MCQ",
            dap_an_dung="D",
            lua_chon={
                "A": "Con trái < Gốc",
                "B": "Con phải > Gốc",
                "C": "Cây cân bằng",
                "D": "Tất cả các phương án trên đều sai",
            },
        )
    ]
    kq = sinh_de_tu_dong(
        MaTranDeThi("DSA", "Test giữ cố định D", 1, so_ma_de=4, seed=123),
        phu_thuoc=_pt(uv),
    )
    assert kq.kha_thi is True
    for md in kq.cac_ma_de:
        assert md.cac_cau[0].lua_chon["D"] == "Tất cả các phương án trên đều sai"
        assert md.cac_cau[0].dap_an_dung == "D"


@pytest.mark.parametrize("so_cau", [1, 3, 7, 15, 30, 40])
def test_phan_bo_diem_tong_chinh_xac_10(so_cau):
    cac_diem = phan_bo_diem(so_cau, 10.0)
    assert len(cac_diem) == so_cau
    assert round(sum(cac_diem), 2) == 10.0