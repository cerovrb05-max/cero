"""Loads the heavy parts (embedding model, indexes) once and hands out ready pipelines."""
from __future__ import annotations

import threading

from . import data
from .config import Config
from .db import DB
from .gateway import Gateway
from .pipeline import Params, Pipeline
from .retrieval import Retriever


class Runtime:
    def __init__(self, cfg: Config | None = None, embedder=None):
        self.cfg = cfg or Config()
        self.db = DB(self.cfg.db_path)
        self._embedder, self._retrievers, self._lock = embedder, {}, threading.RLock()

    @property
    def embedder(self):
        with self._lock:
            if self._embedder is None:
                from .embed import Embedder
                self._embedder = Embedder(self.cfg)
            return self._embedder

    def retriever(self, dataset: str) -> Retriever:
        with self._lock:
            if dataset not in self._retrievers:
                self._retrievers[dataset] = Retriever(self.cfg, dataset, data.passages(self.cfg, dataset), self.embedder)
            return self._retrievers[dataset]

    def pipeline(self, dataset: str = "hotpot", mode: str = "live", params: Params | None = None, router=None,
                 memo: dict | None = None, on_wait=None, gateway: Gateway | None = None) -> Pipeline:
        gateway = gateway or Gateway(self.cfg, self.db, mode, on_wait)
        return Pipeline(self.cfg, self.db, gateway, self.retriever(dataset), self.embedder, params, router, memo)

    def embed_one(self, query: str):
        return self.embedder.queries([query])[0]
