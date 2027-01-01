"""Part B: collect model responses once, tune on dev, freeze, then replay every strategy on the test split."""
from __future__ import annotations

import itertools
import subprocess
from dataclasses import asdict, replace

import numpy as np

from . import data, metrics, prompts
from .classifier import ClassifierA, classify_b, train_a
from .config import TIERS, digest
from .db import now
from .gateway import Gateway
from .linear import fit as fit_linear
from .pipeline import STRATEGIES, Params, load_artifact
from .router import Router, build_table, predictor_features, useful_tiers
from .stats import bootstrap_mean, paired_difference


class NotReady(Exception):
    pass


def require_models(cfg) -> None:
    if not cfg.tiers_ready:
        raise NotReady("No model configured. Fill the small, medium and large slots first (docs/adding_models.md).")


# ---------- collecting ----------
def _jobs(pipe, query: str):
    """Every call a strategy could need for one query. Contexts: none, plain hybrid search, HyDE search."""
    yield lambda: classify_b(pipe.gateway, query)[1]
    hyde = pipe.hyde_call(query)
    yield lambda: hyde
    for contexts in ([], pipe.search(query).hits, pipe.search_hyde(query, hyde.text).hits):
        for t in TIERS:
            yield lambda t=t, c=contexts: pipe.answer_call(t, query, c)


CALLS_PER_QUERY = 2 + 3 * len(TIERS)


def plan(rt, split: str, limit: int | None = None) -> dict:
    cfg = rt.cfg
    qs = data.queries(cfg, "hotpot", split)[:limit]
    known = {r["key"] for r in rt.db.rows("SELECT key FROM cache")}
    gw = Gateway(cfg, rt.db, "replay")
    small, tokens = cfg.slots["small"], prompts.CLASSIFY_TOKENS
    # The classification call is the first one per query, so it shows which queries are already started.
    new = [q for q in qs if gw.key(small, prompts.classify(q["query"]), gw._params(small, tokens)) not in known]
    calls = len(new) * CALLS_PER_QUERY
    return {"queries": len(qs), "calls": calls, "minutes": calls / cfg["requests"]["per_minute"]}


def announce(cfg, gw, tier: str, requests: list[tuple[list, int]], what: str, log) -> None:
    """Says how many new API calls a step is about to make, and how long that takes at the current rate limit."""
    new = sum(gw.cached(tier, messages, tokens) is None for messages, tokens in requests)
    if new:
        log(f"{what}: {new} new API calls, at least {new / cfg['requests']['per_minute']:.0f} minutes. Ctrl+C stops; it can resume.")


def collect(rt, split: str, limit: int | None = None, log=print) -> None:
    """Resumable: anything already cached is skipped, and a stop loses at most the call in progress."""
    require_models(rt.cfg)
    memo: dict = {}
    pipe = rt.pipeline("hotpot", "live", memo=memo, on_wait=lambda why, s: log(f"  {why}, waiting {s:.0f} s"))
    qs = data.queries(rt.cfg, "hotpot", split)[:limit]
    for i, q in enumerate(qs, 1):
        for job in _jobs(pipe, q["query"]):
            job()
        if i % 10 == 0 or i == len(qs):
            log(f"  {i}/{len(qs)} queries collected")


# ---------- dev records and labels from real runs ----------
def dev_records(rt, split: str, memo: dict) -> list[dict]:
    """What each tier did on each query with and without plain retrieved context."""
    cfg, pipe = rt.cfg, rt.pipeline("hotpot", "replay", memo=memo)
    out = []
    for q in data.queries(cfg, "hotpot", split):
        found = pipe.search(q["query"])
        for ctx in (False, True):
            for t in TIERS:
                c = pipe.answer_call(t, q["query"], found.hits if ctx else [])
                energy = c.energy["api_wh"] if c.energy else c.local_wh
                if energy is None:
                    raise NotReady(f"No energy figure for the {t} slot: add its parameter counts, or run measure-local.")
                out.append({"qid": q["qid"], "query": q["query"], "tier": t, "retrieved": ctx,
                            "f1": metrics.f1(c.text, q["answer"]), "energy": energy, "latency": c.latency_s,
                            "cost": c.ref_cost, "confidence": c.confidence,
                            "relevance": found.relevance, "top_score": found.hits[0].score})
    return out


