"""BGE-small sentence embeddings on CPU. Vectors are normalised, so a dot product is cosine similarity."""
from __future__ import annotations

import numpy as np

from .config import Config


class Embedder:
    def __init__(self, cfg: Config):
        from sentence_transformers import SentenceTransformer
        self.instruction = cfg["retrieval"]["query_instruction"]
        self.model = SentenceTransformer(cfg["retrieval"]["embedding_model"], device="cpu")

    def queries(self, texts: list[str]) -> np.ndarray:
        return self._encode([self.instruction + t for t in texts])

    def passages(self, texts: list[str], progress: bool = False) -> np.ndarray:
        return self._encode(texts, progress)

    def _encode(self, texts, progress=False):
        return self.model.encode(texts, batch_size=64, normalize_embeddings=True, convert_to_numpy=True,
                                 show_progress_bar=progress).astype("float32")
