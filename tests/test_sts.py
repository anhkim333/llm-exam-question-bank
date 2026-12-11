import json
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import Mock

import openpyxl
import pytest

from core import clean, import_data, reader, sts, sts_rules
from core.sts_processing.sts import MOI, NGHI_TRUNG, TRUNG

FILE_EXCEL_THAT = Path(__file__).resolve().parent.parent / "data" / "kho_cau_hoi.xlsx"

STS_01 = (
    "Cơ chế hoạt động của cấu trúc dữ liệu Ngăn xếp (Stack) là gì?",
    "Nguyên lý hoạt động của cấu trúc dữ liệu Ngăn xếp (Stack) là gì?",
)
STS_02 = (
    "Phương pháp duyệt cây nào sau đây sẽ cho kết quả là một dãy số tăng dần nếu áp dụng trên cây BST?",
    "Phép duyệt nào trên Cây nhị phân tìm kiếm (BST) sẽ cho kết quả là một dãy các giá trị tăng dần?",
)
STS_03 = (
    "Thuật toán sắp xếp nào sau đây KHÔNG dựa trên việc so sánh trực tiếp các phần tử?",
    "Thuật toán sắp xếp nào sau đây KHÔNG dựa trên phép so sánh giữa các phần tử?",
)
CAP_TRUNG_THAT = [STS_01, STS_02, STS_03]

DO_THI = (
    "Cho đồ thị có hướng gồm 8 đỉnh (A, B, C, D, E, F, G, H) với các cung: A->B, A->C, A->E, "
    "B->F, C->G, D->G, E->D, F->H, G->H. Cho biết thứ tự các nút khi duyệt đồ thị theo {} ({}), "
    "bắt đầu từ nút A, ưu tiên theo thứ tự bảng chữ cái."
)
BAY_BFS_DFS = (DO_THI.format("chiều rộng", "BFS"), DO_THI.format("chiều sâu", "DFS"))


def tao_phu_thuoc(
    hash_hit: dict[str, Any] | None = None,
    dong_top_k: Any = (),
    ten_model: str = "mo-hinh-gia",
) -> Any:
    return sts.PhuThuoc(
        tim_theo_hash=Mock(return_value=hash_hit),
        ma_hoa=Mock(return_value=[0.1, 0.2]),
        tim_top_k=Mock(return_value=list(dong_top_k)),
        ghi_log_trung=Mock(return_value=77),
        ten_model=ten_model,
    )


def dong(
    ma: int, diem: float, noi_dung: str = "Một câu khác hẳn trong ngân hàng"
) -> dict[str, Any]:
    return {"ma_cau_hoi": ma, "noi_dung": noi_dung, "diem_tuong_dong": diem}


def test_trung_hash_thi_khong_goi_embed():
    pt = tao_phu_thuoc(hash_hit={"ma_cau_hoi": 5, "noi_dung": "Stack là gì?"})
    kq = sts.kiem_tra_trung("Câu 1: Stack là gì?", phu_thuoc=pt)
    assert kq.ket_luan == TRUNG and kq.trung_hash is True
    assert kq.thuat_toan == "HASH" and kq.diem_cao_nhat == 1.0
    assert kq.ung_vien[0].ma_cau_hoi == 5
    assert pt.ma_hoa.call_count == 0
    assert pt.tim_top_k.call_count == 0
    assert pt.ghi_log_trung.call_count == 0


def test_trung_hash_ghi_log_dung_tham_so():
    pt = tao_phu_thuoc(hash_hit={"ma_cau_hoi": 5, "noi_dung": "Stack là gì?"})
    kq = sts.kiem_tra_trung("Stack là gì?", ghi_log=True, phu_thuoc=pt)
    pt.ghi_log_trung.assert_called_once_with(
        noi_dung_kiem_tra="Stack là gì?",
        ma_cau_hoi_trung=5,
        diem_tuong_dong=1.0,
        thuat_toan_su_dung="HASH",
        ma_cau_hoi_goc=None,
    )
    assert kq.ma_lich_su == 77