def run_labels(records: list[dict], correct_f1: float) -> dict[str, dict]:
    """Complexity from the smallest tier that was right with context. Retrieval need from small without context."""
    by = {(r["qid"], r["tier"], r["retrieved"]): r["f1"] >= correct_f1 for r in records}
    level = {"small": 0.0, "medium": 0.5, "large": 1.0}
    return {qid: {"complexity": next((level[t] for t in TIERS if by[qid, t, True]), 1.0),
                  "retrieval": 0.0 if by[qid, "small", False] else 1.0}
            for qid in dict.fromkeys(r["qid"] for r in records)}


def headroom(records: list[dict]) -> dict:
    """The most routing could save: per query, the cheapest tier at least as good as large (plain retrieval)."""
    rows: dict = {}
    for r in records:
        if r["retrieved"]:
            rows.setdefault(r["qid"], {})[r["tier"]] = r
    large = float(np.mean([q["large"]["energy"] for q in rows.values()]))
    oracle = float(np.mean([min(r["energy"] for r in q.values() if r["f1"] >= q["large"]["f1"]) for q in rows.values()]))
    return {"large_only_wh": large, "oracle_wh": oracle, "max_saving_wh": large - oracle,
            "max_saving_share": (large - oracle) / large}


# ---------- training and tuning ----------
NEVER = (1.01, -1.0)  # HyDE limits that no query can reach


def _save(cfg, name: str, body: dict) -> None:
    cfg.write_json({"models": cfg.models_fingerprint(), "created_at": now(), **body}, "artifacts", name)


def _fit_router(cfg, pipe, rec: list[dict], complexity: dict) -> dict:
    """Averages per tier and complexity bucket, plus one predictor per tier, for one classifier's ratings."""
    rec = [{**r, "complexity": complexity[r["qid"]]} for r in rec]
    router = build_table(rec, cfg["classifier"]["bucket_edges"])
    router["predictors"] = {}
    for t in TIERS:
        rows = [r for r in rec if r["tier"] == t]
        feats = np.stack([predictor_features(pipe.embed(r["query"]), r["complexity"], *(
            (r["relevance"], r["top_score"]) if r["retrieved"] else (None, None))) for r in rows])
        router["predictors"][t] = fit_linear(feats, [float(r["f1"] >= cfg["answer"]["correct_f1"]) for r in rows],
                                             cfg["seed"], c=0.01)
    return router


def train(rt, log=print) -> dict:
    """Fits classifier A, the router table and the per-query predictors on the 'fit' split only."""
    cfg, memo = rt.cfg, {}
    require_models(cfg)
    rec = dev_records(rt, "fit", memo)
    labels = run_labels(rec, cfg["answer"]["correct_f1"])
    qs = data.queries(cfg, "hotpot", "fit")
    pipe = rt.pipeline("hotpot", "replay", memo=memo)
    x = np.stack([pipe.embed(q["query"]) for q in qs])
    a = train_a(x, [labels[q["qid"]]["complexity"] for q in qs], [labels[q["qid"]]["retrieval"] for q in qs], cfg["seed"])
    _save(cfg, "classifier_a.json", a)
    clf, gw = ClassifierA(a), pipe.gateway
    f1 = {t: [r["f1"] for r in rec if r["tier"] == t and r["retrieved"]] for t in TIERS}
    tiers = useful_tiers(f1, cfg["evaluation"]["bootstrap_samples"], cfg["seed"])
    ratings = {"a": {q["qid"]: clf(pipe.embed(q["query"])).complexity for q in qs},
               "b": {q["qid"]: classify_b(gw, q["query"])[0].complexity for q in qs}}
    _save(cfg, "router.json", {"by_classifier": {k: {**_fit_router(cfg, pipe, rec, v), "tiers": tiers}
                                                 for k, v in ratings.items()}})
    log("F1 with search: " + ", ".join(f"{t} {np.mean(f1[t]):.3f}" for t in TIERS))
    for t in TIERS:
        if t not in tiers:
            log(f"CERO will not use {t}: it answers worse than a cheaper model. It stays in the comparison.")
    room = headroom(rec)
    log(f"Headroom on dev: always picking the best tier saves at most {room['max_saving_wh'] * 1000:.4f} mWh per query "
        f"({room['max_saving_share']:.0%} of large only).")
    cfg.write_json({"created_at": now(), **room}, "results", "headroom.json")
    return room


