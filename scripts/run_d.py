from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Any

import numpy as np

from application import clean, import_data, reader, sts, sts_rules

MA_MON_HOC = "DSA"
TOP_K_THI_NGHIEM = 5
TIEN_TO_DE_GOC = "De1_"
TIEN_TO_DE_KIEM_TRA = "De2_"


def tinh_cosine(vec_a: Any, vec_b: Any) -> float:
    a = np.asarray(vec_a, dtype=np.float64)
    b = np.asarray(vec_b, dtype=np.float64)
    mau_so = float(np.linalg.norm(a) * np.linalg.norm(b))
    if mau_so == 0.0:
        raise ValueError("Không tính được cosine vì có vector độ dài bằng 0.")
    return float(np.dot(a, b) / mau_so)


def tom_tat_khoang(
    diem_theo_nhan: dict[str, list[float]],
) -> dict[str, tuple[float, float]]:
    return {nhan: (min(d), max(d)) for nhan, d in diem_theo_nhan.items() if d}


def nhan_ngan_bay(ly_do_bay: list[str]) -> str:
    kieu = {
        "Lệch phủ định": "phủ định",
        "Lệch cặp đối lập": "đối lập",
        "Lệch số liệu": "số liệu",
    }
    nhan = [
        ten
        for tien_to, ten in kieu.items()
        if any(x.startswith(tien_to) for x in ly_do_bay)
    ]
    return "+".join(nhan) if nhan else "-"


def dinh_dang_bang(tieu_de: list[str], cac_dong: list[list[str]]) -> str:
    bang = [tieu_de] + cac_dong
    rong = [max(len(str(d[i])) for d in bang) for i in range(len(tieu_de))]
    dong_chu = [
        "  ".join(str(o).ljust(r) for o, r in zip(d, rong)).rstrip() for d in bang
    ]
    return "\n".join([dong_chu[0], "  ".join("-" * r for r in rong), *dong_chu[1:]])


def cat_ngan(van_ban: str, do_dai: int = 60) -> str:
    return van_ban if len(van_ban) <= do_dai else van_ban[: do_dai - 3] + "..."


def buoc_1(duong_dan: Path) -> None:
    print("=== BƯỚC 1: nạp ngân hàng gốc (Đề 1) ===")
    thong_ke = import_data.nap_ngan_hang(duong_dan, tien_to_nguon=TIEN_TO_DE_GOC)
    import_data.in_thong_ke(thong_ke)
    if thong_ke["loi"]:
        raise RuntimeError(
            "Bước 1 có dòng lỗi (xem chi tiết ở trên); sửa Excel rồi chạy lại."
        )


def _chay_de_2(
    duong_dan: Path, pt: sts.PhuThuoc, nguong_trung: float, nguong_nghi: float
) -> list[dict[str, Any]]:
    ket_qua: list[dict[str, Any]] = []
    for cau in reader.doc_ngan_hang(duong_dan, TIEN_TO_DE_KIEM_TRA):
        try:
            kq = sts.kiem_tra_trung(
                cau["noi_dung"],
                MA_MON_HOC,
                top_k=TOP_K_THI_NGHIEM,
                nguong_trung=nguong_trung,
                nguong_nghi_trung=nguong_nghi,
                ghi_log=False,
                phu_thuoc=pt,
            )
        except ValueError as loi:
            print(f"  Bỏ qua {cau['ma_nguon']}: {loi}")
            continue
        ket_qua.append(
            {"ma_nguon": cau["ma_nguon"], "noi_dung": cau["noi_dung"], "kq": kq}
        )
    return ket_qua


def _in_bang_nghi_trung(
    ket_qua: list[dict[str, Any]], ma_nguon_cua: dict[int, str]
) -> None:
    dong: list[list[str]] = []
    for muc in ket_qua:
        kq: sts.KetQuaKiemTra = muc["kq"]
        if kq.ket_luan == sts.MOI or not kq.ung_vien:
            continue
        top1 = kq.ung_vien[0]
        dong.append(
            [
                muc["ma_nguon"],
                ma_nguon_cua.get(top1.ma_cau_hoi, f"id={top1.ma_cau_hoi}"),
                f"{top1.diem_cosine:.4f}",
                top1.ket_luan_tho,
                top1.ket_luan,
                nhan_ngan_bay(top1.ly_do_bay),
            ]
        )
    print(f"\nCác câu Đề 2 có kết quả TRUNG hoặc NGHI_TRUNG ({len(dong)}/{len(ket_qua)} câu):")
    tieu_de = ["CauDe2", "HangDe1", "Cosine", "KetLuan_Tho", "KetLuan_Sau", "Bay"]
    print(dinh_dang_bang(tieu_de, dong) if dong else "  (không có câu nào)")


