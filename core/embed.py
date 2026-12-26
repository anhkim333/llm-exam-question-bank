from __future__ import annotations

import threading

import numpy as np
from pyvi import ViTokenizer
from sentence_transformers import SentenceTransformer

MODEL_NAME = "bkai-foundation-models/vietnamese-bi-encoder"
EMBEDDING_DIM = 768
_EMBED_LOCK = threading.Lock()
_model = None


def load_model():
    global _model
    with _EMBED_LOCK:
        if _model is None:
            _model = SentenceTransformer(MODEL_NAME)
        return _model


def segment_text(text: str) -> str:
    with _EMBED_LOCK:
        return ViTokenizer.tokenize(text)


def embed_many(texts: list[str]) -> np.ndarray:
    global _model
    if isinstance(texts, str):
        raise TypeError("embed_many cần một danh sách chuỗi, không phải một chuỗi đơn. Hãy dùng embed_one.")
    for i, t in enumerate(texts):
        if not isinstance(t, str):
            raise ValueError(f"Phần tử số {i} không phải chuỗi (str): {type(t).__name__}")  # noqa: TRY004
        if t.strip() == "":
            raise ValueError(f"Phần tử số {i} bị rỗng.")

    if len(texts) == 0:
        return np.zeros((0, EMBEDDING_DIM), dtype=np.float32)

    with _EMBED_LOCK:
        if _model is None:
            _model = SentenceTransformer(MODEL_NAME)
        segmented = [ViTokenizer.tokenize(t) for t in texts]
        vectors = _model.encode(segmented, normalize_embeddings=True, show_progress_bar=False)
    return np.asarray(vectors, dtype=np.float32)


def embed_one(text: str) -> np.ndarray:
    return embed_many([text])[0]
