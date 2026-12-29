"""Downloads HotpotQA and MS MARCO, builds seeded dev/test splits and laptop-sized passage collections.

Saved in the repo: data/splits/*.json (query ids and dataset revision) and data/to_label.csv.
Not saved in the repo: the datasets themselves (data/processed), rebuilt by `python -m cero prepare-data`.
"""
from __future__ import annotations

import csv
import json
import random
from collections import defaultdict

from .config import Config, digest

HOTPOT = {"repo": "hotpotqa/hotpot_qa",
          "train": ["distractor/train-00000-of-00002.parquet", "distractor/train-00001-of-00002.parquet"],
          "test": ["distractor/validation-00000-of-00001.parquet"]}
MSMARCO = {"repo": "microsoft/ms_marco",
           "train": ["v2.1/train-00000-of-00007.parquet"],
           "test": ["v2.1/validation-00000-of-00001.parquet"]}


# ---------- small helpers ----------
def write_jsonl(cfg: Config, rows, name: str) -> None:
    with cfg.path("data", "processed", name).open("w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")


def read_jsonl(cfg: Config, name: str) -> list[dict]:
    p = cfg.root / "data/processed" / name
    if not p.exists():
        raise FileNotFoundError(f"{name} is missing. Run: python -m cero prepare-data")
    with p.open(encoding="utf-8") as f:
        return [json.loads(line) for line in f]


def passages(cfg: Config, dataset: str) -> list[dict]:
    return read_jsonl(cfg, f"{dataset}_passages.jsonl")


def queries(cfg: Config, dataset: str, split: str | None = None) -> list[dict]:
    """split: fit, tune, dev (= fit + tune) or test."""
    rows = read_jsonl(cfg, f"{dataset}_queries.jsonl")
    if split == "dev":
        return [r for r in rows if r["split"] != "test"]
    return [r for r in rows if split is None or r["split"] == split]


def _fetch(cfg: Config, repo: str, files: list[str], revision: str) -> list[str]:
    from huggingface_hub import hf_hub_download
    folder = cfg.path("data", "raw", repo.split("/")[1], "x").parent
    return [hf_hub_download(repo, f, repo_type="dataset", revision=revision, local_dir=folder) for f in files]


def _revision(cfg: Config, name: str, repo: str) -> str:
    """The dataset version recorded in the repo, or the current one on the very first run."""
    saved = cfg.read_json("data", "splits", f"{name}.json")
    if saved:
        return saved["revision"]
    from huggingface_hub import HfApi
    return HfApi().dataset_info(repo).sha


def _read(paths: list[str], columns: list[str]) -> list[dict]:
    import pyarrow.parquet as pq
    out = []
    for p in paths:
        out += pq.read_table(p, columns=columns).to_pylist()
    return out


def stratified(rows: list[dict], n: int, key, rng: random.Random) -> list[dict]:
    """n rows spread as evenly as possible over key(row), in a seeded order."""
    groups = defaultdict(list)
    for r in sorted(rows, key=lambda r: r["qid"]):
        groups[key(r)].append(r)
    for g in groups.values():
        rng.shuffle(g)
    out = []
    while len(out) < n and any(groups.values()):
        for k in sorted(groups):
            if groups[k] and len(out) < n:
                out.append(groups[k].pop())
    if len(out) < n:
        raise ValueError(f"asked for {n} rows but only {len(out)} are available")
    return out


