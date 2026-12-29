"""Small logistic regressions, stored as plain JSON so they can be committed and read by anyone."""
from __future__ import annotations

import numpy as np


def fit(x: np.ndarray, y: list, seed: int, c: float = 1.0) -> dict:
    """y may have 2+ classes. With a single class there is nothing to learn, so it is stored as a constant."""
    classes = sorted(set(y))
    if len(classes) == 1:
        return {"classes": classes, "constant": True}
    from sklearn.linear_model import LogisticRegression
    x = np.asarray(x, dtype=float)
    mean, std = x.mean(axis=0), x.std(axis=0) + 1e-9
    m = LogisticRegression(C=c, max_iter=2000, random_state=seed, class_weight="balanced").fit(
        (x - mean) / std, [classes.index(v) for v in y])  # positions, because scikit-learn refuses labels like 0.5
    return {"classes": [float(k) for k in classes], "constant": False, "mean": mean.tolist(), "std": std.tolist(),
            "coef": m.coef_.tolist(), "intercept": m.intercept_.tolist()}


class Linear:
    def __init__(self, d: dict):
        self.classes, self.constant = d["classes"], d["constant"]
        if not self.constant:
            self.w = np.asarray(d["coef"]) / np.asarray(d["std"])
            self.b = np.asarray(d["intercept"]) - self.w @ np.asarray(d["mean"])

    def proba(self, x) -> dict:
        """{class: probability}"""
        if self.constant:
            return {self.classes[0]: 1.0}
        z = self.w @ np.asarray(x, dtype=float) + self.b
        if len(z) == 1:
            p = 1 / (1 + np.exp(-z[0]))
            return dict(zip(self.classes, (1 - p, p)))
        e = np.exp(z - z.max())
        return dict(zip(self.classes, e / e.sum()))

    def expected(self, x) -> float:
        return float(sum(k * p for k, p in self.proba(x).items()))