def _in_doi_chieu_trung_y(
    cap_trung: list[dict[str, str]],
    ket_qua: list[dict[str, Any]],
    ma_nguon_cua: dict[int, str],
) -> None:
    theo_de2: dict[str, sts.KetQuaKiemTra] = {m["ma_nguon"]: m["kq"] for m in ket_qua}
    dong: list[list[str]] = []
    for cap in cap_trung:
        kq = theo_de2.get(cap["ma_nguon_b"])
        if kq is None:
            dong.append(
                [
                    cap["ma_cap"],
                    cap["ma_nguon_b"],
                    cap["ma_nguon_a"],
                    "?",
                    "-",
                    "không chạy được",
                ]
            )
            continue
        thu_tu = [ma_nguon_cua.get(u.ma_cau_hoi) for u in kq.ung_vien]
        if cap["ma_nguon_a"] in thu_tu:
            hang = thu_tu.index(cap["ma_nguon_a"]) + 1
            u = kq.ung_vien[hang - 1]
            dong.append(
                [
                    cap["ma_cap"],
                    cap["ma_nguon_b"],
                    cap["ma_nguon_a"],
                    str(hang),
                    f"{u.diem_cosine:.4f}",
                    "HẠNG 1" if hang == 1 else f"hạng {hang}",
                ]
            )
        else:
            dong.append(
                [
                    cap["ma_cap"],
                    cap["ma_nguon_b"],
                    cap["ma_nguon_a"],
                    f">{TOP_K_THI_NGHIEM}",
                    "-",
                    f"NGOÀI top {TOP_K_THI_NGHIEM}",
                ]
            )
    print("\nĐối chiếu 3 cặp TRUNG_Y (câu Đề 1 mong đợi có đứng hạng 1 không):")
    print(
        dinh_dang_bang(
            ["MaCap", "CauDe2", "KyVongDe1", "Hang", "Cosine", "DanhGia"], dong
        )
    )


def _da_co_log(noi_dung_sach: str, ma_cau_hoi_trung: int) -> int | None:
    from application.db import get_connection

    conn = get_connection()
    try:
        with conn, conn.cursor() as cur:
            cur.execute(
                "SELECT ma_lich_su FROM lich_su_kiem_tra_trung "
                "WHERE noi_dung_kiem_tra = %s AND ma_cau_hoi_trung = %s ORDER BY ma_lich_su LIMIT 1",
                (noi_dung_sach, ma_cau_hoi_trung),
            )
            dong = cur.fetchone()
    finally:
        conn.close()
    return int(dong[0]) if dong else None


def _doc_dong_log(ma_lich_su: int) -> tuple[Any, ...] | None:
    from application.db import get_connection

    conn = get_connection()
    try:
        with conn, conn.cursor() as cur:
            cur.execute(
                "SELECT ma_lich_su, ma_cau_hoi_trung, diem_tuong_dong, thuat_toan_su_dung "
                "FROM lich_su_kiem_tra_trung WHERE ma_lich_su = %s",
                (ma_lich_su,),
            )
            return cur.fetchone()
    finally:
        conn.close()


