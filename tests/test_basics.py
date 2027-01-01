"""Metrics, rank fusion, statistics, routing rules and energy formulas."""
import math
from pathlib import Path

import pytest

from cero import metrics
from cero.classifier import bucket, parse_b
from cero.config import TIERS, Config
from cero.energy import api_energy, cpu_label
from cero.retrieval import rrf
from cero.router import Router, next_tier, static_tier, useful_tiers
from cero.stats import cohen_kappa, paired_difference


def test_answer_metrics_match_official_rules():
    assert metrics.exact_match("The  Eiffel Tower.", "eiffel tower") == 1
    assert metrics.f1("Paris France", "Paris") == pytest.approx(2 / 3)
    assert metrics.f1("yes it is", "yes") == 0  # official script: yes/no must match exactly
    assert metrics.f1("", "Paris") == 0


def test_ranking_metrics_by_hand():
    ranked, rel = ["a", "b", "c"], {"b", "z"}
    assert metrics.recall_at(ranked, rel, 3) == 0.5
    assert metrics.mrr_at(ranked, rel) == 0.5
    assert metrics.ndcg_at(ranked, rel) == pytest.approx((1 / math.log2(3)) / (1 + 1 / math.log2(3)))
    assert metrics.mrr_at(["x"] * 10 + ["b"], rel, 10) == 0
    assert metrics.fact_recall_at(["p1"], ["p1", "p1", "p2"], 1) == pytest.approx(2 / 3)


def test_rrf():
    out = rrf([[1, 2], [2, 3]], k=60)
    assert [d for d, _ in out] == [2, 1, 3]
    assert out[0][1] == pytest.approx(1 / 62 + 1 / 61)


def test_paired_bootstrap():
    same = paired_difference([1, 0, 1], [1, 0, 1], 100, 1)
    assert same["mean"] == 0 and not same["real"]
    assert paired_difference([1.0] * 20, [0.0] * 20, 100, 1)["real"]
    with pytest.raises(ValueError):
        paired_difference([1], [1, 2], 10, 1)


def test_kappa():
    assert cohen_kappa(["1", "0"], ["1", "0"]) == 1
    assert cohen_kappa(["1", "1", "0", "0"], ["1", "0", "1", "0"]) == 0


def cell(q, e):
    return {"quality": q, "energy": e, "latency": 1.0, "cost": 0.0}


def artifact(qs):
    cells = {t: cell(q, e) for t, q, e in zip(TIERS, qs, (1.0, 2.0, 9.0))}
    b = {"low": cells, "mid": cells, "high": cells}
    return {"table": {"none": b, "retrieved": b}, "ranges": {"energy": [1.0, 9.0], "latency": [1, 1], "cost": [0, 0]},
            "has_cost": False}


W = {"quality": 0.5, "energy": 0.5, "latency": 0.0, "cost": 0.3}


def test_router_picks_lowest_score_above_minimum_quality():
    d = Router(artifact((0.5, 0.8, 0.9)), W, 0.6).choose("low", True)
    assert d.tier == "medium" and not d.scores["small"]["allowed"]
    assert d.scores["medium"]["score"] == pytest.approx(0.5 * 0.2 + 0.5 * 1 / 8)


def test_router_uses_large_when_nothing_qualifies_or_untuned():
    assert Router(artifact((0.1, 0.1, 0.1)), W, 0.6).choose("low", True).tier == "large"
    assert Router(None, W, 0.6).choose("low", True).tier == "large"


def test_no_published_price_sets_cost_weight_to_zero():
    assert Router(artifact((1, 1, 1)), W, 0).weights["cost"] == 0


def test_energy_scaling_can_flip_the_choice():
    a = artifact((0.55, 0.9, 0.92))
    assert Router(a, W, 0.5).choose("low", True).tier == "medium"
    scaled = Router(a, W, 0.5, energy_scale={"small": 0.5, "medium": 3.0, "large": 1.0})
    assert scaled.choose("low", True).tier == "small"