def test_hash_trung_chinh_cau_bi_bo_qua_thi_di_tiep_tang_vector():
    pt = tao_phu_thuoc(hash_hit={"ma_cau_hoi": 5, "noi_dung": "Stack là gì?"})
    kq = sts.kiem_tra_trung("Stack là gì?", ma_cau_hoi_bo_qua=5, phu_thuoc=pt)
    assert kq.trung_hash is False
    assert pt.ma_hoa.call_count == 1


@pytest.mark.parametrize(
    "diem, mong_doi",
    [
        (1.0, TRUNG),
        (0.85, TRUNG),
        (0.8499, NGHI_TRUNG),
        (0.65, NGHI_TRUNG),
        (0.6499, MOI),
        (0.0, MOI),
        (-1.0, MOI),
    ],
)
def test_phan_loai_tai_bien_mac_dinh(diem: float, mong_doi: str):
    assert sts.phan_loai(diem) == mong_doi


def test_phan_loai_nguong_tu_chon():
    assert sts.phan_loai(0.90, nguong_trung=0.95, nguong_nghi_trung=0.90) == NGHI_TRUNG
    assert sts.phan_loai(0.95, nguong_trung=0.95, nguong_nghi_trung=0.90) == TRUNG


@pytest.mark.parametrize(
    "nguong_trung, nguong_nghi_trung",
    [(0.6, 0.7), (0.7, 0.7), (1.5, 0.5), (0.9, -2.0)],
)
def test_nguong_sai_thi_bao_loi(nguong_trung: float, nguong_nghi_trung: float):
    with pytest.raises(ValueError, match="nguong"):
        sts.phan_loai(0.8, nguong_trung, nguong_nghi_trung)


def test_phan_vung_qua_kiem_tra_trung():
    pt = tao_phu_thuoc(dong_top_k=[dong(1, 0.85), dong(2, 0.70), dong(3, 0.40)])
    kq = sts.kiem_tra_trung("Câu hỏi hoàn toàn mới", phu_thuoc=pt)
    assert [u.ket_luan for u in kq.ung_vien] == [TRUNG, NGHI_TRUNG, MOI]
    assert kq.ket_luan == TRUNG and kq.diem_cao_nhat == 0.85 and kq.thuat_toan == "COSINE"


def test_bay_bfs_vs_dfs():
    ly_do = sts_rules.kiem_tra_bay(*BAY_BFS_DFS)
    assert len(ly_do) == 1 and "chiều rộng" in ly_do[0] and "chiều sâu" in ly_do[0]


def test_bay_chi_ghi_bfs_dfs_viet_tat():
    assert sts_rules.kiem_tra_bay("Duyệt BFS từ nút A", "Duyệt DFS từ nút A")


def test_bay_dung_sai():
    assert sts_rules.kiem_tra_bay(
        "Phát biểu nào sau đây là đúng?", "Phát biểu nào sau đây là sai?"
    )


def test_bay_phu_dinh_khong():
    ly_do = sts_rules.kiem_tra_bay(
        "Phát biểu nào về Stack là đúng?", "Phát biểu nào về Stack không đúng?"
    )
    assert any("phủ định" in x for x in ly_do)


@pytest.mark.parametrize("tu", ["ngoại trừ", "chưa", "không phải", "không bắt buộc"])
def test_bay_cac_tu_phu_dinh_khac(tu: str):
    ly_do = sts_rules.kiem_tra_bay(
        "Điều kiện áp dụng tìm kiếm nhị phân",
        f"Điều kiện {tu} áp dụng tìm kiếm nhị phân",
    )
    assert any("phủ định" in x for x in ly_do)


def test_khong_gian_khong_phai_phu_dinh():
    assert (
        sts_rules.kiem_tra_bay(
            "Độ phức tạp không gian của Stack", "Độ phức tạp bộ nhớ của Stack"
        )
        == []
    )


def test_bay_tang_dan_giam_dan():
    ly_do = sts_rules.kiem_tra_bay(
        "Sắp xếp dãy theo thứ tự tăng dần", "Sắp xếp dãy theo thứ tự giảm dần"
    )
    assert any("tăng dần" in x for x in ly_do)


