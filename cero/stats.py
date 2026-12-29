"""Bootstrap confidence intervals over queries."""
from __future__ import annotations

import numpy as np


def bootstrap_mean(values, samples: int, seed: int) -> dict:
    v = np.asarray(values, dtype=float)
    rng = np.random.default_rng(seed)
    means = v[rng.integers(0, len(v), size=(samples, len(v)))].mean(axis=1)
    lo, hi = np.percentile(means, [2.5, 97.5])
    return {"mean": float(v.mean()), "lo": float(lo), "hi": float(hi), "n": len(v)}


def paired_difference(a, b, samples: int, seed: int) -> dict:
    """Interval for mean(a - b), resampling the same queries for both."""
    a, b = np.asarray(a, dtype=float), np.asarray(b, dtype=float)
    if a.shape != b.shape:
        raise ValueError("paired bootstrap needs the same queries in the same order")
    out = bootstrap_mean(a - b, samples, seed)
    out["real"] = bool(out["lo"] > 0 or out["hi"] < 0)  # interval excludes zero
    return out


def cohen_kappa(a: list, b: list) -> float | None:
    n = len(a)
    if n == 0:
        return None
    agree = sum(x == y for x, y in zip(a, b)) / n
    chance = sum((a.count(k) / n) * (b.count(k) / n) for k in set(a) | set(b))
    return 1.0 if chance == 1 else (agree - chance) / (1 - chance)
