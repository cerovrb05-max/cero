"""Command line. Run `python -m cero --help`."""
from __future__ import annotations

import argparse
import sys

COMMANDS = {
    "serve": "start the website at http://localhost:8000",
    "prepare-data": "download the datasets, build splits, passages and data/to_label.csv",
    "build-index": "embed all passages (slow the first time, then cached)",
    "measure-local": "measure local energy per stage on this machine with CodeCarbon",
    "eval-retrieval": "BM25 / dense / hybrid results (no model needed)",
    "check-models": "test the models in config/models.yaml",
    "find-large": "try other free models for the large slot (changes nothing)",
    "labels": "progress and agreement of the hand labels",
    "plan": "show how many API calls a collection needs, and how long it takes",
    "collect": "run every model call the evaluation needs (resumable)",
    "train": "fit classifier A and the router on the fit split",
    "tune": "choose weights, thresholds and HyDE settings on the tune split",
    "freeze": "lock all settings before the test run",
    "evaluate": "all strategies on the test split, replayed from the cache",
    "sensitivity": "router weights and the 27 energy-scaling combinations",
    "hyde-retrieval": "does HyDE help retrieval on MS MARCO",
    "live-check": "compare real end-to-end runs with the replay",
    "export-cache": "save model responses to data/cache_export.jsonl.gz",
    "reproduce": "rebuild the full evaluation from cached outputs",
}


