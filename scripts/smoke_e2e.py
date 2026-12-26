"""Kịch bản E2E Smoke Test chạy thật trên PostgreSQL + FastAPI + Bi-Encoder.

Chạy bằng:
    .venv\\Scripts\\python.exe scripts\\smoke_e2e.py
"""

from __future__ import annotations

import io
import re
import sys
import zipfile
from pathlib import Path
from typing import Any

from docx import Document
from fastapi.testclient import TestClient

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from api.main import app
from core import db

MA_MON_TAM = "ZZSMOKE"
MA_DE_TAM = "ZZSMOKE_DE01"


def don_sach_mon_tam(ma_mon_hoc: str = MA_MON_TAM) -> None:
    """Xóa sạch dữ liệu môn tạm theo đúng thứ tự khóa ngoại lá -> gốc."""
    ma_mon = ma_mon_hoc.strip().upper()
    conn = db.get_connection()
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                DELETE FROM lich_su_kiem_tra_trung
                WHERE ma_cau_hoi_trung IN (
                    SELECT ch.ma_cau_hoi
                    FROM cau_hoi ch
                    JOIN chuong c ON c.ma_chuong = ch.ma_chuong
                    WHERE c.ma_mon_hoc = %s
                )
                   OR ma_cau_hoi_goc IN (
                    SELECT ch.ma_cau_hoi
                    FROM cau_hoi ch
                    JOIN chuong c ON c.ma_chuong = ch.ma_chuong
                    WHERE c.ma_mon_hoc = %s
                )
                """,
                (ma_mon, ma_mon),
            )
            cur.execute(
                """
                DELETE FROM chi_tiet_de_thi
                WHERE ma_de_thi IN (
                    SELECT ma_de_thi FROM de_thi WHERE ma_mon_hoc = %s
                )
                   OR ma_cau_hoi IN (
                    SELECT ch.ma_cau_hoi
                    FROM cau_hoi ch
                    JOIN chuong c ON c.ma_chuong = ch.ma_chuong
                    WHERE c.ma_mon_hoc = %s
                )
                """,
                (ma_mon, ma_mon),
            )
            cur.execute("DELETE FROM de_thi WHERE ma_mon_hoc = %s", (ma_mon,))
            cur.execute(
                """
                DELETE FROM cau_hoi
                WHERE ma_cau_cha IS NOT NULL
                  AND ma_chuong IN (SELECT ma_chuong FROM chuong WHERE ma_mon_hoc = %s)
                """,
                (ma_mon,),
            )
            cur.execute(
                """
                DELETE FROM cau_hoi
                WHERE ma_chuong IN (SELECT ma_chuong FROM chuong WHERE ma_mon_hoc = %s)
                """,
                (ma_mon,),
            )
            cur.execute("DELETE FROM chuong WHERE ma_mon_hoc = %s", (ma_mon,))
            cur.execute("DELETE FROM mon_hoc WHERE ma_mon_hoc = %s", (ma_mon,))
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def _in_buoc(so_buoc: int, thong_diep: str) -> None:
    print(f"[PASS][Bước {so_buoc}] {thong_diep}")


def _trich_toan_van_docx(raw_bytes: bytes) -> tuple[Document, str]:
    doc = Document(io.BytesIO(raw_bytes))
    cac_dong = [p.text for p in doc.paragraphs]
    for bang in doc.tables:
        if len(bang.rows) == 1 and len(bang.columns) == 1:
            cac_dong.extend(p.text for p in bang.rows[0].cells[0].paragraphs)
    return doc, "\n".join(cac_dong)


def _chay_kich_ban() -> None:
    # Dọn trước phòng trường hợp lần chạy trước bị ngắt giữa chừng
    don_sach_mon_tam(MA_MON_TAM)

    snapshot_truoc: dict[str, Any] = {}
    with TestClient(app) as client:
        try:
            # --- Bước 1: Snapshot tổng quan & tạo môn tạm ---
            res_tq = client.get("/api/tong-quan")
            assert res_tq.status_code == 200, f"GET /api/tong-quan lỗi: {res_tq.text}"
            snapshot_truoc = res_tq.json()

            res_mon = client.post(
                "/api/mon-hoc",
                json={
                    "ma_mon_hoc": MA_MON_TAM,
                    "ten_mon_hoc": "Học phần kiểm thử Smoke E2E",
                    "mo_ta": "Dữ liệu tạm phục vụ kiểm thử tự động",
                },
            )
            assert res_mon.status_code == 201, f"Tạo môn tạm lỗi: {res_mon.text}"
            _in_buoc(1, f"Chụp snapshot {snapshot_truoc} & tạo môn tạm {MA_MON_TAM}")

            # --- Bước 2: Nạp đủ 6 dạng câu hỏi (6 đơn vị gốc, 9 câu/ý lá) ---
            noi_dung_cha_nhieu_y = "Bài toán quản lý ký túc xá sinh viên."
            noi_dung_y1_bloom1 = (
                "Nêu định nghĩa khóa chính và khóa ngoại trong mô hình dữ liệu quan hệ "
                "và giải thích vai trò toàn vẹn tham chiếu giữa các bảng."
            )
            noi_dung_cha_mcq = (
                "Ngữ liệu mạng máy tính: Một gói tin IPv4 đi qua bộ định tuyến có bảng "
                "định tuyến tĩnh gồm 4 tuyến đường mạng con khác nhau."
            )
            noi_dung_cha_chum = (
                "Cho hệ điều hành đa nhiệm sử dụng bộ lập lịch CPU theo cơ chế phân thời "
                "lượng tử Round Robin với quantum q = 4 ms cho tập tiến trình độc lập."
            )

            ds_payload: list[dict[str, Any]] = [
                # 1. MCQ đơn chứa ký tự ≤
                {
                    "ma_mon_hoc": MA_MON_TAM,
                    "chuong": 1,
                    "bloom": 2,
                    "clo": "CLO1",
                    "loai_cau": "MCQ",
                    "noi_dung": (
                        "Với thuật toán tìm kiếm nhị phân trên mảng đã sắp xếp n phần tử, "
                        "số phép so sánh thỏa mãn bất đẳng thức k ≤ log2(n) + 1 đúng trong trường hợp nào?"
                    ),
                    "lua_chon": {
                        "A": "Mọi trường hợp xấu nhất",
                        "B": "Chỉ khi mảng rỗng",
                        "C": "Chỉ khi phần tử nằm ở vị trí đầu tiên",
                        "D": "Chỉ khi mảng giảm dần ngẫu nhiên",
                    },
                    "dap_an": "A",
                },
                # 2. MCQ nhiều dòng Type K chứa ký tự ∧
                {
                    "ma_mon_hoc": MA_MON_TAM,
                    "chuong": 1,
                    "bloom": 3,
                    "clo": "CLO2",
                    "loai_cau": "MCQ",
                    "noi_dung": (
                        "Xét các phát biểu logic mệnh đề sau:\n"
                        "(1) Phép hội P ∧ Q chỉ nhận giá trị đúng khi cả P và Q cùng đúng.\n"
                        "(2) Biểu thức P ∧ ¬P luôn là hằng sai với mọi chân trị của P.\n"
                        "Những phát biểu nào đúng?"
                    ),
                    "lua_chon": {
                        "A": "Chỉ (1)",
                        "B": "Chỉ (2)",
                        "C": "Cả (1) và (2)",
                        "D": "Không có phát biểu nào",
                    },
                    "dap_an": "C",
                },
                # 3. ESSAY đơn chứa ký tự %
                {
                    "ma_mon_hoc": MA_MON_TAM,
                    "chuong": 2,
                    "bloom": 2,
                    "clo": "CLO1",
                    "loai_cau": "ESSAY",
                    "noi_dung": (
                        "Trình bày nguyên lý hàm băm chia lấy dư h(k) = k % m trong bảng băm "
                        "và giải thích lý do thường chọn m là số nguyên tố."
                    ),
                    "dap_an": (
                        "Phép k % m ánh xạ khóa vào miền [0, m-1]; chọn m nguyên tố giúp "
                        "phân bố khóa đều và giảm tỷ lệ đụng độ."
                    ),
                },
                # 4. GROUP_MCQ 2 câu
                {
                    "ma_mon_hoc": MA_MON_TAM,
                    "chuong": 2,
                    "bloom": 2,
                    "clo": "CLO2",
                    "loai_cau": "GROUP_MCQ",
                    "noi_dung": noi_dung_cha_mcq,
                    "cac_y_con": [
                        {
                            "thu_tu_y": 1,
                            "bloom": 2,
                            "clo": "CLO2",
                            "noi_dung": (
                                "Bộ định tuyến áp dụng nguyên tắc nào để chọn tuyến phù hợp nhất "
                                "cho địa chỉ đích IPv4?"
                            ),
                            "lua_chon": {
                                "A": "Khớp tiền tố dài nhất (Longest Prefix Match)",
                                "B": "Cổng TCP nhỏ nhất",
                                "C": "Địa chỉ MAC lớn nhất",
                                "D": "Tên miền DNS ngắn nhất",
                            },
                            "dap_an": "A",
                        },
                        {
                            "thu_tu_y": 2,
                            "bloom": 3,
                            "clo": "CLO2",
                            "noi_dung": (
                                "Trường TTL trong tiêu đề gói tin IPv4 thay đổi ra sao sau mỗi "
                                "chặng chuyển tiếp qua bộ định tuyến?"
                            ),
                            "lua_chon": {
                                "A": "Tăng thêm 1 đơn vị",
                                "B": "Giảm đi 1 đơn vị",
                                "C": "Nhân đôi giá trị hiện tại",
                                "D": "Giữ nguyên không thay đổi",
                            },
                            "dap_an": "B",
                        },
                    ],
                },
                # 5. GROUP_ESSAY nhiều ý (2 ý, có 1 ý Bloom 1)
                {
                    "ma_mon_hoc": MA_MON_TAM,
                    "chuong": 3,
                    "bloom": 2,
                    "clo": "CLO3",
                    "loai_cau": "GROUP_ESSAY",
                    "kieu_hien_thi": "nhieu_y",
                    "noi_dung": noi_dung_cha_nhieu_y,
                    "cac_y_con": [
                        {
                            "thu_tu_y": 1,
                            "bloom": 1,
                            "clo": "CLO3",
                            "trong_so": 1.0,
                            "noi_dung": noi_dung_y1_bloom1,
                            "dap_an": (
                                "Khóa chính định danh duy nhất mỗi bộ; khóa ngoại tham chiếu "
                                "khóa chính bảng khác để đảm bảo toàn vẹn tham chiếu."
                            ),
                        },
                        {
                            "thu_tu_y": 2,
                            "bloom": 3,
                            "clo": "CLO3",
                            "trong_so": 2.0,
                            "noi_dung": (
                                "Viết câu lệnh SQL thống kê số lượng sinh viên đang ở trong từng "
                                "phòng có sức chứa lớn hơn 4."
                            ),
                            "dap_an": (
                                "Dùng GROUP BY MaPhong kết hợp COUNT(MaSV) và lọc phòng có SucChua > 4."
                            ),
                        },
                    ],
                },
                # 6. GROUP_ESSAY chùm (2 câu)
                {
                    "ma_mon_hoc": MA_MON_TAM,
                    "chuong": 4,
                    "bloom": 4,
                    "clo": "CLO4",
                    "loai_cau": "GROUP_ESSAY",
                    "kieu_hien_thi": "chum",
                    "noi_dung": noi_dung_cha_chum,
                    "cac_y_con": [
                        {
                            "thu_tu_y": 1,
                            "bloom": 3,
                            "clo": "CLO4",
                            "trong_so": 1.5,
                            "noi_dung": (
                                "Vẽ biểu đồ Gantt mô phỏng thứ tự cấp phát CPU cho tập tiến trình "
                                "và tính thời gian chờ trung bình."
                            ),
                            "dap_an": (
                                "Xoay vòng lát cắt 4 ms theo hàng đợi sẵn sàng rồi tính trung bình "
                                "thời gian chờ của các tiến trình."
                            ),
                        },
                        {
                            "thu_tu_y": 2,
                            "bloom": 4,
                            "clo": "CLO4",
                            "trong_so": 1.5,
                            "noi_dung": (
                                "Phân tích tác động tới chi phí chuyển ngữ cảnh (context switch) "
                                "khi giảm giá trị lượng tử q xuống quá nhỏ."
                            ),
                            "dap_an": (
                                "Khi q quá nhỏ, số lần chuyển ngữ cảnh tăng mạnh làm tăng chi phí "
                                "hệ thống và giảm thông lượng hữu ích của CPU."
                            ),
                        },
                    ],
                },
            ]

            for idx, payload in enumerate(ds_payload, start=1):
                res_add = client.post("/api/cau-hoi", json=payload)
                assert res_add.status_code == 201, f"Nạp đơn vị #{idx} lỗi: {res_add.text}"
            _in_buoc(2, "Nạp thành công 6 dạng câu hỏi (6 đơn vị gốc, 9 câu/ý lá)")

            # --- Bước 3: GET /api/cau-hoi phân trang, lọc Bloom 1, lọc ≤, ∧, % ---
            res_page = client.get(
                "/api/cau-hoi",
                params={"ma_mon_hoc": MA_MON_TAM, "kich_thuoc_trang": 2, "trang": 1},
            )
            assert res_page.status_code == 200, res_page.text
            data_page = res_page.json()
            assert data_page["tong_don_vi"] == 6, data_page
            assert data_page["tong_cau_hoi"] == 9, data_page
            assert data_page["tong_trang"] == 3, data_page
            assert len(data_page["danh_sach"]) == 2, data_page

            res_b1 = client.get(
                "/api/cau-hoi",
                params={"ma_mon_hoc": MA_MON_TAM, "bloom": 1},
            )
            assert res_b1.status_code == 200, res_b1.text
            data_b1 = res_b1.json()
            assert data_b1["tong_don_vi"] == 1, data_b1
            assert any(
                y["ma_muc_do"] == 1 for y in data_b1["danh_sach"][0]["cac_y_con"]
            ), data_b1

            for ky_hieu in ("≤", "∧", "%"):
                res_kw = client.get(
                    "/api/cau-hoi",
                    params={"ma_mon_hoc": MA_MON_TAM, "tu_khoa": ky_hieu},
                )
                assert res_kw.status_code == 200, res_kw.text
                data_kw = res_kw.json()
                assert data_kw["tong_don_vi"] == 1, (
                    f"Lọc tu_khoa='{ky_hieu}' kỳ vọng 1 đơn vị, nhận {data_kw['tong_don_vi']}"
                )
            _in_buoc(3, "Kiểm chứng phân trang (6/9/3), lọc bloom=1 và lọc ký tự đặc biệt ≤, ∧, %")

            # --- Bước 4: POST /api/cau-hoi/kiem-tra-trung (cùng Cha -> TRUNG, khác Cha -> NGHI_TRUNG) ---
            res_sts_same = client.post(
                "/api/cau-hoi/kiem-tra-trung",
                json={
                    "ma_mon_hoc": MA_MON_TAM,
                    "noi_dung": noi_dung_y1_bloom1,
                    "noi_dung_cha": noi_dung_cha_nhieu_y,
                    "ghi_log": True,
                },
            )
            assert res_sts_same.status_code == 200, res_sts_same.text
            sts_same = res_sts_same.json()
            assert sts_same["ket_luan"] == "TRUNG", sts_same

            res_sts_diff = client.post(
                "/api/cau-hoi/kiem-tra-trung",
                json={
                    "ma_mon_hoc": MA_MON_TAM,
                    "noi_dung": noi_dung_y1_bloom1,
                    "noi_dung_cha": "Hệ thống thương mại điện tử bán vé máy bay trực tuyến.",
                    "ghi_log": True,
                },
            )
            assert res_sts_diff.status_code == 200, res_sts_diff.text
            sts_diff = res_sts_diff.json()
            assert sts_diff["ket_luan"] == "NGHI_TRUNG", sts_diff
            assert sts_diff["ung_vien"] and any(
                "đề dẫn" in ly_do.lower() or "ngữ cảnh" in ly_do.lower()
                for ly_do in sts_diff["ung_vien"][0].get("ly_do_bay", [])
            ), sts_diff
            _in_buoc(
                4,
                "Kiểm chứng STS: cùng Cha -> TRUNG; khác Cha cùng lời hỏi -> hạ NGHI_TRUNG bởi canh_bao_ngu_canh_cha",
            )

            # --- Bước 5: POST /api/tim-kiem (trả ngữ cảnh Cha-Con, không lọt dòng Cha) ---
            res_str = client.post(
                "/api/tim-kiem",
                json={
                    "ma_mon_hoc": MA_MON_TAM,
                    "noi_dung": "định nghĩa khóa chính và khóa ngoại toàn vẹn tham chiếu",
                    "top_k": 10,
                },
            )
            assert res_str.status_code == 200, res_str.text
            str_data = res_str.json()
            ket_qua_str = str_data["ket_qua"]
            assert len(ket_qua_str) > 0, str_data
            top_str = ket_qua_str[0]
            assert top_str["ma_cau_cha"] is not None, top_str
            assert top_str["noi_dung_cha"] == noi_dung_cha_nhieu_y, top_str
            assert top_str["thu_tu_y"] == 1, top_str

            cac_noi_dung_cha = {noi_dung_cha_mcq, noi_dung_cha_nhieu_y, noi_dung_cha_chum}
            cac_id_cha = {item["ma_cau_cha"] for item in ket_qua_str if item["ma_cau_cha"]}
            for item in ket_qua_str:
                assert item["ma_cau_hoi"] not in cac_id_cha, f"Lọt dòng Cha: {item}"
                assert item["noi_dung"] not in cac_noi_dung_cha, f"Lọt đề dẫn Cha: {item}"
            _in_buoc(5, "Kiểm chứng STR: trả đủ ngữ cảnh Cha-Con và không lọt dòng đề dẫn Cha")

            # --- Bước 6: Sinh thử, lưu đề và lấy chi tiết đề ---
            res_gen = client.post(
                "/api/de-thi/sinh-thu",
                json={
                    "ma_mon_hoc": MA_MON_TAM,
                    "tieu_de": "Đề kiểm tra Smoke E2E",
                    "tong_so_cau": 9,
                    "so_ma_de": 2,
                    "seed": 2026,
                },
            )
            assert res_gen.status_code == 200, res_gen.text
            gen_data = res_gen.json()
            assert gen_data["kha_thi"] is True, gen_data
            assert len(gen_data["de_goc"]) == 9, gen_data
            assert len(gen_data["cac_ma_de"]) == 2, gen_data

            chi_tiet_luu = [
                {
                    "ma_cau_hoi": c["ma_cau_hoi"],
                    "thu_tu": c["thu_tu"],
                    "diem": c["diem"],
                }
                for c in gen_data["de_goc"]
            ]
            res_save = client.post(
                "/api/de-thi",
                json={
                    "ma_de_thi": MA_DE_TAM,
                    "ma_mon_hoc": MA_MON_TAM,
                    "tieu_de": "Đề kiểm tra Smoke E2E",
                    "thoi_gian_lam_bai": 60,
                    "chi_tiet": chi_tiet_luu,
                },
            )
            assert res_save.status_code == 201, res_save.text

            res_detail = client.get(f"/api/de-thi/{MA_DE_TAM}")
            assert res_detail.status_code == 200, res_detail.text
            detail_data = res_detail.json()
            assert len(detail_data["cac_cau"]) == 9, detail_data
            _in_buoc(6, f"Sinh thử (9 câu, 2 mã đề, seed=2026), lưu & đọc chi tiết đề {MA_DE_TAM}")

            # --- Bước 7: Xuất de, dap_an, zip & kiểm chứng bằng python-docx ---
            res_de = client.get(f"/api/de-thi/{MA_DE_TAM}/xuat", params={"loai": "de"})
            assert res_de.status_code == 200, res_de.text
            doc_de, text_de = _trich_toan_van_docx(res_de.content)
            khung_chum = [
                t for t in doc_de.tables if len(t.rows) == 1 and len(t.columns) == 1
            ]
            assert len(khung_chum) == 2, f"Kỳ vọng 2 hộp ngữ liệu chùm 1x1, nhận {len(khung_chum)}"
            assert "PHẦN I. TRẮC NGHIỆM" in text_de, text_de
            assert "PHẦN II. TỰ LUẬN" in text_de, text_de
            assert text_de.count("Dùng ngữ liệu sau cho các câu") == 2, text_de
            assert re.search(r"a\)\s*\(", text_de), text_de
            assert re.search(r"b\)\s*\(", text_de), text_de

            res_da = client.get(f"/api/de-thi/{MA_DE_TAM}/xuat", params={"loai": "dap_an"})
            assert res_da.status_code == 200, res_da.text
            doc_da, text_da = _trich_toan_van_docx(res_da.content)
            cac_bang_mcq = [
                t
                for t in doc_da.tables
                if len(t.rows) in (2, 3)
                and len(t.columns) >= 2
                and t.rows[0].cells[0].text.strip() == "Câu"
                and t.rows[1].cells[0].text.strip() == "Đáp án"
            ]
            assert len(cac_bang_mcq) >= 1, "Thiếu bảng đáp án trắc nghiệm"
            stt_mcq_da: list[int] = []
            for bang_mcq in cac_bang_mcq:
                for col in range(1, len(bang_mcq.columns)):
                    so_cau_txt = bang_mcq.rows[0].cells[col].text.strip()
                    dap_an_txt = bang_mcq.rows[1].cells[col].text.strip()
                    assert so_cau_txt and dap_an_txt, "Bảng đáp án MCQ chứa ô trống"
                    stt_mcq_da.append(int(so_cau_txt))
            stt_essay_da = [int(m) for m in re.findall(r"Câu\s+(\d+)\s*\(", text_da)]
            stt_de = [int(m) for m in re.findall(r"Câu\s+(\d+)\s*\(", text_de)]
            assert stt_de == stt_mcq_da + stt_essay_da, (
                f"Lệch số thứ tự câu giữa Đề ({stt_de}) và Đáp án ({stt_mcq_da} + {stt_essay_da})"
            )

            res_zip = client.get(
                f"/api/de-thi/{MA_DE_TAM}/xuat",
                params={"loai": "zip", "so_ma_de": 2},
            )
            assert res_zip.status_code == 200, res_zip.text
            with zipfile.ZipFile(io.BytesIO(res_zip.content)) as zf:
                ds_ten = zf.namelist()
                assert len(ds_ten) == 4, ds_ten
                for ten in ds_ten:
                    assert ten.endswith(".docx"), ten
                    Document(io.BytesIO(zf.read(ten)))

            # 7b. Kiểm chứng xuất Word khi GROUP_MCQ bị đảo thứ tự/xen kẽ: Bảng đáp án khớp 100% tờ Đề
            cau_mcq_don = next(
                c for c in detail_data["cac_cau"] if c["loai_cau"] == "MCQ" and c["ma_cau_cha"] is None
            )
            nhom_mcq_con = sorted(
                (c for c in detail_data["cac_cau"] if c["loai_cau"] == "MCQ" and c["ma_cau_cha"] is not None),
                key=lambda x: int(x["thu_tu_y"] or 0),
            )
            assert len(nhom_mcq_con) == 2, nhom_mcq_con
            # Cố tình gửi ý 2 trước -> câu đơn -> ý 1 sau với đáp án & điểm phân biệt
            ds_xuat_lech = [
                {**nhom_mcq_con[1], "dap_an_dung": "B", "diem": 3.0},
                {**cau_mcq_don, "dap_an_dung": "D", "diem": 5.0},
                {**nhom_mcq_con[0], "dap_an_dung": "A", "diem": 2.0},
            ]
            res_xt_de = client.post(
                "/api/de-thi/xuat-truoc",
                json={"loai": "de", "ma_mon_hoc": MA_MON_TAM, "cac_cau": ds_xuat_lech},
            )
            res_xt_da = client.post(
                "/api/de-thi/xuat-truoc",
                json={"loai": "dap_an", "ma_mon_hoc": MA_MON_TAM, "cac_cau": ds_xuat_lech},
            )
            assert res_xt_de.status_code == 200 and res_xt_da.status_code == 200
            _, txt_xt_de = _trich_toan_van_docx(res_xt_de.content)
            doc_xt_da = Document(io.BytesIO(res_xt_da.content))
            bang_xt = doc_xt_da.tables[1]
            assert txt_xt_de.index(nhom_mcq_con[0]["noi_dung"]) < txt_xt_de.index(
                nhom_mcq_con[1]["noi_dung"]
            ) < txt_xt_de.index(cau_mcq_don["noi_dung"])
            assert [c.text.strip() for c in bang_xt.rows[0].cells] == ["Câu", "1", "2", "3"]
            assert [c.text.strip() for c in bang_xt.rows[1].cells] == ["Đáp án", "A", "B", "D"]
            assert [c.text.strip() for c in bang_xt.rows[2].cells] == ["Điểm", "2", "3", "5"]

            # 7c. Kiểm chứng loai_tru_n_de_gan_nhat=1 trên PostgreSQL 17 thật không sinh khối Cha–Con khuyết ý:
            #     Lưu đề tạm chỉ chứa 1 ý con của GROUP_MCQ -> cả cụm GROUP_MCQ (2 ý) phải bị loại khỏi bể (còn đúng 7 câu/ý nguyên vẹn)
            ma_de_mot_phan = f"{MA_MON_TAM}_PARTIAL"
            res_save_partial = client.post(
                "/api/de-thi",
                json={
                    "ma_de_thi": ma_de_mot_phan,
                    "ma_mon_hoc": MA_MON_TAM,
                    "tieu_de": "Đề thử loại trừ nguyên khối",
                    "thoi_gian_lam_bai": 45,
                    "chi_tiet": [
                        {"ma_cau_hoi": nhom_mcq_con[0]["ma_cau_hoi"], "thu_tu": 1, "diem": 10.0}
                    ],
                },
            )
            assert res_save_partial.status_code == 201, res_save_partial.text
            res_gen_excl = client.post(
                "/api/de-thi/sinh-thu",
                json={
                    "ma_mon_hoc": MA_MON_TAM,
                    "tieu_de": "Đề kiểm chứng loại trừ cả khối",
                    "tong_so_cau": 7,
                    "loai_tru_n_de_gan_nhat": 1,
                    "seed": 2026,
                },
            )
            assert res_gen_excl.status_code == 200, res_gen_excl.text
            gen_excl_data = res_gen_excl.json()
            assert gen_excl_data["kha_thi"] is True, gen_excl_data
            assert gen_excl_data["so_ung_vien_hop_le"] == 7, gen_excl_data
            ids_excl = {c["ma_cau_hoi"] for c in gen_excl_data["de_goc"]}
            assert nhom_mcq_con[0]["ma_cau_hoi"] not in ids_excl
            assert nhom_mcq_con[1]["ma_cau_hoi"] not in ids_excl
            assert client.delete(f"/api/de-thi/{ma_de_mot_phan}").status_code == 200

            _in_buoc(
                7,
                f"Xuất de/dap_an/zip hợp lệ (khớp {len(stt_de)} số câu Đề–Đáp án, đồng bộ GROUP_MCQ đảo thứ tự & loại trừ nguyên khối Cha–Con)",
            )

            # --- Bước 8: Kiểm chứng CRUD Kho câu hỏi (so_de_dang_dung, PUT re-embed, DELETE xóa mềm) ---
            res_bank_all = client.get(
                "/api/cau-hoi",
                params={"ma_mon_hoc": MA_MON_TAM, "kich_thuoc_trang": 20, "trang": 1},
            )
            assert res_bank_all.status_code == 200, res_bank_all.text
            ds_don_vi = res_bank_all.json()["danh_sach"]
            assert len(ds_don_vi) == 6, ds_don_vi
            assert all(dv["so_de_dang_dung"] == 1 for dv in ds_don_vi), ds_don_vi

            # 8a. PUT câu đơn (ESSAY) -> tự động re-embed
            dv_don = next(
                dv for dv in ds_don_vi if not dv["la_nhom"] and dv["loai_cau"] == "ESSAY"
            )
            res_put_don = client.put(
                f"/api/cau-hoi/{dv_don['ma_cau_hoi']}",
                json={
                    "noi_dung": (
                        "Trình bày nguyên lý hàm băm chia lấy dư h(k) = k % m "
                        "và nêu vai trò của số nguyên tố m khi tránh đụng độ."
                    ),
                    "ma_chuong": dv_don["ma_chuong"],
                    "bloom": dv_don["ma_muc_do"],
                    "clo": dv_don["clo"],
                    "dap_an": dv_don["dap_an_dung"],
                },
            )
            assert res_put_don.status_code == 200, res_put_don.text
            assert res_put_don.json()["da_tinh_lai_vector"] is True

            # 8b. PUT khối nhóm: (1) hoán đổi trực tiếp nội dung 2 ý con trong cùng nhóm không nổ 23505 trên uq_cau_hoi_ma_bam;
            #     (2) sửa Đề dẫn Cha -> cascade re-embed toàn bộ ý con
            dv_nhom = next(
                dv for dv in ds_don_vi if dv["la_nhom"] and dv["loai_cau"] == "GROUP_ESSAY"
            )
            y_a, y_b = dv_nhom["cac_y_con"][0], dv_nhom["cac_y_con"][1]
            res_put_swap = client.put(
                f"/api/cau-hoi/{dv_nhom['ma_cau_hoi']}",
                json={
                    "noi_dung": dv_nhom["noi_dung"],
                    "ma_chuong": dv_nhom["ma_chuong"],
                    "cac_y_con": [
                        {
                            "ma_cau_hoi": y_a["ma_cau_hoi"],
                            "noi_dung": y_b["noi_dung"],
                            "bloom": y_b["ma_muc_do"],
                            "clo": y_b["clo"],
                            "trong_so": y_b.get("trong_so"),
                            "dap_an": y_b["dap_an_dung"],
                        },
                        {
                            "ma_cau_hoi": y_b["ma_cau_hoi"],
                            "noi_dung": y_a["noi_dung"],
                            "bloom": y_a["ma_muc_do"],
                            "clo": y_a["clo"],
                            "trong_so": y_a.get("trong_so"),
                            "dap_an": y_a["dap_an_dung"],
                        },
                    ],
                },
            )
            assert res_put_swap.status_code == 200, f"PUT hoán đổi 2 ý con lỗi: {res_put_swap.text}"
            swap_con = res_put_swap.json()["don_vi"]["cac_y_con"]
            assert [c["noi_dung"] for c in swap_con] == [y_b["noi_dung"], y_a["noi_dung"]]

            res_put_nhom = client.put(
                f"/api/cau-hoi/{dv_nhom['ma_cau_hoi']}",
                json={
                    "noi_dung": f"{dv_nhom['noi_dung']} (Phiên bản cập nhật Smoke E2E)",
                    "ma_chuong": dv_nhom["ma_chuong"],
                    "cac_y_con": [
                        {
                            "ma_cau_hoi": c["ma_cau_hoi"],
                            "noi_dung": c["noi_dung"],
                            "bloom": c["ma_muc_do"],
                            "clo": c["clo"],
                            "trong_so": c.get("trong_so"),
                            "dap_an": c["dap_an_dung"],
                        }
                        for c in swap_con
                    ],
                },
            )
            assert res_put_nhom.status_code == 200, res_put_nhom.text
            assert res_put_nhom.json()["da_tinh_lai_vector"] is True

            # 8c. DELETE xóa mềm 1 đơn vị đang thuộc đề đã lưu -> ẩn khỏi Kho câu hỏi, đề cũ giữ nguyên 9 câu
            res_del_q = client.delete(f"/api/cau-hoi/{dv_don['ma_cau_hoi']}")
            assert res_del_q.status_code == 200, res_del_q.text
            assert res_del_q.json()["da_xoa"] is True

            res_bank_after = client.get(
                "/api/cau-hoi",
                params={"ma_mon_hoc": MA_MON_TAM, "kich_thuoc_trang": 20, "trang": 1},
            )
            assert res_bank_after.status_code == 200, res_bank_after.text
            assert res_bank_after.json()["tong_don_vi"] == 5, res_bank_after.json()

            res_detail_after = client.get(f"/api/de-thi/{MA_DE_TAM}")
            assert res_detail_after.status_code == 200, res_detail_after.text
            assert len(res_detail_after.json()["cac_cau"]) == 9, res_detail_after.json()
            _in_buoc(
                8,
                "Kiểm chứng CRUD Kho câu hỏi: so_de_dang_dung=1, PUT re-embed đơn & nhóm, DELETE xóa mềm giữ nguyên đề cũ (9 câu)",
            )

            # --- Bước 9: Xóa đề thi ---
            res_del = client.delete(f"/api/de-thi/{MA_DE_TAM}")
            assert res_del.status_code == 200, res_del.text
        finally:
            don_sach_mon_tam(MA_MON_TAM)

        res_tq_sau = client.get("/api/tong-quan")
        assert res_tq_sau.status_code == 200, res_tq_sau.text
        snapshot_sau = res_tq_sau.json()
        assert snapshot_sau == snapshot_truoc, (
            f"Snapshot tổng quan không khớp sau khi dọn dẹp: trước={snapshot_truoc}, sau={snapshot_sau}"
        )
        _in_buoc(9, f"Xóa đề, dọn sạch {MA_MON_TAM} và đối chiếu snapshot khớp 100%: {snapshot_sau}")


if __name__ == "__main__":
    _chay_kich_ban()
    print("HOAN TAT SMOKE E2E: 9/9 BUOC PASS 100%.")