def replay(rt, strategy: str, split: str, params: Params, memo: dict, gateway, log_rows: bool = False,
           limit: int | None = None) -> list[dict]:
    pipe = rt.pipeline("hotpot", "replay", params=params, memo=memo, gateway=gateway)
    s = STRATEGIES[strategy]
    return [pipe.run(q["query"], s, gold=q["answer"], qid=q["qid"], source=f"evaluation:{split}", log=log_rows).row
            for q in data.queries(rt.cfg, "hotpot", split)[:limit]]


def _energy(row: dict) -> float:
    """Only used to compare settings while tuning. Reports always keep the two kinds apart."""
    if row["local_wh"] is None:
        raise NotReady("Local energy has not been measured on this machine. Run: python -m cero measure-local")
    return row["local_wh"] + (row["api_wh"] or 0.0)


def tune(rt, log=print) -> dict:
    """Picks every threshold and weight on the 'tune' split: least energy among the settings that pass the same F1 rule
    as the final success test, which uses the pessimistic end of the interval and not just the average."""
    cfg, memo = rt.cfg, {}
    require_models(cfg)
    if not (load_artifact(cfg, "classifier_a.json") and load_artifact(cfg, "router.json")):
        raise NotReady("Run `python -m cero train` first.")
    if (cfg.root / "artifacts/frozen.json").exists():
        raise NotReady("Settings are frozen (artifacts/frozen.json). Tuning again after freezing would break the test.")
    gw, base, t = Gateway(cfg, rt.db, "replay"), Params.load(cfg), cfg["tuning"]
    large_rows = replay(rt, "large_only", "tune", base, memo, gw)
    large_f1, large_wh = [r["f1"] for r in large_rows], float(np.mean([_energy(r) for r in large_rows]))
    margin, samples = cfg["evaluation"]["f1_margin"], cfg["evaluation"]["bootstrap_samples"]
    tiers = load_artifact(cfg, "router.json")["by_classifier"]["a"]["tiers"]
    rec = dev_records(rt, "tune", memo)
    conf = {tier: [r["confidence"] for r in rec if r["tier"] == tier and r["retrieved"]] for tier in ("small", "medium")}
    # If training left medium out, its cut-off is never used, so one value is enough.
    quantiles = {"small": t["confidence_quantiles"], "medium": t["medium_quantiles"] if "medium" in tiers else [0.0]}
    grids = {tier: [float(np.quantile(v, q)) for q in quantiles[tier]] for tier, v in conf.items()}

    def score(p: Params) -> dict:
        rows = replay(rt, "cero", "tune", p, memo, gw)
        d = paired_difference([r["f1"] for r in rows], large_f1, samples, cfg["seed"])
        return {"f1": float(np.mean([r["f1"] for r in rows])), "change": d["mean"], "worst_change": d["lo"],
                "wh": float(np.mean([_energy(r) for r in rows])), "params": p}

    def best(results: list[dict]) -> dict:
        ok = [r for r in results if r["worst_change"] >= -margin]
        return min(ok, key=lambda r: (r["wh"], -r["f1"])) if ok else max(results, key=lambda r: (r["worst_change"], -r["wh"]))

    # Stage 1, without HyDE: weights, minimum quality and confidence, for each classifier, router version and search rule.
    base, stage1 = replace(base, hyde_min_complexity=NEVER[0], hyde_min_relevance=NEVER[1]), {}
    for kind, pred, always in itertools.product(("a", "b"), (False, True), (False, True)):
        name = f"classifier {kind}, {'predictor' if pred else 'table'}, {'always search' if always else 'may skip search'}"
        r = stage1[name] = best([score(replace(
            base, classifier=kind, use_predictor=pred, always_search=always, weights=w, min_quality=m,
            confidence={"small": cs, "medium": cm}))
            for w, m, cs, cm in itertools.product(t["weight_grid"], t["min_quality_grid"], grids["small"], grids["medium"])])
        log(f"  {name}: F1 {r['f1']:.3f}, worst case {r['worst_change']:+.3f} against large, {r['wh'] * 1000:.4f} mWh")
    top = best(list(stage1.values()))
    # Stage 2: does HyDE help on top? "Never" is already in, from stage 1.
    rel = [r["relevance"] for r in rec]
    options = [(c, float(np.quantile(rel, q))) for c in (0.5, 0.67, 0.85) for q in (0.0, 0.1, 0.25)]
    top = best([top] + [score(replace(top["params"], hyde_min_complexity=c, hyde_min_relevance=s)) for c, s in options])

    p = asdict(top["params"])
    p.pop("energy_scale")
    labels = run_labels(rec, cfg["answer"]["correct_f1"])
    acc = classifier_accuracy(rt, "tune", labels, memo, gw)
    separation = {tier: auc([r["confidence"] for r in rec if r["tier"] == tier and r["retrieved"]],
                            [r["f1"] >= cfg["answer"]["correct_f1"] for r in rec if r["tier"] == tier and r["retrieved"]])
                  for tier in TIERS}
    saving = 1 - top["wh"] / large_wh
    report = {"large_only_f1": float(np.mean(large_f1)), "large_only_wh": large_wh, "met_margin": top["worst_change"] >= -margin,
              **{k: top[k] for k in ("f1", "change", "worst_change", "wh")}, "saving_share": saving, "tiers": tiers,
              "options": {n: {k: r[k] for k in ("f1", "change", "worst_change", "wh")} for n, r in stage1.items()},
              "classifier_accuracy_on_run_labels": acc, "confidence_auc": separation}
    _save(cfg, "tuned.json", {"params": p, "report": report})
    log(f"Chosen: classifier {p['classifier'].upper()}, {'always search' if p['always_search'] else 'may skip search'}, "
        f"models {' and '.join(tiers)}, HyDE {'never' if p['hyde_min_complexity'] > 1 else 'sometimes'}.")
    log(f"F1 {top['f1']:.3f} (large only {np.mean(large_f1):.3f}, worst case {top['worst_change']:+.3f}, limit {-margin:+.3f}). "
        f"Energy {top['wh'] * 1000:.2f} mWh per question (large only {large_wh * 1000:.2f}): {saving:.0%} saved on dev.")
    if not report["met_margin"]:
        log("WARNING: no setting met the quality limit. This is the closest one.")
    return report