def _ghi_log_mau(
    ket_qua: list[dict[str, Any]],
    pt: sts.PhuThuoc,
    nguong_trung: float,
    nguong_nghi: float,
) -> None:
    ung_cu = [
        m
        for m in ket_qua
        if m["kq"].ket_luan != sts.MOI and m["kq"].diem_cao_nhat is not None
    ]
    print("\nKiểm chứng bảng lich_su_kiem_tra_trung (1 ca mẫu):")
    if not ung_cu:
        print("  Không có ca TRUNG/NGHI_TRUNG nào để ghi.")
        return
    mau = max(ung_cu, key=lambda m: float(m["kq"].diem_cao_nhat))
    kq_mau: sts.KetQuaKiemTra = mau["kq"]
    chinh = next(
        (u for u in kq_mau.ung_vien if u.ket_luan == kq_mau.ket_luan), None
    )
    if chinh is None:
        return
    ma_cu = _da_co_log(kq_mau.noi_dung_da_lam_sach, chinh.ma_cau_hoi)
    if ma_cu is not None:
        print(
            f"  Ca {mau['ma_nguon']} đã có log (ma_lich_su={ma_cu}), không ghi thêm. Dòng: {_doc_dong_log(ma_cu)}"
        )
        return
    moi = sts.kiem_tra_trung(
        mau["noi_dung"],
        MA_MON_HOC,
        top_k=TOP_K_THI_NGHIEM,
        nguong_trung=nguong_trung,
        nguong_nghi_trung=nguong_nghi,
        ghi_log=True,
        phu_thuoc=pt,
    )
    dong_log = _doc_dong_log(moi.ma_lich_su) if moi.ma_lich_su is not None else None
    print(
        f"  Đã ghi log cho {mau['ma_nguon']}: ma_lich_su={moi.ma_lich_su}. Dòng đọc lại: {dong_log}"
    )


def buoc_2(duong_dan: Path, nguong_trung: float, nguong_nghi: float) -> None:
    print("\n=== BƯỚC 2: test lọc Đề 2 trên DB thật (không insert Đề 2) ===")
    pt = sts.tao_phu_thuoc_that()
    ma_nguon_cua = import_data.lay_anh_xa_ma_nguon()
    ket_qua = _chay_de_2(duong_dan, pt, nguong_trung, nguong_nghi)
    _in_bang_nghi_trung(ket_qua, ma_nguon_cua)
    cap_trung = [
        c
        for c in reader.doc_cap_test_sts(duong_dan)
        if c["nhan_sts"] == "trung" and c["ma_nguon_b"].startswith(TIEN_TO_DE_KIEM_TRA)
    ]
    _in_doi_chieu_trung_y(cap_trung, ket_qua, ma_nguon_cua)
    _ghi_log_mau(ket_qua, pt, nguong_trung, nguong_nghi)


def do_14_cap(
    duong_dan: Path, nguong_trung: float, nguong_nghi: float
) -> list[dict[str, Any]]:
    cap = reader.doc_cap_test_sts(duong_dan)
    cau_a = [clean.clean_question(c["noi_dung_a"])["clean_text"] for c in cap]
    cau_b = [clean.clean_question(c["noi_dung_b"])["clean_text"] for c in cap]
    from application.embed import embed_many

    vector = embed_many(cau_a + cau_b)
    ket_qua: list[dict[str, Any]] = []
    for i, c in enumerate(cap):
        cosine = tinh_cosine(vector[i], vector[len(cap) + i])
        tho = sts.phan_loai(cosine, nguong_trung, nguong_nghi)
        ly_do = sts_rules.kiem_tra_bay(cau_a[i], cau_b[i]) if tho != sts.MOI else []
        sau, _ = sts.ap_hau_kiem(tho, ly_do)
        ket_qua.append(
            {
                "ma_cap": c["ma_cap"],
                "nhan": c["nhan_sts"],
                "cosine": cosine,
                "tho": tho,
                "ly_do": ly_do,
                "sau": sau,
            }
        )
    return ket_qua


def _in_tom_tat_khoang(
    ket_qua: list[dict[str, Any]], nguong_trung: float, nguong_nghi: float
) -> None:
    diem: dict[str, list[float]] = {}
    for m in ket_qua:
        diem.setdefault(m["nhan"], []).append(m["cosine"])
    print("\nKhoảng điểm cosine theo nhãn gốc:")
    for nhan, (thap, cao) in tom_tat_khoang(diem).items():
        print(f"  {nhan:<9} ({len(diem[nhan])} cặp): min={thap:.4f}  max={cao:.4f}")
    if "trung" in diem and "tuong_tu" in diem:
        tach_duoc = min(diem["trung"]) > max(diem["tuong_tu"])
        print(
            "  -> "
            + (
                "Hai nhóm TÁCH ĐƯỢC bằng một ngưỡng cosine."
                if tach_duoc
                else "Hai nhóm CHỒNG LẤN: không ngưỡng đơn nào tách sạch, cần hậu kiểm + duyệt tay."
            )
        )
    trung_bi_sot = sum(1 for m in ket_qua if m["nhan"] == "trung" and m["sau"] == sts.MOI)
    tuong_tu_lot = sum(
        1 for m in ket_qua if m["nhan"] == "tuong_tu" and m["sau"] == sts.TRUNG
    )
    tuong_tu_lot_tho = sum(
        1 for m in ket_qua if m["nhan"] == "tuong_tu" and m["tho"] == sts.TRUNG
    )
    print(
        f"  Với ngưỡng {nguong_trung}/{nguong_nghi}: 'trung' bị xếp MOI = {trung_bi_sot}; "
        f"'tuong_tu' bị xếp TRUNG = {tuong_tu_lot_tho} (trước hậu kiểm) -> {tuong_tu_lot} (sau hậu kiểm)."
    )