@pytest.mark.parametrize(
    "a, b",
    [
        ("Tìm phần tử lớn nhất trong mảng", "Tìm phần tử nhỏ nhất trong mảng"),
        ("Stack hoạt động theo LIFO", "Stack hoạt động theo FIFO"),
        ("Độ phức tạp tốt nhất của QuickSort", "Độ phức tạp xấu nhất của QuickSort"),
        ("Duyệt cây theo tiền thứ tự (NLR)", "Duyệt cây theo trung thứ tự (LNR)"),
        ("Duyệt cây theo Preorder", "Duyệt cây theo Postorder"),
        ("Duyệt cây theo hậu thứ tự", "Duyệt cây theo Inorder"),
    ],
)
def test_bay_cac_cap_doi_lap_khac(a: str, b: str):
    assert sts_rules.kiem_tra_bay(a, b)


def test_bay_khac_day_so():
    ly_do = sts_rules.kiem_tra_bay(
        "Cho dãy 5, 3, 8, 1. Sắp xếp dãy", "Cho dãy 7, 2, 9, 4. Sắp xếp dãy"
    )
    assert len(ly_do) == 1 and "số liệu" in ly_do[0]


def test_so_giong_nhau_khong_bao_bay():
    assert (
        sts_rules.kiem_tra_bay(
            "Cho dãy 5, 3, 8. Sắp xếp dãy", "Hãy sắp xếp dãy 8, 3, 5"
        )
        == []
    )


def test_chi_mot_ben_co_so_thi_khong_bao():
    assert (
        sts_rules.kiem_tra_bay(
            "Cho dãy 5, 3, 8. Sắp xếp dãy", "Sắp xếp một dãy bất kỳ"
        )
        == []
    )


def test_dau_phay_khong_bi_doc_thanh_so_thap_phan():
    assert (
        sts_rules.kiem_tra_bay("Cho dãy 41,22,39", "Cho dãy 39, 22, 41") == []
    )


def test_bo_qua_so_dinh_chu():
    assert (
        sts_rules.kiem_tra_bay(
            "Thuật toán O(n2) của môn INT1234",
            "Thuật toán O(n3) của môn INT5678",
        )
        == []
    )


def test_ranh_gioi_tu_va_chong_vao_nhau():
    assert sts_rules.kiem_tra_bay("Duyệt BFS", "Duyệt abcdfsx") == []


def test_kiem_tra_bay_doi_xung():
    a, b = BAY_BFS_DFS
    assert len(sts_rules.kiem_tra_bay(a, b)) == len(sts_rules.kiem_tra_bay(b, a))


def test_kiem_tra_bay_sai_kieu():
    gia_tri_sai: Any = None
    with pytest.raises(TypeError, match="cau_a"):
        sts_rules.kiem_tra_bay(gia_tri_sai, "abc")


@pytest.mark.parametrize(
    "cau_a, cau_b",
    CAP_TRUNG_THAT,
    ids=["De1_Q24-De2_Q10", "De1_Q36-De2_Q06", "De1_Q39-De2_Q12"],
)
def test_khong_bao_gia_voi_cap_trung_that(cau_a: str, cau_b: str):
    assert sts_rules.kiem_tra_bay(cau_a, cau_b) == []
    assert sts_rules.kiem_tra_bay(cau_b, cau_a) == []


def test_ap_hau_kiem_cac_truong_hop():
    assert sts.ap_hau_kiem(TRUNG, []) == (TRUNG, False)
    assert sts.ap_hau_kiem(TRUNG, ["bẫy"]) == (NGHI_TRUNG, True)
    assert sts.ap_hau_kiem(NGHI_TRUNG, []) == (NGHI_TRUNG, False)
    assert sts.ap_hau_kiem(NGHI_TRUNG, ["bẫy"]) == (NGHI_TRUNG, True)
    assert sts.ap_hau_kiem(MOI, []) == (MOI, False)


def test_ha_bac_trung_xuong_nghi_trung_khi_dinh_bay():
    cau_moi, cau_ngan_hang = BAY_BFS_DFS
    pt = tao_phu_thuoc(dong_top_k=[dong(10, 0.97, cau_ngan_hang)])
    kq = sts.kiem_tra_trung(cau_moi, phu_thuoc=pt)
    u = kq.ung_vien[0]
    assert u.ket_luan_tho == TRUNG and u.ket_luan == NGHI_TRUNG
    assert u.can_xem_ky is True and u.ly_do_bay
    assert kq.ket_luan == NGHI_TRUNG and kq.thuat_toan == "COSINE_RULE"


