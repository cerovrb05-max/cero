"""Local energy per pipeline stage, measured in long batches with no API waits in between."""
from __future__ import annotations

import itertools

from . import data, prompts
from .classifier import ClassifierA
from .energy import measure_stage
from .gateway import Gateway
from .linear import Linear
from .pipeline import load_artifact
from .router import predictor_features


def measure_local(rt, log=print) -> list[dict]:
    cfg, db = rt.cfg, rt.db
    texts = [q["query"] for q in data.queries(cfg, "hotpot", "dev")]
    r = rt.retriever("hotpot")
    vectors = rt.embedder.queries(texts)
    feed = itertools.cycle(range(len(texts)))
    top = cfg["retrieval"]

    def one(fn):  # one query per call, as in the live pipeline
        def run():
            fn(next(feed))
            return 1
        return run

    stages = {
        "embed_query": one(lambda i: rt.embedder.queries([texts[i]])),
        "embed_passage": one(lambda i: rt.embedder.passages([r.texts[i % len(r.texts)]])),
        "bm25_search": one(lambda i: r.bm25_ids(texts[i], top["bm25_top"])),
        "dense_search": one(lambda i: r.dense_ids(vectors[i], top["dense_top"])),
    }
    a, routing = load_artifact(cfg, "classifier_a.json"), load_artifact(cfg, "router.json")
    if a:
        clf = ClassifierA(a)
        stages["classifier_a"] = one(lambda i: clf(vectors[i]))
    if routing and routing.get("by_classifier"):
        preds = [Linear(d) for d in routing["by_classifier"]["a"]["predictors"].values()]
        stages["router_predictor"] = one(
            lambda i: [p.expected(predictor_features(vectors[i], 0.5, 0.7, 0.02)) for p in preds])
    out = []
    for name, fn in stages.items():
        row = measure_stage(cfg, db, name, fn)
        log(f"{name:17} {row['wh_per_unit'] * 1000:9.5f} mWh  {row['s_per_unit'] * 1000:8.2f} ms  per query over "
            f"{row['count']} runs, CPU {row['cpu_label']} [{row['cpu_backend']}]"
            + (f", graphics card {row['gpu_wh'] / total:.0%} of it" if (total := row["wh_per_unit"] * row["count"]) and row["gpu_wh"] else ""))
        out.append(row)

    # Models on this machine: energy per output token, from fresh calls to a sample of dev questions.
    for slot in cfg.slots.values():
        if slot.filled and slot.runs_on == "local":
            gw = Gateway(cfg, db, "fresh")

            def generate(slot=slot, gw=gw):
                q = texts[next(feed)]
                hits = r.search(q, rt.embed_one(q)).hits
                return gw.call(slot.name, prompts.answer(q, hits), "profile", cfg["answer"]["max_tokens"]).output_tokens
            row = measure_stage(cfg, db, f"model:{slot.name}:{slot.model_id}", generate, unit="output token")
            log(f"{slot.name} model: {row['wh_per_unit'] * 1000:.5f} mWh per output token")
            out.append(row)
    return out
