import numpy as np
from application.clean import clean_question
from application.embed import embed_many, segment_text, EMBEDDING_DIM

SAMPLES = [
    "Nước sôi ở bao nhiêu độ C ở áp suất thường?",
    "Câu hỏi 2.   “Python”  là ngôn ngữ\n lập trình — thông dịch hay biên dịch?  ",
    "Bài 3)  Hãy  nêu ‘ý nghĩa’ của\tTCP/IP –\n trong mạng máy tính. ",
    "Câu 1: Thủ đô của Việt Nam là thành phố nào?",
    "  2)  THỦ ĐÔ CỦA VIỆT NAM LÀ THÀNH PHỐ NÀO.  ",
    "Biến user_id nhận giá trị 1.5 khi điều kiện a<b đúng hay sai?",
    "   \n  ",
]
PAIR = (3, 4)

results = {}
for i, raw in enumerate(SAMPLES):
    print(f"\n=== Mẫu {i + 1} ===")
    print("Gốc        :", repr(raw))
    try:
        results[i] = clean_question(raw)
    except ValueError as e:
        print("BỊ CHẶN bởi ValueError:", e)
        continue
    print("clean_text :", results[i]["clean_text"])
    print("content_hash:", results[i]["content_hash"])
    print("Sau pyvi   :", segment_text(results[i]["clean_text"]))

a = results[PAIR[0]]["content_hash"]
b = results[PAIR[1]]["content_hash"]
print("\n=== Cặp câu trùng ===")
print("Trùng hash:", a == b, "| độ dài hash:", len(a), len(b))

clean_texts = []
for r in results.values():
    clean_texts.append(r["clean_text"])
vectors = embed_many(clean_texts)
norms = np.linalg.norm(vectors, axis=1)
print("\n=== Vector ===")
print("shape =", vectors.shape, "| dtype =", vectors.dtype)
print("L2 norm:", np.round(norms, 6))
print("Đạt shape:", vectors.shape == (len(clean_texts), EMBEDDING_DIM))
print("Đạt dtype:", vectors.dtype == np.float32)
print("Đạt L2   :", bool(np.all(np.abs(norms - 1.0) < 1e-5)))
