"""Retrieval comparison that needs no language model: BM25, dense, hybrid, and hybrid with the title filter."""
from __future__ import annotations

from . import data, metrics
from .db import now
from .energy import LocalProfile, machine_id
from .stats import bootstrap_mean, paired_difference

METHODS = {
    "BM25": {"mode": "bm25", "title_filter": False, "stages": ["bm25_search"]},
    "Dense": {"mode": "dense", "title_filter": False, "stages": ["embed_query", "dense_search"]},
    "Hybrid": {"mode": "hybrid", "title_filter": False, "stages": ["embed_query", "bm25_search", "dense_search"]},
    "Hybrid + title filter": {"mode": "hybrid", "title_filter": True,
                              "stages": ["embed_query", "bm25_search", "dense_search"]},
}


def score(dataset: str, q: dict, pids: list[str]) -> dict:
    rel = set(q["relevant"])
    if dataset == "hotpot":
        return {f"Fact recall@{k}": metrics.fact_recall_at(pids, q["facts"], k) for k in (2, 5, 10)} | {
            "Both paragraphs in top 5": float(rel <= set(pids[:5])), "MRR@10": metrics.mrr_at(pids, rel)}
    return {f"Recall@{k}": metrics.recall_at(pids, rel, k) for k in (5, 10, 50)} | {
        "MRR@10": metrics.mrr_at(pids, rel), "nDCG@10": metrics.ndcg_at(pids, rel)}


MAIN = {"hotpot": "Fact recall@5", "msmarco": "nDCG@10"}


def evaluate_retrieval(rt, split: str = "dev", log=print) -> dict:
    cfg, profile = rt.cfg, LocalProfile(rt.db)
    e = cfg["evaluation"]
    out = {"created_at": now(), "split": split, "top_k_for_answers": cfg["retrieval"]["top_k"], "datasets": {}}
    for ds in ("hotpot", "msmarco"):
        qs, r = data.queries(cfg, ds, split), rt.retriever(ds)
        vectors = rt.embedder.queries([q["query"] for q in qs])
        methods = {k: v for k, v in METHODS.items() if ds == "hotpot" or not v["title_filter"]}  # MS MARCO has no titles
        per = {}
        for name, m in methods.items():
            rows = []
            for q, v in zip(qs, vectors):
                res = r.search(q["query"], v, mode=m["mode"], k=50, title_filter=m["title_filter"])
                rows.append(score(ds, q, [h.pid for h in res.hits]))
            per[name] = rows
        main, result = MAIN[ds], {}
        for name, rows in per.items():
            wh, secs = profile.total(methods[name]["stages"])
            result[name] = {
                "metrics": {k: bootstrap_mean([x[k] for x in rows], e["bootstrap_samples"], cfg["seed"]) for k in rows[0]},
                "local_wh_per_query": wh, "seconds_per_query": secs}
            if name != "Hybrid":
                result[name]["vs_hybrid"] = paired_difference(
                    [x[main] for x in rows], [x[main] for x in per["Hybrid"]], e["bootstrap_samples"], cfg["seed"])
        out["datasets"][ds] = {"queries": len(qs), "passages": len(r.passages), "main_metric": main, "methods": result}
        log(f"\n{ds} {split}: {len(qs)} queries, {len(r.passages)} passages")
        for name, m in result.items():
            log(f"  {name:22} " + "  ".join(f"{k} {v['mean']:.3f}" for k, v in m["metrics"].items()))
    row = next(iter(profile.stages.values()), None)
    out["energy_label"] = profile.label()
    out["machine"] = {"id": machine_id(), "cpu": row["cpu_model"], "os": row["os"], "backend": row["cpu_backend"]} if row else None
    cfg.write_json(out, "results", f"retrieval_{split}.json")
    return out
