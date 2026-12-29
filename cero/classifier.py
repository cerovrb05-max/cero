"""Two classifiers. Both give complexity (0-1) and retrieval_dependence (0-1).
  A: logistic regression on the query embedding, runs locally
  B: the model in the small slot, returns JSON
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass

from . import linear, prompts


@dataclass
class Classification:
    complexity: float
    retrieval_dependence: float
    kind: str
    note: str = ""


class ClassifierA:
    def __init__(self, artifact: dict):
        self.complexity = linear.Linear(artifact["complexity"])
        self.retrieval = linear.Linear(artifact["retrieval"])

    def __call__(self, vector) -> Classification:
        return Classification(self.complexity.expected(vector), self.retrieval.expected(vector), "a")


def train_a(vectors, complexity: list[float], retrieval: list[float], seed: int) -> dict:
    # Strong regularisation: hundreds of examples, 384 inputs.
    return {"complexity": linear.fit(vectors, complexity, seed, c=0.01),
            "retrieval": linear.fit(vectors, retrieval, seed, c=0.01)}


def parse_b(text: str) -> Classification:
    try:
        d = json.loads(re.search(r"\{.*?\}", text, re.S).group(0))
        c, r = float(d["complexity"]), float(d["retrieval_dependence"])
        if not (0 <= c <= 1 and 0 <= r <= 1):
            raise ValueError("out of range")
        return Classification(c, r, "b")
    except (AttributeError, KeyError, TypeError, ValueError):
        # Unreadable reply: take the safe route (retrieve, treat as complex) and say so in the trace.
        return Classification(1.0, 1.0, "b", "The small model's reply was not valid JSON, so CERO played safe.")


def classify_b(gateway, query: str):
    call = gateway.call("small", prompts.classify(query), "classify", prompts.CLASSIFY_TOKENS)
    return parse_b(call.text), call


def bucket(complexity: float, edges: list[float]) -> str:
    return "low" if complexity < edges[0] else "mid" if complexity < edges[1] else "high"
