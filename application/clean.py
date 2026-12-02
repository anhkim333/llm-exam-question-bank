import unicodedata
import re
import hashlib

WORD_CHARS = {"“": '"', "”": '"', "‘": "'", "’": "'", "—": "-", "–": "-"}
PREFIX_WORD = re.compile(r"^(câu hỏi|câu|bài)\s*\d+\s*(:|\.(?!\d)|\))\s*", re.IGNORECASE)
PREFIX_NUM = re.compile(r"^\d+\s*[.)]\s+")

def clean_question(raw: str) -> dict[str, str]:
    if not isinstance(raw, str):
        raise ValueError("Câu hỏi phải là chuỗi (str), nhưng nhận được: " + type(raw).__name__)

    text = unicodedata.normalize("NFC", raw)
    for old, new in WORD_CHARS.items():
        text = text.replace(old, new)
    text = " ".join(text.split())
    if text == "":
        raise ValueError("Câu hỏi rỗng hoặc chỉ gồm khoảng trắng.")

    while True:
        before = text
        text = PREFIX_WORD.sub("", text)
        text = PREFIX_NUM.sub("", text)
        if text == before:
            break

    if not any(c.isalnum() for c in text):
        raise ValueError("Câu hỏi không còn chữ hoặc số sau khi làm sạch: " + repr(raw))

    hash_key = text.casefold().strip(".?!,:; ")
    content_hash = hashlib.sha256(hash_key.encode("utf-8")).hexdigest()

    return {"clean_text": text, "content_hash": content_hash}
