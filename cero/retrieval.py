"""BM25, dense and hybrid search over one dataset's passages."""
from __future__ import annotations

import re
import time
from dataclasses import dataclass

import faiss
import numpy as np
from rank_bm25 import BM25Okapi

from .config import Config, digest

_WORD = re.compile(r"\w+", re.UNICODE)
# Very common words carry no signal for BM25 and make every search slower.
_STOP = set("a an and are as at be by for from has he in is it its of on or that the to was were will with".split())


def tokenize(text: str) -> list[str]:
    return [t for t in _WORD.findall(text.lower()) if t not in _STOP]


def rrf(rankings: list[list[int]], k: int) -> list[tuple[int, float]]:
    """Reciprocal rank fusion: each list adds 1 / (k + rank). Ties keep the lower index first."""
    scores: dict[int, float] = {}
    for ranking in rankings:
        for rank, doc in enumerate(ranking, start=1):
            scores[doc] = scores.get(doc, 0.0) + 1.0 / (k + rank)
    return sorted(scores.items(), key=lambda x: (-x[1], x[0]))


@dataclass
class Hit:
    pid: str
    title: str
    text: str
    score: float


@dataclass
class SearchResult:
    hits: list[Hit]
    relevance: float | None   # best cosine similarity in the dense list, None for BM25 alone
    seconds: dict[str, float]
    filtered: bool = False


class Retriever:
    def __init__(self, cfg: Config, dataset: str, passages: list[dict], embedder):
        self.cfg, self.dataset, self.passages, self.embedder = cfg, dataset, passages, embedder
        self.texts = [f"{p['title']}. {p['text']}" if p["title"] else p["text"] for p in passages]
        self.bm25 = BM25Okapi([tokenize(t) for t in self.texts])
        self.index = self._dense_index()
        self._titles = [re.sub(r"\s*\(.*?\)\s*$", "", p["title"] or "").lower() for p in passages]

    def _dense_index(self):
        tag = digest([self.cfg["retrieval"]["embedding_model"], [p["pid"] for p in self.passages], digest(self.texts)])
        path = self.cfg.path("data", "index", f"{self.dataset}-{tag}.npy")
        if path.exists():
            vectors = np.load(path)
        else:
            vectors = self.embedder.passages(self.texts, progress=len(self.texts) > 2000)
            np.save(path, vectors)
        index = faiss.IndexFlatIP(vectors.shape[1])
        index.add(vectors)
        return index

    def bm25_ids(self, query: str, n: int) -> list[int]:
        scores = self.bm25.get_scores(tokenize(query))
        n = min(n, len(scores))
        top = np.argpartition(-scores, n - 1)[:n]
        return [int(i) for i in top[np.lexsort((top, -scores[top]))] if scores[i] > 0]

    def dense_ids(self, vector: np.ndarray, n: int) -> tuple[list[int], float]:
        sims, ids = self.index.search(vector.reshape(1, -1), min(n, self.index.ntotal))
        return [int(i) for i in ids[0]], float(sims[0][0])

    def hyde_vector(self, query_vector: np.ndarray, hypothetical: str) -> np.ndarray:
        """Average of the query and the made-up passage, as in the HyDE paper."""
        v = (query_vector + self.embedder.passages([hypothetical])[0]) / 2
        return v / np.linalg.norm(v)

    def search(self, query: str, query_vector: np.ndarray | None = None, mode: str = "hybrid", k: int | None = None,
               title_filter: bool | None = None) -> SearchResult:
        r = self.cfg["retrieval"]
        k = k or r["top_k"]
        seconds, rankings, relevance = {}, [], None
        if mode in ("bm25", "hybrid"):
            t = time.perf_counter()
            rankings.append(self.bm25_ids(query, max(k, r["bm25_top"])))
            seconds["bm25_search"] = time.perf_counter() - t
        if mode in ("dense", "hybrid"):
            t = time.perf_counter()
            ids, relevance = self.dense_ids(query_vector, max(k, r["dense_top"]))
            rankings.append(ids)
            seconds["dense_search"] = time.perf_counter() - t
        fused = rrf(rankings, r["rrf_k"])
        filtered = False
        if r["title_filter"] if title_filter is None else title_filter:
            kept = self.filter_by_title(query, fused)
            filtered, fused = len(kept) < len(fused), kept
        hits = [Hit(self.passages[i]["pid"], self.passages[i]["title"], self.passages[i]["text"], s) for i, s in fused[:k]]
        return SearchResult(hits, relevance, seconds, filtered)

    def filter_by_title(self, query: str, fused: list[tuple[int, float]]) -> list[tuple[int, float]]:
        """Metadata filter: if the question names an article title, keep only articles it names."""
        q = f" {' '.join(_WORD.findall(query.lower()))} "
        named = [(i, s) for i, s in fused
                 if len(self._titles[i]) > 3 and f" {' '.join(_WORD.findall(self._titles[i]))} " in q]
        return named or fused