def auc(scores: list[float], good: list[bool]) -> float | None:
    """Chance that a right answer has higher confidence than a wrong one. 0.5 means confidence tells us nothing."""
    pos, neg = [s for s, g in zip(scores, good) if g], [s for s, g in zip(scores, good) if not g]
    if not pos or not neg:
        return None
    return float(np.mean([(p > n) + 0.5 * (p == n) for p in pos for n in neg]))


def classifier_accuracy(rt, split: str, labels: dict, memo: dict, gw) -> dict:
    """Balanced accuracy for retrieval need and mean absolute error for complexity."""
    pipe, qs = rt.pipeline("hotpot", "replay", memo=memo, gateway=gw), data.queries(rt.cfg, "hotpot", split)
    qs = [q for q in qs if q["qid"] in labels]
    got = {"a": [pipe.classifier_a(pipe.embed(q["query"])) for q in qs], "b": [classify_b(gw, q["query"])[0] for q in qs]}
    out = {}
    for kind, preds in got.items():
        truth = [labels[q["qid"]] for q in qs]
        parts = [np.mean([(p.retrieval_dependence >= 0.5) == bool(k) for p, y in zip(preds, truth) if y["retrieval"] == k])
                 for k in (0.0, 1.0) if any(y["retrieval"] == k for y in truth)]
        out[kind] = {"retrieval_balanced_accuracy": float(np.mean(parts)), "n": len(qs),
                     "complexity_mean_abs_error": float(np.mean([abs(p.complexity - y["complexity"])
                                                                 for p, y in zip(preds, truth)]))}
    return out


# ---------- freezing ----------
def frozen_state(cfg) -> dict:
    s = cfg.settings
    return {"models": cfg.models_fingerprint(), "router": digest(cfg.read_json("artifacts", "router.json")),
            "classifier_a": digest(cfg.read_json("artifacts", "classifier_a.json")),
            "tuned": digest(cfg.read_json("artifacts", "tuned.json")),
            "settings": digest({k: s[k] for k in ("seed", "data", "retrieval", "hyde", "classifier", "static_routing",
                                                  "router", "confidence", "answer", "evaluation", "energy")})}