# ---------- HotpotQA ----------
def build_hotpot(cfg: Config, train: list[dict], test: list[dict], revision: str) -> dict:
    """train/test rows need: id, question, answer, type, level, supporting_facts, context."""
    d, rng = cfg["data"], random.Random(cfg["seed"])
    strata = lambda r: (r["level"], r["type"])  # noqa: E731
    for rows in (train, test):
        for r in rows:
            r["qid"] = r["id"]
    n_tune = d["hotpot_dev"] // 2
    tune = stratified([r for r in train if r["level"] in d["hotpot_tune_levels"]], n_tune, strata, rng)
    used = {r["qid"] for r in tune}
    fit = stratified([r for r in train if r["qid"] not in used], d["hotpot_dev"] - n_tune, strata, rng)
    held_out = rng.sample(sorted(test, key=lambda r: r["qid"]), d["hotpot_test"])

    corpus, qs = {}, []
    for split, rows in (("fit", fit), ("tune", tune), ("test", held_out)):
        for r in rows:
            by_title = {}
            for title, sents in zip(r["context"]["title"], r["context"]["sentences"]):
                text = "".join(sents).strip()
                pid = "hp-" + digest([title, text])
                corpus[pid] = {"pid": pid, "title": title, "text": text}
                by_title[title] = pid
            facts = [by_title[t] for t in r["supporting_facts"]["title"] if t in by_title]
            qs.append({"qid": r["qid"], "split": split, "query": r["question"], "answer": r["answer"],
                       "type": r["type"], "level": r["level"], "facts": facts, "relevant": sorted(set(facts))})
    write_jsonl(cfg, sorted(corpus.values(), key=lambda p: p["pid"]), "hotpot_passages.jsonl")
    write_jsonl(cfg, qs, "hotpot_queries.jsonl")
    return _save_split(cfg, "hotpot", HOTPOT["repo"], revision, qs, len(corpus))


# ---------- MS MARCO ----------
def build_msmarco(cfg: Config, train: list[dict], test: list[dict], revision: str) -> dict:
    """Rows need: query_id, query, passages{passage_text, is_selected}. Relevant = marked is_selected by a judge."""
    d, rng = cfg["data"], random.Random(cfg["seed"])
    corpus: dict[str, dict] = {}

    def add(text: str) -> str:
        pid = "mm-" + digest(text.strip())
        corpus.setdefault(pid, {"pid": pid, "title": "", "text": text.strip()})
        return pid

    ordered = {}
    for name, rows in (("train", train), ("test", test)):
        rows = sorted(rows, key=lambda r: r["query_id"])
        rng.shuffle(rows)
        ordered[name] = rows
    qs, used = [], set()
    for name, split, n in (("train", "dev", d["msmarco_dev"]), ("test", "test", d["msmarco_test"])):
        labelled = (r for r in ordered[name] if sum(r["passages"]["is_selected"]) > 0)
        for r, _ in zip(labelled, range(n)):
            used.add((name, r["query_id"]))
            pids = [add(t) for t in r["passages"]["passage_text"]]
            relevant = sorted({p for p, s in zip(pids, r["passages"]["is_selected"]) if s})
            qs.append({"qid": str(r["query_id"]), "split": split, "query": r["query"].strip(), "relevant": relevant})
    # Fill up with other queries' passages, taken equally from both official splits.
    pools = [iter([r for r in ordered[n] if (n, r["query_id"]) not in used]) for n in ("train", "test")]
    while len(corpus) < d["msmarco_corpus_size"] and pools:
        for it in list(pools):
            r = next(it, None)
            if r is None:
                pools.remove(it)
                continue
            for t in r["passages"]["passage_text"]:
                if len(corpus) < d["msmarco_corpus_size"]:
                    add(t)
    write_jsonl(cfg, sorted(corpus.values(), key=lambda p: p["pid"]), "msmarco_passages.jsonl")
    write_jsonl(cfg, qs, "msmarco_queries.jsonl")
    return _save_split(cfg, "msmarco", MSMARCO["repo"], revision, qs, len(corpus))