def main(argv=None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")  # Windows consoles
    p = argparse.ArgumentParser(prog="python -m cero", formatter_class=argparse.RawDescriptionHelpFormatter,
                                epilog="\n".join(f"  {k:16} {v}" for k, v in COMMANDS.items()))
    p.add_argument("command", choices=COMMANDS, metavar="command")
    p.add_argument("--split", choices=["dev", "fit", "tune", "test"], default="dev")
    p.add_argument("--dataset", choices=["hotpot", "msmarco"], help="build-index: only this one")
    p.add_argument("--limit", type=int, help="only the first N queries")
    p.add_argument("--n", type=int, default=20, help="queries in live-check")
    p.add_argument("--port", type=int, default=8000)
    p.add_argument("--no-judge", action="store_true", help="skip answer relevance")
    p.add_argument("--yes", action="store_true", help="start collecting without asking")
    a = p.parse_args(argv)

    from .cachefile import export_cache, import_cache
    from .evaluate import NotReady
    from .gateway import CacheMiss, NoModelConfigured
    from .models.base import ModelError
    from .runtime import Runtime
    try:
        return run(a, Runtime(), export_cache, import_cache)
    except (NotReady, CacheMiss, NoModelConfigured, ModelError, FileNotFoundError) as e:
        print(f"\nStopped: {e}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("\nStopped. Finished calls are saved; run the same command to continue.", file=sys.stderr)
        return 130


def run(a, rt, export_cache, import_cache) -> int:
    from . import data, evaluate as ev
    from .tracking import log_run
    cfg = rt.cfg

    def track(name, metrics, files):
        log_run(cfg, name, {"seed": cfg["seed"], "models": cfg.models_fingerprint() if cfg.tiers_ready else "none"}, metrics, files)

    if a.command == "serve":
        import uvicorn
        from .web.app import create_app
        uvicorn.run(create_app(rt), host="127.0.0.1", port=a.port, log_level="warning" if a.port == 0 else "info")
    elif a.command == "prepare-data":
        for k, v in data.prepare(cfg).items():
            print(f"{k}: {v}")
    elif a.command == "build-index":
        for ds in [a.dataset] if a.dataset else ("hotpot", "msmarco"):
            print(f"{ds}: {len(rt.retriever(ds).passages)} passages indexed")
    elif a.command == "measure-local":
        from .profiling import measure_local
        print("Close other programs first: this reads the whole machine's power.\n")
        rows = measure_local(rt)
        track("measure-local", {f"mWh {r['stage']}": r["wh_per_unit"] * 1000 for r in rows}, [])
    elif a.command == "eval-retrieval":
        from .retrieval_eval import evaluate_retrieval
        if a.split not in ("dev", "test"):
            raise ev.NotReady("Use --split dev or --split test.")
        if a.split == "test":
            ev.require_frozen(cfg)
        out = evaluate_retrieval(rt, a.split)
        flat = {f"{ds} {m} {k}": v["mean"] for ds, d in out["datasets"].items()
                for m, r in d["methods"].items() for k, v in r["metrics"].items()}
        track(f"retrieval-{a.split}", flat, [f"results/retrieval_{a.split}.json"])
    elif a.command == "check-models":
        from .checks import check_models
        return 1 if check_models(rt)["problems"] else 0
    elif a.command == "find-large":
        from .checks import find_large
        return 0 if any(f["ok"] for f in find_large(rt)) else 1
    elif a.command == "labels":
        r = data.read_labels(cfg)
        print(f"{r['done']} of {r['total']} questions labelled, {r.get('both', 0)} by two people.")
        if r.get("invalid"):
            print("Values to fix:", "; ".join(r["invalid"]))
        if r["complete"]:
            print("Agreement (Cohen's kappa):", {k: round(v, 3) for k, v in r["kappa"].items()})
            if cfg.tiers_ready:
                from .gateway import Gateway
                acc = ev.classifier_accuracy(rt, "dev", r["labels"], {}, Gateway(cfg, rt.db, "replay"))
                print("Classifier against hand labels:", acc)
        else:
            print("Accuracy against hand labels is not reported until all rows are done.")
    elif a.command in ("plan", "collect"):
        ev.require_models(cfg)
        if a.split == "test":
            ev.require_frozen(cfg)
        pl = ev.plan(rt, a.split, a.limit)
        print(f"{pl['queries']} queries, about {pl['calls']} new API calls, at least {pl['minutes']:.0f} minutes at "
              f"{cfg['requests']['per_minute']} requests per minute. Cached calls are not repeated.")
        if a.command == "collect":
            if pl["calls"] and not a.yes and input("Start? [y/N] ").strip().lower() != "y":
                return 0
            ev.collect(rt, a.split, a.limit)
    elif a.command == "train":
        ev.train(rt)
        print("Now run measure-local (it adds the classifier and router stages), then tune.")
    elif a.command == "tune":
        ev.tune(rt)
    elif a.command == "freeze":
        print("Frozen:", ev.freeze(cfg), "\nNow commit artifacts/ and config/ before any test run.")
    elif a.command == "evaluate":
        report(ev.evaluate_test(rt, judge=not a.no_judge), track)
    elif a.command == "sensitivity":
        ev.sensitivity(rt)
    elif a.command == "hyde-retrieval":
        out = ev.hyde_retrieval(rt, "test" if a.split == "test" else "dev")
        for name, m in out["methods"].items():
            print(f"{name:28} " + "  ".join(f"{k} {v['mean']:.3f}" for k, v in m["metrics"].items()))
    elif a.command == "live-check":
        ev.live_check(rt, a.n)
    elif a.command == "export-cache":
        print(f"{export_cache(rt)} responses saved to data/cache_export.jsonl.gz")
    elif a.command == "reproduce":
        from .retrieval_eval import evaluate_retrieval
        print(f"{import_cache(rt)} cached responses read from data/cache_export.jsonl.gz")
        evaluate_retrieval(rt, "dev")
        ev.require_models(cfg)
        ev.require_frozen(cfg)
        evaluate_retrieval(rt, "test")
        report(ev.evaluate_test(rt, judge=not a.no_judge), track)
        ev.sensitivity(rt)
    return 0


def report(out: dict, track) -> None:
    def show(v, unit=1.0, digits=3):
        return "n/a" if v is None else f"{v['mean'] * unit:.{digits}f}"
    print(f"\n{'strategy':22}{'F1':>8}{'EM':>8}{'API mWh (est.)':>16}{'local mWh':>12}{'escalated':>11}")
    for name, s in out["strategies"].items():
        print(f"{name:22}{show(s['f1']):>8}{show(s['em']):>8}{show(s['api_wh'], 1000):>16}{show(s['local_wh'], 1000, 4):>12}"
              f"{s['escalation_rate']:>11.0%}")
    ok = out["success"]
    print("\nSuccess test:", "undecided, " + ok["reason"] if not ok["decided"] else "PASSED" if ok["passed"] else "NOT PASSED", ok.get("checks", ""))
    flat = {f"{n} {k}": s[k]["mean"] for n, s in out["strategies"].items() for k in ("f1", "em", "api_wh", "local_wh") if s[k]}
    track("evaluation-test", flat, ["results/evaluation.json"])


if __name__ == "__main__":
    sys.exit(main())