def buoc_3(duong_dan: Path, nguong_trung: float, nguong_nghi: float) -> None:
    print("\n=== BƯỚC 3: đo 14 cặp CapTrung_TestSTS ===")
    ket_qua = do_14_cap(duong_dan, nguong_trung, nguong_nghi)
    dong = [
        [
            m["ma_cap"],
            m["nhan"],
            f"{m['cosine']:.4f}",
            m["tho"],
            nhan_ngan_bay(m["ly_do"]),
            m["sau"],
        ]
        for m in ket_qua
    ]
    print(
        dinh_dang_bang(
            [
                "MaCap",
                "Nhan_Goc",
                "Cosine",
                "KetLuan_Tho",
                "Bay_PhatHien",
                "KetLuan_SauHauKiem",
            ],
            dong,
        )
    )
    for m in ket_qua:
        for ly_do in m["ly_do"]:
            print(f"  {m['ma_cap']}: {cat_ngan(ly_do, 110)}")
    _in_tom_tat_khoang(ket_qua, nguong_trung, nguong_nghi)
    print(
        "\nLưu ý: cosine KHÔNG phải phần trăm trùng; hai ngưỡng mặc định chỉ là điểm khởi đầu."
    )


def doc_tham_so(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Thực nghiệm Bước D: nạp DB, lọc Đề 2, đo ngưỡng."
    )
    parser.add_argument("--excel", type=Path, default=reader.DUONG_DAN_MAC_DINH)
    parser.add_argument(
        "--nguong-trung", type=float, default=sts.NGUONG_TRUNG_MAC_DINH
    )
    parser.add_argument(
        "--nguong-nghi-trung", type=float, default=sts.NGUONG_NGHI_TRUNG_MAC_DINH
    )
    parser.add_argument(
        "--chi-buoc-3",
        action="store_true",
        help="Chỉ đo 14 cặp, không cần PostgreSQL.",
    )
    parser.add_argument(
        "--nap-tat-ca",
        action="store_true",
        help="Sau khi đo, nạp cả 94 câu vào DB.",
    )
    return parser.parse_args(argv)


def _loi_co_the_gap() -> tuple[type[BaseException], ...]:
    loi: list[type[BaseException]] = [
        FileNotFoundError,
        ValueError,
        RuntimeError,
        ImportError,
    ]
    try:
        import psycopg2

        loi.append(psycopg2.Error)
    except ImportError:
        pass
    return tuple(loi)


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if callable(reconfigure):
            reconfigure(encoding="utf-8")

    args = doc_tham_so(argv)
    try:
        sts.kiem_tra_nguong(args.nguong_trung, args.nguong_nghi_trung)
        if not args.chi_buoc_3:
            buoc_1(args.excel)
            buoc_2(args.excel, args.nguong_trung, args.nguong_nghi_trung)
        buoc_3(args.excel, args.nguong_trung, args.nguong_nghi_trung)
        if args.nap_tat_ca:
            print("\n=== NẠP TẤT CẢ 94 CÂU ===")
            import_data.in_thong_ke(import_data.nap_ngan_hang(args.excel))
    except _loi_co_the_gap() as loi:
        print(f"\nLỖI ({type(loi).__name__}): {loi}", file=sys.stderr)
        print(
            "Gợi ý: kiểm tra file .env (DB_PASSWORD...), PostgreSQL đã chạy, đã chạy init_db.sql, "
            "đã `pip install -r requirements.txt`.",
            file=sys.stderr,
        )
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())