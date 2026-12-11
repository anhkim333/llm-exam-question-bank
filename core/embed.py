import numpy as np
from pyvi import ViTokenizer
from sentence_transformers import SentenceTransformer

MODEL_NAME = "bkai-foundation-models/vietnamese-bi-encoder"
EMBEDDING_DIM = 768
_model = None

def load_model():
    global _model
    if _model is None:
        _model = SentenceTransformer(MODEL_NAME)
    return _model

def segment_text(text: str) -> str:
    return ViTokenizer.tokenize(text)

def embed_many(texts: list[str]) -> np.ndarray:
    if isinstance(texts, str):
        raise TypeError("embed_many cần một danh sách chuỗi, không phải một chuỗi đơn. Hãy dùng embed_one.")
    for i, t in enumerate(texts):
        if not isinstance(t, str):
            raise ValueError(f"Phần tử số {i} không phải chuỗi (str): {type(t).__name__}")
        if t.strip() == "":
            raise ValueError(f"Phần tử số {i} bị rỗng.")

    if len(texts) == 0:
        return np.zeros((0, EMBEDDING_DIM), dtype=np.float32)

    segmented = []
    for t in texts:
        segmented.append(segment_text(t))
    model = load_model()
    vectors = model.encode(segmented, normalize_embeddings=True, show_progress_bar=False)
    return np.asarray(vectors, dtype=np.float32)

def embed_one(text: str) -> np.ndarray:
    return embed_many([text])[0]
