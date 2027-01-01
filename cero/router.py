"""Picks a tier: lowest wq*(1-quality) + we*energy + wl*latency + wc*cost among tiers above the minimum quality.

Quality, energy, latency and cost come from dev averages per context type, complexity bucket and tier. If the
per-query predictor beat those averages on dev, its probability of a correct answer replaces the average quality.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .config import TIERS
from .linear import Linear
from .stats import paired_difference

MEASURES = ("energy", "latency", "cost")


@dataclass
class Decision:
    tier: str
    scores: dict            # tier -> {quality, energy, latency, cost, score, allowed}
    reason: str


def predictor_features(vector, complexity: float, relevance: float | None, top_score: float | None):
    return np.concatenate([np.asarray(vector, dtype=float), [complexity, relevance or 0.0, top_score or 0.0]])


class Router:
    def __init__(self, artifact: dict | None, weights: dict, min_quality: float, use_predictor: bool = False,
                 energy_scale: dict | None = None):
        self.table = artifact["table"] if artifact else None
        self.ranges = artifact["ranges"] if artifact else None
        self.tiers = tuple(artifact.get("tiers", TIERS)) if artifact else TIERS
        self.has_cost = artifact["has_cost"] if artifact else False
        self.weights = {**weights, "cost": weights["cost"] if self.has_cost else 0.0}
        self.min_quality = min_quality
        self.scale = energy_scale or dict.fromkeys(TIERS, 1.0)
        self.predictors = None
        if use_predictor and artifact and artifact.get("predictors"):
            self.predictors = {t: Linear(d) for t, d in artifact["predictors"].items()}

    def choose(self, bucket: str, retrieved: bool, features=None) -> Decision:
        if not self.table:
            return Decision("large", {}, "The router has not been tuned on dev data yet, so it uses the large tier.")
        cells = self.table["retrieved" if retrieved else "none"][bucket]
        w, scores = self.weights, {}
        for t in self.tiers:
            c = cells[t]
            q = c["quality"]
            if self.predictors is not None and features is not None:
                q = self.predictors[t].expected(features)
            values = {"energy": c["energy"] * self.scale[t], "latency": c["latency"], "cost": c["cost"]}
            norm = {m: self._norm(m, v) for m, v in values.items()}
            score = w["quality"] * (1 - q) + sum(w[m] * norm[m] for m in MEASURES)
            scores[t] = {"quality": q, **values, "score": score, "allowed": q >= self.min_quality}
        allowed = [t for t in self.tiers if scores[t]["allowed"]]
        if not allowed:
            return Decision("large", scores, "No tier reaches the minimum quality, so CERO uses large.")
        best = min(allowed, key=lambda t: scores[t]["score"])
        return Decision(best, scores, "Lowest score among tiers above the minimum quality.")

    def _norm(self, measure: str, value: float | None) -> float:
        """Scale to 0-1 with ranges fixed on dev. Scaled-energy tests may go outside 0-1 on purpose."""
        if value is None:
            return 0.0
        lo, hi = self.ranges[measure]
        return (value - lo) / (hi - lo) if hi > lo else 0.0


def static_tier(complexity: float, cutoffs: list[float]) -> str:
    return "small" if complexity < cutoffs[0] else "medium" if complexity < cutoffs[1] else "large"


def next_tier(tier: str, tiers=TIERS) -> str | None:
    """The next larger tier among those in use."""
    return next((t for t in TIERS[TIERS.index(tier) + 1:] if t in tiers), None)


def useful_tiers(f1: dict, samples: int, seed: int) -> list[str]:
    """Leaves out a tier that answers worse than a cheaper one, when the 95% interval of the difference is below zero.
    Large always stays: it is the fallback. f1: tier -> score per question, same questions in the same order."""
    keep: list[str] = []
    for t in TIERS:
        if t == "large" or not any(paired_difference(f1[t], f1[c], samples, seed)["hi"] < 0 for c in keep):
            keep.append(t)
    return keep


def build_table(records: list[dict], edges: list[float]) -> dict:
    """records: one per dev query x context x tier with complexity, retrieved, tier, f1, energy, latency, cost.
    An empty cell borrows the average over all buckets for that tier, and is marked as borrowed."""
    from .classifier import bucket
    has_cost = all(r["cost"] is not None for r in records)
    table: dict = {}

    def mean(rows, key):
        return float(np.mean([r[key] for r in rows]))

    for ctx, flag in (("none", False), ("retrieved", True)):
        table[ctx] = {}
        for b in ("low", "mid", "high"):
            table[ctx][b] = {}
            for t in TIERS:
                pool = [r for r in records if r["tier"] == t and r["retrieved"] == flag]
                rows = [r for r in pool if bucket(r["complexity"], edges) == b]
                use = rows or pool
                table[ctx][b][t] = {"quality": mean(use, "f1"), "energy": mean(use, "energy"),
                                    "latency": mean(use, "latency"), "cost": mean(use, "cost") if has_cost else 0.0,
                                    "n": len(rows), "borrowed": not rows}
    cells = [c for ctx in table.values() for b in ctx.values() for c in b.values()]
    ranges = {m: [min(c[m] for c in cells), max(c[m] for c in cells)] for m in MEASURES}
    return {"table": table, "ranges": ranges, "has_cost": has_cost}
