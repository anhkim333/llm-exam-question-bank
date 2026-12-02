import numpy as np
from psycopg2.errors import UniqueViolation

from application.clean import clean_question
from application.embed import MODEL_NAME, embed_one
from application.db import (VECTOR_DIM, find_by_hash, insert_duplicate_log, insert_question,search_top_k)

CAU_HOI_MAU = [
    ("INT1234", 1, 1, "Trình bày nguyên lý hoạt động LIFO của cấu trúc dữ liệu ngăn xếp (Stack)."),
    ("INT1234", 1, 2, "Phân biệt cấu trúc dữ liệu ngăn xếp (Stack) và hàng đợi (Queue)."),
    ("INT1234", 2, 3, "Phân tích độ phức tạp thời gian của thuật toán sắp xếp nhanh QuickSort."),
    ("INT1234", 2, 4, "Khi nào nên dùng tìm kiếm nhị phân thay cho tìm kiếm tuần tự?"),
    ("INT1332", 3, 1, "Khóa chính của một bảng trong cơ sở dữ liệu quan hệ là gì?"),
    ("INT1332", 3, 2, "Phân biệt khóa chính và khóa ngoại trong mô hình quan hệ."),
]
CHUONG_CUA_INT1332 = {3}


def buoc_1_nap_du_lieu():
    print("=== 1. Nạp dữ liệu mẫu ===")
    for ma_mon, ma_chuong, ma_muc_do, noi_dung in CAU_HOI_MAU:
        kq = clean_question(noi_dung)
        da_co = find_by_hash(kq["content_hash"])
        if da_co is not None:
            print(f"[BỎ QUA] {ma_mon} đã có ma_cau_hoi={da_co['ma_cau_hoi']}: {kq['clean_text']}")
            continue
        vec = embed_one(kq["clean_text"])
        ma_moi = insert_question(ma_chuong, ma_muc_do, kq["clean_text"],
                kq["content_hash"], vec, MODEL_NAME)
        print(f"[ĐÃ NẠP] {ma_mon} ma_cau_hoi={ma_moi}: {kq['clean_text']}")


def buoc_2_kiem_tra_tang_1():
    print("\n=== 2. Tầng 1: trùng mã băm ===")
    _, ma_chuong, ma_muc_do, goc = CAU_HOI_MAU[0]
    ban_sao = "Câu 99: " + goc.upper()
    kq = clean_question(ban_sao)
    print(f"Bản sao: {ban_sao!r}")
    print(f"clean_text sau làm sạch: {kq['clean_text']!r}")

    tim_thay = find_by_hash(kq["content_hash"])
    if tim_thay is None:
        print("[LỖI] find_by_hash không bắt được bản sao. Bỏ qua phép thử UniqueViolation.")
        return
    print(f"[OK] find_by_hash bắt được ngay, trùng ma_cau_hoi={tim_thay['ma_cau_hoi']}")

    vec_mau = np.zeros(VECTOR_DIM, dtype=np.float32)
    vec_mau[0] = 1.0
    try:
        insert_question(ma_chuong, ma_muc_do, kq["clean_text"], kq["content_hash"],
                        vec_mau, MODEL_NAME)
        print("[LỖI] DB cho phép chèn trùng mã băm")
    except UniqueViolation:
        print("[OK] PostgreSQL ném UniqueViolation, chặn cứng ở tầng DB")

def buoc_3_kiem_tra_tang_2():
    print("\n=== 3. Tầng 2: top-k pgvector + tách môn ===")
    cau_moi = "Giải thích cơ chế vào sau ra trước của ngăn xếp Stack."
    kq = clean_question(cau_moi)
    vec = embed_one(kq["clean_text"])
    ket_qua = search_top_k(vec, ma_mon_hoc="INT1234", top_k=5, ten_model=MODEL_NAME)

    print(f"Câu kiểm tra: {cau_moi}")
    print(f"{'Hạng':<6}{'ma_cau_hoi':<12}{'Cosine':<9}{'Quy đổi':<9}Nội dung")
    for hang, r in enumerate(ket_qua, start=1):
        diem = r["diem_tuong_dong"]
        quy_doi = f"{max(0.0, diem) * 100:.1f}%"
        print(f"{hang:<6}{r['ma_cau_hoi']:<12}{diem:<9.4f}{quy_doi:<9}{r['noi_dung']}")

    if any(r["ma_chuong"] in CHUONG_CUA_INT1332 for r in ket_qua):
        print("[LỖI] Có câu của môn INT1332 lọt vào kết quả")
    else:
        print("[OK] Không có câu nào của môn INT1332 trong kết quả")
    return cau_moi, ket_qua


def buoc_4_ghi_log(cau_moi, ket_qua):
    print("\n=== 4. Ghi log kiểm tra trùng ===")
    if not ket_qua:
        print("[BỎ QUA] Không có kết quả top-k để ghi log")
        return
    hang_1 = ket_qua[0]
    ma_lich_su = insert_duplicate_log(
        noi_dung_kiem_tra=cau_moi,
        ma_cau_hoi_trung=hang_1["ma_cau_hoi"],
        diem_tuong_dong=hang_1["diem_tuong_dong"],
        thuat_toan_su_dung="COSINE",
        ma_cau_hoi_goc=None,
    )
    print(f"[OK] Đã ghi ma_lich_su={ma_lich_su}")


def main():
    buoc_1_nap_du_lieu()
    buoc_2_kiem_tra_tang_1()
    cau_moi, ket_qua = buoc_3_kiem_tra_tang_2()
    buoc_4_ghi_log(cau_moi, ket_qua)


if __name__ == "__main__":
    main()