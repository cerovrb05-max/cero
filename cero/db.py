"""SQLite storage: response cache, one row per query, one row per model call, local energy profiles."""
from __future__ import annotations

import json
import sqlite3
import time
from contextlib import contextmanager

SCHEMA = """
CREATE TABLE IF NOT EXISTS cache (
  key TEXT PRIMARY KEY, provider TEXT, base_url TEXT, model_id TEXT, request TEXT, text TEXT,
  input_tokens INTEGER, output_tokens INTEGER, logprobs TEXT, latency_s REAL, wait_s REAL, created_at TEXT);
CREATE TABLE IF NOT EXISTS queries (
  id INTEGER PRIMARY KEY AUTOINCREMENT, created_at TEXT, source TEXT, strategy TEXT, dataset TEXT, qid TEXT,
  query TEXT, answer TEXT, status TEXT, complexity REAL, retrieval_dependence REAL, classifier TEXT,
  retrieved INTEGER, hyde INTEGER, hyde_reason TEXT, tier_first TEXT, tier_final TEXT, escalations INTEGER,
  confidence REAL, em REAL, f1 REAL, relevance REAL, latency_s REAL, ref_cost REAL, actual_cost REAL,
  local_wh REAL, local_label TEXT, api_wh REAL, api_wh_min REAL, api_wh_max REAL,
  local_gco2 REAL, api_gco2 REAL, api_embodied_gco2 REAL, models_fp TEXT, trace TEXT);
CREATE TABLE IF NOT EXISTS model_calls (
  id INTEGER PRIMARY KEY AUTOINCREMENT, query_id INTEGER REFERENCES queries(id), created_at TEXT, purpose TEXT,
  tier TEXT, provider TEXT, model_id TEXT, runs_on TEXT, from_cache INTEGER, input_tokens INTEGER,
  output_tokens INTEGER, latency_s REAL, confidence REAL, api_wh REAL, api_wh_min REAL, api_wh_max REAL,
  local_wh REAL, api_gco2 REAL, api_embodied_gco2 REAL, ref_cost REAL, actual_cost REAL);
CREATE TABLE IF NOT EXISTS local_energy (
  id INTEGER PRIMARY KEY AUTOINCREMENT, created_at TEXT, machine TEXT, stage TEXT, unit TEXT, count INTEGER,
  duration_s REAL, cpu_wh REAL, gpu_wh REAL, ram_wh REAL, wh_per_unit REAL, s_per_unit REAL,
  cpu_backend TEXT, cpu_label TEXT, cpu_model TEXT, os TEXT, codecarbon_version TEXT);
CREATE INDEX IF NOT EXISTS ix_calls_query ON model_calls(query_id);
"""


def now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


class DB:
    def __init__(self, path):
        self.path = str(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as c:
            c.executescript(SCHEMA)

    @contextmanager
    def connect(self):
        c = sqlite3.connect(self.path, timeout=30)
        c.row_factory = sqlite3.Row
        try:
            yield c
            c.commit()
        finally:
            c.close()

    def rows(self, sql: str, args=()) -> list[dict]:
        with self.connect() as c:
            return [dict(r) for r in c.execute(sql, args)]

    def one(self, sql: str, args=()) -> dict | None:
        r = self.rows(sql, args)
        return r[0] if r else None

    @staticmethod
    def _insert(c, table: str, row: dict, verb: str = "INSERT") -> int:
        cols = ", ".join(row)
        marks = ", ".join("?" * len(row))
        return c.execute(f"{verb} INTO {table} ({cols}) VALUES ({marks})", list(row.values())).lastrowid

    def insert(self, table: str, row: dict, verb: str = "INSERT") -> int:
        with self.connect() as c:
            return self._insert(c, table, row, verb)

    def log_query(self, row: dict, calls: list[dict]) -> int:
        """Writes the query and all its model calls in one transaction, so totals can never be partial."""
        row = {**row, "created_at": now(), "trace": json.dumps(row["trace"], ensure_ascii=False)}
        with self.connect() as c:
            qid = self._insert(c, "queries", row)
            for call in calls:
                self._insert(c, "model_calls", {**call, "query_id": qid, "created_at": now()})
        return qid