def test_khong_ha_bac_khi_khong_dinh_bay():
    pt = tao_phu_thuoc(dong_top_k=[dong(10, 0.97, STS_01[1])])
    kq = sts.kiem_tra_trung(STS_01[0], phu_thuoc=pt)
    assert kq.ung_vien[0].ket_luan == TRUNG and kq.ung_vien[0].can_xem_ky is False
    assert kq.thuat_toan == "COSINE"


def test_vung_moi_khong_chay_hau_kiem():
    cau_moi, cau_ngan_hang = BAY_BFS_DFS
    pt = tao_phu_thuoc(dong_top_k=[dong(10, 0.30, cau_ngan_hang)])
    u = sts.kiem_tra_trung(cau_moi, phu_thuoc=pt).ung_vien[0]
    assert u.ket_luan == MOI and u.ly_do_bay == [] and u.can_xem_ky is False


def test_ket_luan_tong_lay_muc_nang_nhat():
    cau_moi, cau_bay = BAY_BFS_DFS
    pt = tao_phu_thuoc(
        dong_top_k=[dong(1, 0.97, cau_bay), dong(2, 0.90, cau_moi + " (bản chép)")]
    )
    kq = sts.kiem_tra_trung(cau_moi, ghi_log=True, phu_thuoc=pt)
    assert [u.ket_luan for u in kq.ung_vien] == [NGHI_TRUNG, TRUNG]
    assert kq.ket_luan == TRUNG
    assert pt.ghi_log_trung.call_args.kwargs["ma_cau_hoi_trung"] == 2


def test_ghi_log_luu_cosine_goc_khong_nhan_100():
    pt = tao_phu_thuoc(dong_top_k=[dong(4, 0.9123)])
    kq = sts.kiem_tra_trung("Câu mới", ghi_log=True, phu_thuoc=pt)
    kwargs = pt.ghi_log_trung.call_args.kwargs
    assert kwargs["diem_tuong_dong"] == 0.9123 and kwargs["thuat_toan_su_dung"] == "COSINE"
    assert kwargs["ma_cau_hoi_trung"] == 4 and kq.ma_lich_su == 77


def test_ghi_log_dung_ten_thuat_toan_cosine_rule():
    cau_moi, cau_bay = BAY_BFS_DFS
    pt = tao_phu_thuoc(dong_top_k=[dong(4, 0.95, cau_bay)])
    sts.kiem_tra_trung(cau_moi, ghi_log=True, phu_thuoc=pt)
    assert pt.ghi_log_trung.call_args.kwargs["thuat_toan_su_dung"] == "COSINE_RULE"


def test_khong_ghi_log_khi_ket_qua_moi_hoac_tat_ghi_log():
    pt = tao_phu_thuoc(dong_top_k=[dong(4, 0.20)])
    sts.kiem_tra_trung("Câu mới", ghi_log=True, phu_thuoc=pt)
    pt2 = tao_phu_thuoc(dong_top_k=[dong(4, 0.99)])
    sts.kiem_tra_trung("Câu mới", ghi_log=False, phu_thuoc=pt2)
    assert pt.ghi_log_trung.call_count == 0 and pt2.ghi_log_trung.call_count == 0


def test_ghi_log_nghi_trung():
    pt = tao_phu_thuoc(dong_top_k=[dong(4, 0.70)])
    sts.kiem_tra_trung("Câu mới", ghi_log=True, phu_thuoc=pt)
    assert pt.ghi_log_trung.call_count == 1


def test_bo_qua_dung_cau_va_van_du_top_k():
    pt = tao_phu_thuoc(
        dong_top_k=[dong(1, 0.99), dong(2, 0.80), dong(3, 0.70), dong(4, 0.60)]
    )
    kq = sts.kiem_tra_trung("Câu mới", top_k=3, ma_cau_hoi_bo_qua=1, phu_thuoc=pt)
    assert [u.ma_cau_hoi for u in kq.ung_vien] == [2, 3, 4]
    assert pt.tim_top_k.call_args.kwargs["top_k"] == 4


