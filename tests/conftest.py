"""Test doubles. Fake models and tiny made-up data exist only in this folder, never in the app."""
import hashlib
import json
import re
import shutil
from pathlib import Path

import httpx
import numpy as np
import pytest
import yaml

from cero import data
from cero.config import Config
from cero.models.openai_compatible import OpenAICompatible
from cero.runtime import Runtime

REPO = Path(__file__).resolve().parent.parent


class FakeEmbedder:
    """Bag-of-words hashing, so similar text gives similar vectors."""

    def _vec(self, text):
        v = np.full(32, 1e-3, dtype="float32")
        for w in re.findall(r"\w+", text.lower()):
            v[int(hashlib.md5(w.encode()).hexdigest(), 16) % 32] += 1
        return v / np.linalg.norm(v)

    def queries(self, texts):
        return np.stack([self._vec(t) for t in texts])

    def passages(self, texts, progress=False):
        return np.stack([self._vec(t) for t in texts])


class FakeServer:
    """Answers like an OpenAI-style server. Small gets easy questions right, medium more, large all of them."""

    def __init__(self):
        self.requests, self.script, self.logprobs, self.answers = [], [], True, {}

    def __call__(self, request):
        body = json.loads(request.content)
        self.requests.append(body)
        if self.script:
            r = self.script.pop(0)
            if r is not None:
                return r
        user = body["messages"][-1]["content"]
        system = body["messages"][0]["content"]
        tier = body["model"].split("-")[1]
        if "Reply with JSON" in system:
            hard = "hard" in user
            text = json.dumps({"complexity": 0.9 if hard else 0.1, "retrieval_dependence": 0.9 if hard else 0.2})
        elif "one integer" in system:
            text = "4"
        elif "encyclopedia-style" in user:
            text = "A passage about town"
        else:
            q = user.split("Question: ")[1].split("\nAnswer:")[0]
            level = {"easy": 0, "medium": 1, "hard": 2}[next(w for w in ("easy", "medium", "hard") if w in q)] if any(
                w in q for w in ("easy", "medium", "hard")) else 0
            right = {"small": 0, "medium": 1, "large": 2}[tier] >= level
            text = self.answers.get(q, "blue") if right else "wrong"
        n = max(1, len(text.split()))
        lp = -0.05 if text != "wrong" else -2.0
        choice = {"message": {"content": text}}
        if self.logprobs:
            choice["logprobs"] = {"content": [{"token": "x", "logprob": lp}] * n}
        return httpx.Response(200, json={"choices": [choice], "usage": {"prompt_tokens": 20, "completion_tokens": n}})


def fill_slots(root, tiers=("small", "medium", "large"), **over):
    p = root / "config/models.yaml"
    d = yaml.safe_load(p.read_text(encoding="utf-8"))
    for (name, size) in (("small", 3), ("medium", 70), ("large", 400)):
        if name in tiers:
            d["slots"][name].update({
                "base_url": "http://fake.test/v1", "model_id": f"fake-{name}", "api_key_env": None,
                "params_total_b": size, "params_active_b": size, "params_source": "test",
                "price": {"input_per_million": size / 100, "output_per_million": size / 50, "source": "test",
                          "date": "2026-01-01", "paid": False}, **over})
    p.write_text(yaml.safe_dump(d), encoding="utf-8")


def make_rows(n, prefix, levels):
    rows = []
    for i in range(n):
        lv = levels[i % len(levels)]
        town = f"Town{prefix}{i}"
        rows.append({"id": f"{prefix}{i:03}", "question": f"What {lv} colour is {town}?", "answer": "blue",
                     "type": ("bridge", "comparison")[i % 2], "level": lv,
                     "supporting_facts": {"title": [town, f"Region{i}"], "sent_id": [0, 0]},
                     "context": {"title": [town, f"Region{i}", f"Other{prefix}{i}"],
                                 "sentences": [[f"{town} is blue."], [f"Region{i} holds {town}."], ["Unrelated text."]]}})
    return rows


@pytest.fixture
def root(tmp_path, monkeypatch):
    shutil.copytree(REPO / "config", tmp_path / "config")
    p = tmp_path / "config/settings.yaml"
    s = yaml.safe_load(p.read_text(encoding="utf-8"))
    s["data"].update(hotpot_dev=48, hotpot_test=24, msmarco_dev=4, msmarco_test=4, msmarco_corpus_size=30,
                     to_label=12, label_overlap=4, hotpot_tune_levels=["easy", "medium", "hard"])
    s["requests"].update(per_minute=10**7, backoff_start_s=0.001, backoff_max_s=0.002, max_retries=2)
    s["evaluation"]["bootstrap_samples"] = 200
    s["tuning"].update(weight_grid=s["tuning"]["weight_grid"][:2], min_quality_grid=[0.4], confidence_quantiles=[0.0, 0.75],
                       medium_quantiles=[0.0, 0.75])
    p.write_text(yaml.safe_dump(s), encoding="utf-8")
    # Tests start from empty slots, whatever models the real config names.
    m = tmp_path / "config/models.yaml"
    d = yaml.safe_load(m.read_text(encoding="utf-8"))
    for slot in d["slots"].values():
        slot.update(base_url=None, model_id=None, generation={"temperature": 0, "extra": {}})
    m.write_text(yaml.safe_dump(d), encoding="utf-8")
    return tmp_path


@pytest.fixture
def server(monkeypatch):
    s = FakeServer()
    monkeypatch.setattr(OpenAICompatible, "transport", httpx.MockTransport(s))
    return s


def build_data(cfg):
    levels = ["easy", "medium", "hard"]
    data.build_hotpot(cfg, make_rows(90, "tr", levels), make_rows(30, "te", levels), "rev1")
    ms = [[{"query_id": k * 1000 + i, "query": f"query about thing{k}{i}",
            "passages": {"passage_text": [f"thing{k}{i} is good", f"noise {k} {i}"], "is_selected": [int(i % 4 != 3), 0]}}
           for i in range(12)] for k in (1, 2)]
    data.build_msmarco(cfg, ms[0], ms[1], "rev1")


def add_energy_profile(rt):
    from cero.energy import machine_id
    for stage in ("embed_query", "embed_passage", "bm25_search", "dense_search", "classifier_a", "router_predictor"):
        rt.db.insert("local_energy", {
            "created_at": "t", "machine": machine_id(), "stage": stage, "unit": "query", "count": 10, "duration_s": 1,
            "cpu_wh": 1e-7, "gpu_wh": 0, "ram_wh": 0, "wh_per_unit": 1e-6, "s_per_unit": 0.001, "cpu_backend": "cpu_load",
            "cpu_label": "estimated from CPU load", "cpu_model": "test", "os": "test", "codecarbon_version": "test"})


@pytest.fixture
def empty_rt(root):
    cfg = Config(root)
    build_data(cfg)
    return Runtime(cfg, embedder=FakeEmbedder())


@pytest.fixture
def rt(root, server):
    fill_slots(root)
    cfg = Config(root)
    build_data(cfg)
    r = Runtime(cfg, embedder=FakeEmbedder())
    add_energy_profile(r)
    return r