def _save_split(cfg: Config, name: str, repo: str, revision: str, qs: list[dict], n_passages: int) -> dict:
    ids = defaultdict(list)
    for q in qs:
        ids[q["split"]].append(q["qid"])
    split = {"dataset": repo, "revision": revision, "seed": cfg["seed"], "passages": n_passages, "ids": dict(ids)}
    saved = cfg.read_json("data", "splits", f"{name}.json")
    if saved and saved != split:
        raise RuntimeError(f"data/splits/{name}.json does not match the rebuilt data. Settings or dataset changed. "
                           "Delete that file only if you mean to start all results again.")
    cfg.write_json(split, "data", "splits", f"{name}.json")
    return {"queries": {k: len(v) for k, v in ids.items()}, "passages": n_passages}


# ---------- hand labels ----------
LABEL_COLUMNS = ["row", "qid", "question", "labelled_by", "complexity_A", "retrieval_A", "complexity_B", "retrieval_B", "notes"]


def write_label_sheet(cfg: Config) -> str:
    """200 dev questions for the team. Never overwrites a sheet that exists, because it may hold labels."""
    path = cfg.path("data", "to_label.csv")
    if path.exists():
        return "data/to_label.csv already exists, left as it is"
    d = cfg["data"]
    rows = stratified(queries(cfg, "hotpot", "dev"), d["to_label"], lambda r: (r["type"], r["level"]),
                      random.Random(cfg["seed"] + 1))
    with path.open("w", encoding="utf-8-sig", newline="") as f:  # BOM so Excel on Windows shows accents correctly
        w = csv.DictWriter(f, LABEL_COLUMNS)
        w.writeheader()
        for i, r in enumerate(rows):
            w.writerow({"row": i + 1, "qid": r["qid"], "question": r["query"],
                        "labelled_by": "A and B" if i < d["label_overlap"] else "A or B"})
    return f"wrote {len(rows)} questions to data/to_label.csv"


def read_labels(cfg: Config) -> dict:
    """Progress and, once finished, agreement between the two people."""
    from .stats import cohen_kappa
    path = cfg.root / "data/to_label.csv"
    if not path.exists():
        return {"total": 0, "done": 0, "complete": False}
    with path.open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    ok = {"complexity": {"0", "0.5", "1"}, "retrieval": {"0", "1"}}
    bad, final, both = [], {}, {"complexity": ([], []), "retrieval": ([], [])}
    for r in rows:
        got = {}
        for field, allowed in ok.items():
            values = [r[f"{field}_{p}"].strip() for p in "AB"]
            bad += [f"row {r['row']}: {field} {v!r}" for v in values if v and v not in allowed]
            if all(v in allowed for v in values):
                both[field][0].append(values[0]); both[field][1].append(values[1])  # noqa: E702
            got[field] = next((float(v) for v in values if v in allowed), None)
        if None not in got.values():
            final[r["qid"]] = got
    overlap = len(both["complexity"][0])
    complete = not bad and len(final) == len(rows) and overlap >= cfg["data"]["label_overlap"]
    out = {"total": len(rows), "done": len(final), "both": overlap, "invalid": bad[:10], "complete": complete}
    if complete:
        out["kappa"] = {k: cohen_kappa(*v) for k, v in both.items()}
        out["labels"] = final
    return out


def prepare(cfg: Config) -> dict:
    out = {}
    cols = ["id", "question", "answer", "type", "level", "supporting_facts", "context"]
    rev = _revision(cfg, "hotpot", HOTPOT["repo"])
    out["hotpot"] = build_hotpot(cfg, _read(_fetch(cfg, HOTPOT["repo"], HOTPOT["train"], rev), cols),
                                 _read(_fetch(cfg, HOTPOT["repo"], HOTPOT["test"], rev), cols), rev)
    cols = ["query_id", "query", "passages"]
    rev = _revision(cfg, "msmarco", MSMARCO["repo"])
    out["msmarco"] = build_msmarco(cfg, _read(_fetch(cfg, MSMARCO["repo"], MSMARCO["train"], rev), cols),
                                   _read(_fetch(cfg, MSMARCO["repo"], MSMARCO["test"], rev), cols), rev)
    out["to_label"] = write_label_sheet(cfg)
    return out