def freeze(cfg) -> dict:
    if not load_artifact(cfg, "tuned.json"):
        raise NotReady("Nothing to freeze yet. Run `python -m cero tune` first.")
    if (cfg.root / "artifacts/frozen.json").exists():
        raise NotReady("Already frozen.")
    state = {**frozen_state(cfg), "created_at": now()}
    cfg.write_json(state, "artifacts", "frozen.json")
    return state


def require_frozen(cfg) -> None:
    saved = cfg.read_json("artifacts", "frozen.json")
    if not saved:
        raise NotReady("Test data stays locked until settings are frozen and committed: python -m cero freeze, then git commit.")
    if {k: saved[k] for k in frozen_state(cfg)} != frozen_state(cfg):
        raise NotReady("Settings, models or trained files changed after freezing, so test results would not be valid.")
    git = subprocess.run(["git", "status", "--porcelain", "--", "artifacts", "config"], cwd=cfg.root, capture_output=True, text=True)
    if git.returncode == 0 and git.stdout.strip():
        raise NotReady("Commit artifacts/ and config/ before the test run, so the frozen settings are on record.")


# ---------- judge ----------
def judge_answers(rt, rows: list[dict], log=print) -> dict:
    """Answer relevance 1-5 per distinct (question, answer). Its energy is evaluation overhead, kept separate."""
    cfg, slot = rt.cfg, rt.cfg.judge_slot()
    gw = Gateway(cfg, rt.db, "live", on_wait=lambda why, s: log(f"  judge {why}, waiting {s:.0f} s"))
    scores, unreadable = {}, 0
    calls = []
    keys = list(dict.fromkeys((r["query"], r["answer"]) for r in rows))
    announce(cfg, gw, slot.name, [(prompts.judge(*k), prompts.JUDGE_TOKENS) for k in keys], "Judging answer relevance", log)
    for key in keys:
        call = gw.call(slot.name, prompts.judge(*key), "judge", prompts.JUDGE_TOKENS)
        calls.append(call)
        digit = next((ch for ch in call.text if ch in "12345"), None)
        unreadable += digit is None
        scores[key] = int(digit) if digit else None
    for r in rows:
        r["relevance"] = scores[r["query"], r["answer"]]
    whs = [c.energy["api_wh"] for c in calls if c.energy]
    return {"model": slot.model_id, "judge_is_large_model": cfg.judge_is_large, "calls": len(calls),
            "unreadable": unreadable, "api_wh": sum(whs) if len(whs) == len(calls) else None}


# ---------- final evaluation ----------
def _mean(rows, key):
    v = [r[key] for r in rows]
    return None if any(x is None for x in v) else float(np.mean(v))


def summarise(cfg, rows: list[dict], large: list[dict]) -> dict:
    n_boot, seed = cfg["evaluation"]["bootstrap_samples"], cfg["seed"]

    def ci(key):
        v = [r[key] for r in rows]
        return None if any(x is None for x in v) else bootstrap_mean(v, n_boot, seed)

    def vs(key):
        a, b = [r[key] for r in rows], [r[key] for r in large]
        return None if any(x is None for x in a + b) else paired_difference(a, b, n_boot, seed)

    lat = [r["latency_s"] for r in rows]
    judged = [r["relevance"] for r in rows if r["relevance"] is not None]
    carbon = lambda rs: None if any(r["local_gco2"] is None or r["api_gco2"] is None for r in rs) else (  # noqa: E731
        float(np.mean([r["local_gco2"] + r["api_gco2"] for r in rs])))
    mine, theirs = carbon(rows), carbon(large)
    return {
        "n": len(rows), "f1": ci("f1"), "em": ci("em"), "api_wh": ci("api_wh"), "local_wh": ci("local_wh"),
        "api_wh_min": _mean(rows, "api_wh_min"), "api_wh_max": _mean(rows, "api_wh_max"),
        "relevance": bootstrap_mean(judged, n_boot, seed) if judged else None,
        "latency_mean_s": float(np.mean(lat)), "latency_p95_s": float(np.percentile(lat, 95)),
        "ref_cost": _mean(rows, "ref_cost"), "actual_cost_total": float(sum(r["actual_cost"] for r in rows)),
        "local_gco2": _mean(rows, "local_gco2"), "api_gco2": _mean(rows, "api_gco2"), "gco2": mine,
        "gco2_total": None if mine is None else mine * len(rows), "api_embodied_gco2": _mean(rows, "api_embodied_gco2"),
        "gco2_saved_vs_large": None if None in (mine, theirs) else theirs - mine,
        "escalation_rate": float(np.mean([r["escalations"] > 0 for r in rows])),
        "retrieval_rate": _mean(rows, "retrieved"), "hyde_rate": _mean(rows, "hyde"),
        "tier_share": {t: float(np.mean([r["tier_final"] == t for r in rows])) for t in TIERS},
        "vs_large": {k: vs(k) for k in ("f1", "api_wh", "local_wh", "latency_s")}}