def test_khong_bo_qua_thi_lay_dung_top_k_va_truyen_ten_model_mon_hoc():
    pt = tao_phu_thuoc(dong_top_k=[dong(1, 0.5)], ten_model="bkai")
    sts.kiem_tra_trung("Câu mới", ma_mon_hoc="DSA", top_k=7, phu_thuoc=pt)
    assert pt.tim_top_k.call_args.args[1] == "DSA"
    assert pt.tim_top_k.call_args.kwargs == {"top_k": 7, "ten_model": "bkai"}


def test_ngan_hang_rong_thi_ket_luan_moi():
    kq = sts.kiem_tra_trung("Câu mới", phu_thuoc=tao_phu_thuoc())
    assert kq.ket_luan == MOI and kq.diem_cao_nhat is None and kq.ung_vien == []


def test_tham_so_sai():
    pt = tao_phu_thuoc()
    with pytest.raises(ValueError, match="top_k"):
        sts.kiem_tra_trung("Câu mới", top_k=0, phu_thuoc=pt)
    with pytest.raises(ValueError, match="nguong"):
        sts.kiem_tra_trung(
            "Câu mới", nguong_trung=0.5, nguong_nghi_trung=0.6, phu_thuoc=pt
        )
    with pytest.raises(ValueError):
        sts.kiem_tra_trung("   ", phu_thuoc=pt)
    assert pt.tim_theo_hash.call_count == 0


def test_ket_qua_to_dict_chuyen_duoc_json():
    pt = tao_phu_thuoc(dong_top_k=[dong(4, 0.75)])
    d = sts.kiem_tra_trung("Câu mới", phu_thuoc=pt).to_dict()
    assert d["ket_luan"] == NGHI_TRUNG and d["ung_vien"][0]["ma_cau_hoi"] == 4
    json.dumps(d, ensure_ascii=False)


def _tao_excel_hai_cot_noi_dung(duong_dan: Path) -> None:
    wb = openpyxl.Workbook()
    ws = wb.active
    assert ws is not None
    ws.title = "CapTrung_TestSTS"
    ws.append(list(reader.COT_CAP_TRUNG))
    ws.append(
        [
            "STS_01",
            "De1_Q01",
            "NỘI DUNG CỦA A",
            "De2_Q01",
            "NỘI DUNG CỦA B",
            "trung",
            "pl",
            "gc",
        ]
    )
    wb.save(duong_dan)


def test_doc_cap_test_sts_khong_de_cot_5_ghi_de_cot_3(tmp_path: Path):
    duong_dan = tmp_path / "mau.xlsx"
    _tao_excel_hai_cot_noi_dung(duong_dan)
    (cap,) = reader.doc_cap_test_sts(duong_dan)
    assert cap["noi_dung_a"] == "NỘI DUNG CỦA A" and cap["noi_dung_b"] == "NỘI DUNG CỦA B"
    assert cap["ma_nguon_a"] == "De1_Q01" and cap["nhan_sts"] == "trung"


def test_doc_excel_sai_tieu_de_thi_bao_loi_ro(tmp_path: Path):
    duong_dan = tmp_path / "sai.xlsx"
    wb = openpyxl.Workbook()
    ws = wb.active
    assert ws is not None
    ws.title = "CapTrung_TestSTS"
    ws.append(["a", "b"])
    wb.save(duong_dan)
    with pytest.raises(ValueError, match="Tiêu đề"):
        reader.doc_cap_test_sts(duong_dan)


def test_doc_excel_thieu_file():
    with pytest.raises(FileNotFoundError, match="Không tìm thấy"):
        reader.doc_danh_muc_chuong(Path("khong_ton_tai.xlsx"))


def test_tao_dap_an_mcq_va_essay():
    mcq = {
        "ma_cau_hoi_excel": "DSA0021",
        "ma_nguon": "De1_Q21",
        "loai_cau": "MCQ",
        "clo": "CLO1",
        "lua_chon": {"A": "x", "B": "y", "C": "z", "D": "t"},
        "dap_an": "b",
    }
    kq = reader.tao_dap_an(mcq)
    assert (
        kq["lua_chon"] == {"A": "x", "B": "y", "C": "z", "D": "t"}
        and kq["dap_an_dung"] == "B"
    )

    essay = {**mcq, "loai_cau": "ESSAY", "lua_chon": {}, "dap_an": "Bài giải mẫu"}
    kq_essay = reader.tao_dap_an(essay)
    assert "lua_chon" not in kq_essay and kq_essay["dap_an_dung"] == "Bài giải mẫu"

    with pytest.raises(ValueError, match="thiếu lựa chọn"):
        reader.tao_dap_an({**mcq, "lua_chon": {"A": "x", "B": "y", "C": "z", "D": ""}})
    with pytest.raises(ValueError, match="DapAn"):
        reader.tao_dap_an({**mcq, "dap_an": "E"})


