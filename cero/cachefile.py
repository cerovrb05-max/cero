"""Moves the response cache in and out of one file, so a fresh clone can reproduce results without new calls."""
from __future__ import annotations

import gzip
import json


def export_cache(rt) -> int:
    rows = rt.db.rows("SELECT * FROM cache ORDER BY key")
    with gzip.open(rt.cfg.path("data", "cache_export.jsonl.gz"), "wt", encoding="utf-8") as f:
        f.writelines(json.dumps(r, ensure_ascii=False) + "\n" for r in rows)
    return len(rows)


def import_cache(rt) -> int:
    path, n = rt.cfg.root / "data/cache_export.jsonl.gz", 0
    if not path.exists():
        return 0
    with gzip.open(path, "rt", encoding="utf-8") as f, rt.db.connect() as c:
        for line in f:
            rt.db._insert(c, "cache", json.loads(line), "INSERT OR IGNORE")
            n += 1
    return n