def success_test(summary: dict, margin: float) -> dict:
    """Fixed before the test run. The energy conditions use the mean; the F1 condition uses the pessimistic end."""
    d = summary["vs_large"]
    if d["api_wh"] is None or d["local_wh"] is None:
        return {"decided": False, "reason": "An energy figure is missing."}
    saving, extra = -d["api_wh"]["mean"], d["local_wh"]["mean"]
    checks = {"api_energy_lower": saving > 0, "saving_beats_extra_local_energy": saving > extra,
              "f1_within_margin": d["f1"]["lo"] >= -margin}
    return {"decided": True, "passed": all(checks.values()), "checks": checks, "api_saving_wh": saving,
            "extra_local_wh": extra, "f1_worst_case_change": d["f1"]["lo"], "margin": margin,
            "saving_is_statistically_real": d["api_wh"]["hi"] < 0}


def evaluate_test(rt, log=print, judge: bool = True) -> dict:
    cfg = rt.cfg
    require_models(cfg)
    require_frozen(cfg)
    memo, gw, params = {}, Gateway(cfg, rt.db, "replay"), Params.load(cfg)
    runs = {name: replay(rt, name, "test", params, memo, gw) for name in STRATEGIES}
    judge_info = judge_answers(rt, [r for rows in runs.values() for r in rows], log) if judge else None
    with rt.db.connect() as c:  # a rerun replaces the old evaluation rows instead of doubling them
        c.execute("DELETE FROM model_calls WHERE query_id IN (SELECT id FROM queries WHERE source = 'evaluation:test')")
        c.execute("DELETE FROM queries WHERE source = 'evaluation:test'")
    for rows in runs.values():
        for r in rows:
            totals = next(t for t in r["trace"] if t["step"] == "totals")
            rt.db.log_query(r, totals["calls"])
    out = {"created_at": now(), "split": "test", "queries": len(runs["cero"]),
           "models": {t: cfg.slots[t].model_id for t in TIERS}, "local_label": runs["cero"][0]["local_label"],
           "strategies": {n: summarise(cfg, rows, runs["large_only"]) for n, rows in runs.items()}, "judge": judge_info}
    out["success"] = success_test(out["strategies"]["cero"], cfg["evaluation"]["f1_margin"])
    cfg.write_json(out, "results", "evaluation.json")
    return out


def sensitivity(rt, log=print) -> dict:
    """Replay only. Router weights as a quality-energy trade-off, then 27 combinations of energy scaling."""
    cfg = rt.cfg
    require_models(cfg)
    require_frozen(cfg)
    memo, gw, base = {}, Gateway(cfg, rt.db, "replay"), Params.load(cfg)

    def run(strategy, p):
        return replay(rt, strategy, "test", p, memo, gw)

    def compare(p):
        return summarise(cfg, run("cero", p), run("large_only", p))

    weights = []
    for w in [base.weights] + [x for x in cfg["tuning"]["weight_grid"] if x != base.weights]:
        s = compare(replace(base, weights=w))
        weights.append({"weights": w, "chosen": w == base.weights, "f1": s["f1"], "api_wh": s["api_wh"],
                        "local_wh": s["local_wh"], "tier_share": s["tier_share"]})
    scales = []
    for combo in itertools.product(cfg["evaluation"]["energy_scales"], repeat=3):
        s = compare(replace(base, energy_scale=dict(zip(TIERS, combo))))
        test = success_test(s, cfg["evaluation"]["f1_margin"])
        scales.append({**dict(zip(TIERS, combo)), "f1": s["f1"]["mean"], "saving_share": (
            -s["vs_large"]["api_wh"]["mean"] / (s["api_wh"]["mean"] - s["vs_large"]["api_wh"]["mean"])), **test})
    out = {"created_at": now(), "weights": weights, "energy_scales": scales, "margin": cfg["evaluation"]["f1_margin"],
           "holds_in": sum(bool(s.get("passed")) for s in scales), "of": len(scales)}
    cfg.write_json(out, "results", "sensitivity.json")
    log(f"The conclusion 'CERO succeeds' holds in {out['holds_in']} of {out['of']} energy settings.")
    return out