def test_static_and_escalation_order():
    assert [static_tier(c, [0.33, 0.67]) for c in (0.1, 0.5, 0.9)] == list(TIERS)
    assert [next_tier(t) for t in TIERS] == ["medium", "large", None]
    assert [bucket(c, [0.33, 0.67]) for c in (0.1, 0.5, 0.9)] == ["low", "mid", "high"]


def test_classifier_b_plays_safe_on_bad_json():
    assert parse_b('Sure: {"complexity": 0.2, "retrieval_dependence": 1}').complexity == 0.2
    for bad in ("no idea", '{"complexity": 7, "retrieval_dependence": 1}', '{"complexity": null}'):
        c = parse_b(bad)
        assert (c.complexity, c.retrieval_dependence) == (1.0, 1.0) and c.note


def test_api_energy_depends_on_output_tokens_and_grid(root):
    from conftest import fill_slots
    fill_slots(root)
    cfg = Config(root)
    ten, twenty = (api_energy(cfg, cfg.slots["large"], n) for n in (10, 20))
    assert twenty["api_wh"] == pytest.approx(2 * ten["api_wh"])
    assert ten["api_gco2"] == pytest.approx(ten["api_wh"] / 1000 * cfg["energy"]["api_grid"]["gco2_per_kwh"])
    assert ten["api_embodied_gco2"] > 0


def test_brief_figures_still_hold(root):
    """The numbers quoted in the build prompt for EcoLogits 0.12, so a library change is noticed."""
    from conftest import fill_slots
    cfg_values = {}
    for b in (8, 30, 70):
        fill_slots(root, tiers=("small",), params_total_b=b, params_active_b=b)
        cfg = Config(root)
        cfg_values[b] = api_energy(cfg, cfg.slots["small"], 10)["api_wh"]
    assert [round(v, 4) for v in cfg_values.values()] == [0.0009, 0.0012, 0.0066]


def test_only_hardware_counters_are_called_measured():
    assert cpu_label("intel_rapl").startswith("measured") and cpu_label("windows_emi").startswith("measured")
    assert cpu_label("cpu_load").startswith("estimated") and cpu_label("constant").startswith("estimated")


def test_real_model_slots_are_complete_and_free():
    cfg = Config(Path(__file__).resolve().parent.parent)
    slots = cfg.slots
    assert all(s.filled and not s.missing() and not s.price["paid"] for s in slots.values())
    wh = [api_energy(cfg, slots[t], 150)["api_wh"] for t in ("small", "medium", "large")]
    assert wh[1] > 1.5 * wh[0] and wh[2] > 1.5 * wh[1]


def test_thinking_tokens_do_not_count_as_confidence():
    from cero.models.openai_compatible import _answer_tokens
    toks = [{"token": t, "logprob": p} for t, p in (("Hmm", -3.0), ("</think>", -1.0), ("Paris", -0.1))]
    assert [t["token"] for t in _answer_tokens(toks)] == ["Paris"]
    assert _answer_tokens(toks[2:]) == toks[2:] and _answer_tokens(None) == []


def test_local_energy_label_names_the_graphics_card():
    from cero.energy import MEASURED, LocalProfile
    p = LocalProfile.__new__(LocalProfile)
    p.stages = {"bm25_search": {"cpu_label": MEASURED, "gpu_wh": 0.0}}
    assert "graphics card" not in p.label()
    p.stages["dense_search"] = {"cpu_label": MEASURED, "gpu_wh": 0.02}
    assert "graphics card included" in p.label()


def test_a_tier_worse_than_a_cheaper_one_is_left_out():
    good, bad = [1.0] * 40, [1.0, 0.0] * 20
    assert useful_tiers({"small": good, "medium": bad, "large": good}, 500, 1) == ["small", "large"]
    assert useful_tiers({"small": bad, "medium": good, "large": good}, 500, 1) == ["small", "medium", "large"]
    assert useful_tiers({"small": good, "medium": [1.0] * 39 + [0.0], "large": bad}, 500, 1) == ["small", "medium", "large"]
    assert next_tier("small", ("small", "large")) == "large" and next_tier("small") == "medium"
