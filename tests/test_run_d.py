import numpy as np
import pytest

from scripts import run_d


def test_tinh_cosine_cac_truong_hop():
    assert run_d.tinh_cosine([1, 0], [1, 0]) == pytest.approx(1.0)
    assert run_d.tinh_cosine([1, 0], [0, 1]) == pytest.approx(0.0)
    assert run_d.tinh_cosine([1, 0], [-1, 0]) == pytest.approx(-1.0)
    assert run_d.tinh_cosine([3, 4], [6, 8]) == pytest.approx(1.0)


def test_tinh_cosine_vector_khong():
    with pytest.raises(ValueError, match="độ dài bằng 0"):
        run_d.tinh_cosine(np.zeros(3), [1, 2, 3])


def test_tom_tat_khoang_bo_nhan_rong():
    kq = run_d.tom_tat_khoang({"trung": [0.9, 0.7, 0.8], "tuong_tu": [0.5], "khac": []})
    assert kq == {"trung": (0.7, 0.9), "tuong_tu": (0.5, 0.5)}


def test_nhan_ngan_bay():
    assert run_d.nhan_ngan_bay([]) == "-"
    assert (
        run_d.nhan_ngan_bay(["Lệch số liệu: ...", "Lệch phủ định: ..."])
        == "phủ định+số liệu"
    )
    assert run_d.nhan_ngan_bay(["Lệch cặp đối lập «x»: ..."]) == "đối lập"


def test_dinh_dang_bang_can_le():
    bang = run_d.dinh_dang_bang(
        ["Ma", "Diem"], [["STS_01", "0.9"], ["B", "0.12345"]]
    ).splitlines()
    assert bang[0] == "Ma      Diem"
    assert bang[1] == "------  -------"
    assert bang[2] == "STS_01  0.9"
    assert bang[3] == "B       0.12345"


def test_doc_tham_so_mac_dinh_va_tuy_chon():
    mac_dinh = run_d.doc_tham_so([])
    assert (mac_dinh.nguong_trung, mac_dinh.nguong_nghi_trung) == (0.85, 0.65)
    assert not mac_dinh.chi_buoc_3 and not mac_dinh.nap_tat_ca
    tuy_chon = run_d.doc_tham_so(
        ["--chi-buoc-3", "--nap-tat-ca", "--nguong-trung", "0.9"]
    )
    assert tuy_chon.chi_buoc_3 and tuy_chon.nap_tat_ca and tuy_chon.nguong_trung == 0.9


def test_main_bao_loi_tieng_viet_khi_thieu_file(capsys):
    assert run_d.main(["--chi-buoc-3", "--excel", "khong_co.xlsx"]) == 1
    assert "Không tìm thấy file Excel" in capsys.readouterr().err


def test_main_bao_loi_khi_nguong_sai(capsys):
    assert (
        run_d.main(
            ["--chi-buoc-3", "--nguong-trung", "0.5", "--nguong-nghi-trung", "0.7"]
        )
        == 1
    )
    assert "nguong_nghi_trung" in capsys.readouterr().err