def hyde_retrieval(rt, split: str = "test", log=print) -> dict:
    """Does HyDE help retrieval on MS MARCO? Hybrid, hybrid with conditional HyDE, hybrid with HyDE always on."""
    from .retrieval_eval import score
    cfg = rt.cfg
    if not cfg.slots["small"].filled:
        raise NotReady("No model configured for the small slot, and HyDE needs it.")
    if split == "test":
        require_frozen(cfg)
    pipe = rt.pipeline("msmarco", "live", memo={}, on_wait=lambda why, s: log(f"  {why}, waiting {s:.0f} s"))
    per = {"Hybrid": [], "Hybrid + conditional HyDE": [], "Hybrid + HyDE always": []}
    extra = {k: [] for k in per}
    qs = data.queries(cfg, "msmarco", split)
    announce(cfg, pipe.gateway, "small", [(prompts.hyde(q["query"]), prompts.HYDE_TOKENS) for q in qs], "HyDE passages", log)
    for q in qs:
        text, vec = q["query"], pipe.embed(q["query"])
        plain = pipe.retriever.search(text, vec, k=50)
        call = pipe.hyde_call(text)
        hyde = pipe.retriever.search(text, pipe.retriever.hyde_vector(vec, call.text), k=50)
        cls = pipe.classifier_a(vec) if pipe.classifier_a else None
        wanted = pipe.hyde_reason(text, cls.complexity if cls else None, plain.relevance) is not None
        wh = call.energy["api_wh"] if call.energy else 0.0
        for name, res, used in (("Hybrid", plain, False), ("Hybrid + HyDE always", hyde, True),
                                ("Hybrid + conditional HyDE", hyde if wanted else plain, wanted)):
            per[name].append(score("msmarco", q, [h.pid for h in res.hits]))
            extra[name].append(wh if used else 0.0)
    n, seed = cfg["evaluation"]["bootstrap_samples"], cfg["seed"]
    out = {"created_at": now(), "split": split, "methods": {name: {
        "metrics": {k: bootstrap_mean([x[k] for x in rows], n, seed) for k in rows[0]},
        "hyde_api_wh": float(np.mean(extra[name])), "hyde_share": float(np.mean([e > 0 for e in extra[name]])),
        "vs_hybrid": paired_difference([x["nDCG@10"] for x in rows], [x["nDCG@10"] for x in per["Hybrid"]], n, seed)}
        for name, rows in per.items()}}
    cfg.write_json(out, "results", f"hyde_{split}.json")
    return out


def live_check(rt, n: int = 20, log=print) -> dict:
    """Runs CERO for real on a few test queries and compares with the replay."""
    cfg = rt.cfg
    require_models(cfg)
    require_frozen(cfg)
    params, memo = Params.load(cfg), {}
    old = replay(rt, "cero", "test", params, memo, Gateway(cfg, rt.db, "replay"), limit=n)
    pipe, rows = rt.pipeline("hotpot", "fresh", params=params), []
    for q, r in zip(data.queries(cfg, "hotpot", "test")[:n], old):
        new = pipe.run(q["query"], STRATEGIES["cero"], gold=q["answer"], qid=q["qid"], source="live check").row
        rows.append({"qid": q["qid"], "same_answer": metrics.normalize(new["answer"]) == metrics.normalize(r["answer"]),
                     "same_path": (new["tier_first"], new["tier_final"], new["retrieved"], new["hyde"]) == (
                         r["tier_first"], r["tier_final"], r["retrieved"], r["hyde"]),
                     "f1_live": new["f1"], "f1_replay": r["f1"]})
    out = {"created_at": now(), "n": len(rows), "same_answer": sum(r["same_answer"] for r in rows),
           "same_path": sum(r["same_path"] for r in rows), "rows": rows}
    cfg.write_json(out, "results", "live_check.json")
    log(f"Live check: {out['same_path']}/{n} took the same path, {out['same_answer']}/{n} gave the same answer.")
    return out