def test_loc_cau_chua_co_bo_qua_trung_hash_va_ghi_loi(monkeypatch: pytest.MonkeyPatch):
    da_co = clean.clean_question("Stack là gì?")["content_hash"]
    db_gia = SimpleNamespace(
        find_by_hash=lambda ma_bam: {"ma_cau_hoi": 1} if ma_bam == da_co else None
    )
    monkeypatch.setitem(sys.modules, "application.db", db_gia)

    def cau(ma: str, noi_dung: str, chuong: int = 1) -> dict[str, Any]:
        return {
            "ma_cau_hoi_excel": ma,
            "ma_nguon": ma,
            "ma_mon_hoc": "DSA",
            "chuong": chuong,
            "bloom": 1,
            "clo": "CLO1",
            "loai_cau": "ESSAY",
            "noi_dung": noi_dung,
            "lua_chon": {},
            "dap_an": "đáp án",
        }

    cac_cau = [
        cau("a", "Câu 1: Stack là gì?"),
        cau("b", "Queue là gì?"),
        cau("c", "queue là gì?"),
        cau("d", "Heap là gì?", chuong=99),
    ]
    thong_ke: dict[str, Any] = {
        "tong_doc": 4,
        "da_nap": 0,
        "bo_qua_trung_hash": 0,
        "loi": 0,
        "chi_tiet_loi": [],
    }
    can_nap = import_data._loc_cau_chua_co(cac_cau, {("DSA", 1): 10}, thong_ke)
    assert [b["ma_cau_hoi_excel"] for b in can_nap] == ["b"]
    assert thong_ke["bo_qua_trung_hash"] == 2 and thong_ke["loi"] == 1
    assert "d" in thong_ke["chi_tiet_loi"][0]


chi_khi_co_file_that = pytest.mark.skipif(
    not FILE_EXCEL_THAT.is_file(), reason="chưa có data/kho_cau_hoi.xlsx"
)


@chi_khi_co_file_that
def test_file_that_doc_du_so_luong():
    assert len(reader.doc_ngan_hang(FILE_EXCEL_THAT)) == 94
    assert len(reader.doc_ngan_hang(FILE_EXCEL_THAT, tien_to_nguon="De1_")) == 40
    assert len(reader.doc_ngan_hang(FILE_EXCEL_THAT, tien_to_nguon="De2_")) == 24
    assert len(reader.doc_ngan_hang(FILE_EXCEL_THAT, tien_to_nguon="De3_")) == 30
    assert len(reader.doc_danh_muc_chuong(FILE_EXCEL_THAT)) == 7


@chi_khi_co_file_that
def test_file_that_14_cap_va_hai_cot_noi_dung():
    cap = reader.doc_cap_test_sts(FILE_EXCEL_THAT)
    assert len(cap) == 14
    sts_04 = next(c for c in cap if c["ma_cap"] == "STS_04")
    assert "chiều rộng" in sts_04["noi_dung_a"] and "chiều sâu" in sts_04["noi_dung_b"]
    assert all(c["noi_dung_a"] != c["noi_dung_b"] for c in cap)


@chi_khi_co_file_that
def test_file_that_hau_kiem_dung_nhan():
    cap = {c["ma_cap"]: c for c in reader.doc_cap_test_sts(FILE_EXCEL_THAT)}
    for ma in ("STS_01", "STS_02", "STS_03"):
        assert cap[ma]["nhan_sts"] == "trung"
        assert sts_rules.kiem_tra_bay(cap[ma]["noi_dung_a"], cap[ma]["noi_dung_b"]) == []
    for ma in ("STS_04", "STS_05", "STS_06", "STS_13"):
        assert sts_rules.kiem_tra_bay(cap[ma]["noi_dung_a"], cap[ma]["noi_dung_b"]), ma