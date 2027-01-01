"""Data building, gateway, pipeline, the whole Part B flow and the website, on fake models and tiny data."""
import csv
import json

import httpx
import pytest
from conftest import FakeEmbedder, build_data, fill_slots
from fastapi.testclient import TestClient

from cero import data, evaluate as ev, prompts
from cero.config import Config
from cero.gateway import CacheMiss, Gateway, LogprobsMissing, NoModelConfigured
from cero.models.base import ModelError
from cero.pipeline import STRATEGIES, Params, Pipeline
from cero.runtime import Runtime
from cero.web.app import create_app

MSG = [{"role": "user", "content": "Question: easy one\nAnswer:"}]


# ---------- data ----------
def test_splits_do_not_overlap_and_rebuild_identically(empty_rt):
    cfg = empty_rt.cfg
    ids = {s: {q["qid"] for q in data.queries(cfg, "hotpot", s)} for s in ("fit", "tune", "test")}
    assert [len(v) for v in ids.values()] == [24, 24, 24]
    assert not (ids["fit"] & ids["tune"] or (ids["fit"] | ids["tune"]) & ids["test"])
    before = (cfg.root / "data/splits/hotpot.json").read_text()
    build_data(cfg)
    assert (cfg.root / "data/splits/hotpot.json").read_text() == before


def test_msmarco_corpus_holds_every_relevant_passage(empty_rt):
    cfg = empty_rt.cfg
    pids = {p["pid"] for p in data.passages(cfg, "msmarco")}
    assert len(pids) == cfg["data"]["msmarco_corpus_size"]
    assert all(q["relevant"] and set(q["relevant"]) <= pids for q in data.queries(cfg, "msmarco"))


def test_label_sheet_is_never_overwritten_and_checked(empty_rt):
    cfg = empty_rt.cfg
    data.write_label_sheet(cfg)
    path = cfg.root / "data/to_label.csv"
    rows = list(csv.DictReader(path.open(encoding="utf-8-sig")))
    assert len(rows) == 12 and sum(r["labelled_by"] == "A and B" for r in rows) == 4
    assert not data.read_labels(cfg)["complete"]
    for i, r in enumerate(rows):
        r["complexity_A"], r["retrieval_A"] = "0.5", "1"
        if i < 4:
            r["complexity_B"], r["retrieval_B"] = "0.5", str(i % 2)
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, data.LABEL_COLUMNS)
        w.writeheader()
        w.writerows(rows)
    data.write_label_sheet(cfg)
    got = data.read_labels(cfg)
    assert got["complete"] and got["kappa"]["complexity"] == 1


# ---------- gateway ----------
def test_cached_call_is_never_repeated(rt, server):
    gw = Gateway(rt.cfg, rt.db)
    a, b = (gw.call("small", MSG, "answer", 9) for _ in range(2))
    assert len(server.requests) == 1 and not a.from_cache and b.from_cache and a.text == b.text
    gw.call("medium", MSG, "answer", 9)
    assert len(server.requests) == 2  # another model is another key


def test_rate_limit_is_retried_and_not_counted_as_latency(rt, server):
    server.script = [httpx.Response(429, headers={"retry-after": "0.05"}), httpx.Response(503)]
    waits = []
    call = Gateway(rt.cfg, rt.db, on_wait=lambda why, s: waits.append(why)).call("small", MSG, "answer", 9)
    assert len(waits) == 2 and call.text == "blue"
    assert rt.db.one("SELECT wait_s FROM cache")["wait_s"] > 0


def test_model_that_stops_responding_stops_the_run(rt, server):
    server.script = [httpx.Response(500)] * 3
    with pytest.raises(ModelError, match="stopped responding"):
        Gateway(rt.cfg, rt.db).call("small", MSG, "answer", 9)
    server.script = [httpx.Response(404, text="model retired")]
    with pytest.raises(ModelError, match="404"):
        Gateway(rt.cfg, rt.db).call("small", MSG, "answer", 9)
    assert rt.db.rows("SELECT * FROM cache") == []


def test_missing_logprobs_stop_the_run(rt, server):
    server.logprobs = False
    with pytest.raises(LogprobsMissing):
        Gateway(rt.cfg, rt.db).call("small", MSG, "answer", 9, need_logprobs=True)


def test_paid_model_is_blocked_before_any_request(root, server):
    fill_slots(root, price={"input_per_million": 1, "output_per_million": 1, "source": "s", "date": "d", "paid": True})
    from cero.db import DB
    cfg = Config(root)
    with pytest.raises(ModelError, match="paid"):
        Gateway(cfg, DB(cfg.db_path)).call("small", MSG, "answer", 9)
    assert server.requests == []


def test_checks_say_what_they_wait_for_and_find_large_changes_nothing(rt, server, root):
    from cero.checks import check_models, find_large
    lines = []
    server.script = [httpx.Response(504), httpx.Response(504)]
    problems = check_models(rt, lines.append)["problems"]
    assert any("504" in p for p in problems), (problems, lines)
    assert any("waiting" in x and "504" in x for x in lines)
    assert len(server.requests) == 4  # one slot gives up after two tries, the other two are still tested

    (root / "config/large_candidates.yaml").write_text("- {model_id: c-small-x, extra: {}}\n- {model_id: c-large-x, extra: {}}\n")
    before = (root / "config/models.yaml").read_text()
    server.script = [httpx.Response(404, text="Function not found")]
    found = find_large(rt, lines.append)
    assert [f["ok"] for f in found] == [False, True] and len(found[1]["seconds"]) == 3
    assert (root / "config/models.yaml").read_text() == before


def test_replay_never_calls_a_model(rt, server):
    with pytest.raises(CacheMiss):
        Gateway(rt.cfg, rt.db, "replay").call("small", MSG, "answer", 9)
    assert server.requests == []


# ---------- pipeline ----------
def params(rt, **over):
    base = dict(classifier="b", use_predictor=False, weights=rt.cfg["router"]["weights"], min_quality=0.4,
                confidence={"small": -0.5, "medium": -0.5}, hyde_min_complexity=0.67, hyde_min_relevance=-1.0)
    return Params(**{**base, **over})


class FixedRouter:
    predictors, min_quality = None, 0.0

    def __init__(self, tier):
        self.tier = tier

    def choose(self, *a):
        from cero.router import Decision
        return Decision(self.tier, {}, "test")


def test_escalation_counts_every_attempt(rt):
    pipe = rt.pipeline(params=params(rt), router=FixedRouter("small"))
    out = pipe.run("What hard colour is Towntr1?", STRATEGIES["cero"], gold="blue")
    assert [c.purpose for c in out.calls] == ["classify", "hyde", "answer", "escalation", "escalation"]
    r = out.row
    assert (r["tier_first"], r["tier_final"], r["escalations"], r["answer"], r["f1"]) == ("small", "large", 2, "blue", 1)
    saved = rt.db.rows("SELECT * FROM model_calls WHERE query_id = ?", (r["id"],))
    assert len(saved) == 5
    assert r["api_wh"] == pytest.approx(sum(c["api_wh"] for c in saved))
    assert r["ref_cost"] == pytest.approx(sum(c["ref_cost"] for c in saved))
    # embed query, two searches of two stages each, embed the HyDE passage = 6 stages of 1e-6 Wh
    assert r["local_wh"] == pytest.approx(6e-6)
    assert r["actual_cost"] == 0


def test_easy_query_skips_retrieval_and_stays_small(rt):
    out = rt.pipeline(params=params(rt), router=FixedRouter("small")).run("What easy colour is it now?", STRATEGIES["cero"])
    assert out.row["retrieved"] == 0 and out.row["escalations"] == 0 and out.row["local_wh"] == 0


def test_baselines_pay_no_classifier_and_no_hyde(rt):
    out = rt.pipeline(params=params(rt)).run("What hard colour is Towntr1?", STRATEGIES["large_only"], gold="blue")
    assert [c.tier for c in out.calls] == ["large"] and out.row["retrieved"] == 1 and out.row["hyde"] == 0


def test_unmeasured_local_energy_is_missing_not_zero(empty_rt):
    out = empty_rt.pipeline().run("What easy colour is Towntr0?", STRATEGIES["cero"])
    assert out.row["status"] == "no_model" and out.row["answer"] is None
    assert out.row["local_wh"] is None and out.contexts
    with pytest.raises(NoModelConfigured):
        Gateway(empty_rt.cfg, empty_rt.db).call("small", MSG, "answer", 9)


def test_codecarbon_measurement_runs_and_is_labelled(rt):
    from cero.energy import LocalProfile, measure_stage
    rt.cfg.settings["energy"].update(sample_seconds=1, stage_seconds=2)
    row = measure_stage(rt.cfg, rt.db, "bm25_search", lambda: sum(range(10**5)) and 1)
    assert row["wh_per_unit"] > 0 and row["count"] > 1
    assert ("measured" in row["cpu_label"]) == (row["cpu_backend"] in ("intel_rapl", "windows_emi", "intel_power_gadget"))
    assert LocalProfile(rt.db).stages["bm25_search"]["count"] == row["count"]


def test_unused_tier_is_skipped_and_search_can_be_forced(rt, server):
    class NoMedium(FixedRouter):
        tiers = ("small", "large")
    hard = "What hard colour is Towntr2?"
    out = rt.pipeline(params=params(rt), router=NoMedium("small")).run(hard, STRATEGIES["cero"])
    assert out.row["tier_final"] == "large" and out.row["escalations"] == 1
    easy = "What easy colour is it now?"
    assert not rt.pipeline(params=params(rt), router=FixedRouter("small")).run(easy, STRATEGIES["cero"]).row["retrieved"]
    assert rt.pipeline(params=params(rt, always_search=True), router=FixedRouter("small")).run(easy, STRATEGIES["cero"]).row["retrieved"]


# ---------- Part B from start to finish ----------
def collected(rt):
    ev.collect(rt, "dev", log=lambda *_: None)
    ev.train(rt, log=lambda *_: None)
    ev.tune(rt, log=lambda *_: None)
    ev.freeze(rt.cfg)
    ev.collect(rt, "test", log=lambda *_: None)
    return rt


def test_full_flow_and_reproducibility(rt, server):
    with pytest.raises(ev.NotReady):
        ev.evaluate_test(rt)
    before = ev.plan(rt, "dev")
    assert before["calls"] == 48 * ev.CALLS_PER_QUERY
    collected(rt)
    assert ev.plan(rt, "dev")["calls"] == 0
    first = ev.evaluate_test(rt)
    n = len(server.requests)
    again = ev.evaluate_test(rt)
    assert len(server.requests) == n  # nothing new was asked
    assert json.dumps(first["strategies"], sort_keys=True) == json.dumps(again["strategies"], sort_keys=True)
    s = first["strategies"]
    assert s["large_only"]["f1"]["mean"] == 1 and s["small_only"]["f1"]["mean"] < 1
    assert s["cero"]["local_wh"]["mean"] > 0 and first["success"]["decided"]
    # The fake cheaper models are unsure when wrong, so routing must pay off here.
    assert first["success"]["passed"] and s["cero"]["tier_share"]["large"] < 1 and s["cero"]["escalation_rate"] > 0
    assert first["judge"]["judge_is_large_model"] and s["cero"]["relevance"]["mean"] == 4
    assert len(rt.db.rows("SELECT id FROM queries WHERE source='evaluation:test'")) == 24 * len(STRATEGIES)
    sens = ev.sensitivity(rt, log=lambda *_: None)
    assert len(sens["energy_scales"]) == 27
    unscaled = next(x for x in sens["energy_scales"] if x["small"] == x["medium"] == x["large"] == 1.0)
    assert unscaled["passed"] == first["success"]["passed"]
    check = ev.live_check(rt, 5, log=lambda *_: None)
    assert check["same_answer"] == check["same_path"] == 5
    assert ev.hyde_retrieval(rt, "dev", log=lambda *_: None)["methods"]["Hybrid + HyDE always"]["hyde_share"] == 1


def test_changed_settings_or_models_invalidate_the_freeze(rt, root):
    collected(rt)
    rt.cfg.settings["evaluation"]["f1_margin"] = 0.5
    with pytest.raises(ev.NotReady, match="changed after freezing"):
        ev.evaluate_test(rt)
    fill_slots(root, model_id="fake-large-v2", tiers=("large",))
    cfg = Config(root)
    assert Params.load(cfg).classifier == "b"  # artifacts from the old models are ignored
    with pytest.raises(ev.NotReady):
        ev.require_frozen(cfg)


def test_success_rule_uses_the_pessimistic_end():
    def s(lo, api=-1.0, local=0.1):
        return {"vs_large": {"f1": {"lo": lo}, "api_wh": {"mean": api, "hi": api}, "local_wh": {"mean": local}}}
    assert ev.success_test(s(-0.02), 0.03)["passed"]
    assert not ev.success_test(s(-0.04), 0.03)["passed"]
    assert not ev.success_test(s(0.0, api=-0.05), 0.03)["passed"]  # saving smaller than extra local energy


# ---------- website ----------
PAGES = ["/", "/log", "/compare", "/sensitivity", "/method"]


def ask(client, **body):
    r = client.post("/api/ask", json=body)
    return r, [json.loads(x) for x in r.text.splitlines()] if r.status_code == 200 else []


def test_website_with_empty_slots(empty_rt):
    c = TestClient(create_app(empty_rt))
    for p in PAGES:
        assert c.get(p).status_code == 200
    assert "No model configured" in c.get("/compare").text
    r, events = ask(c, query="What colour is Towntr1?", dataset="hotpot")
    steps = [e["step"] for e in events]
    assert "no_model" in steps and "answer" not in steps and events[-1]["step"] == "logged"
    qid = events[-1]["id"]
    assert "No model configured" in c.get(f"/log/{qid}").text
    assert c.get("/log/999999").status_code == 404
    assert "Towntr1" in c.get("/log.csv").text


def test_website_answers_and_escapes_untrusted_text(rt, server):
    evil = "<script>alert(1)</script>"
    server.answers["easy <b>x</b> question?"] = evil
    c = TestClient(create_app(rt))
    r, events = ask(c, query="easy <b>x</b> question?", dataset="hotpot")
    assert any(e["step"] == "answer" and e["answer"] == evil for e in events)
    page = c.get(f"/log/{events[-1]['id']}").text
    assert evil not in page and "&lt;script&gt;" in page
    assert ask(c, query="  ")[0].status_code == 422
    assert ask(c, query="x", dataset="../etc")[0].status_code == 422


def test_csv_export_cannot_run_formulas(empty_rt):
    c = TestClient(create_app(empty_rt))
    ask(c, query="=HYPERLINK(1)", dataset="hotpot")
    assert "'=HYPERLINK(1)" in c.get("/log.csv").text


def test_website_shows_rate_limit_and_model_errors(rt, server):
    c = TestClient(create_app(rt))
    server.script = [httpx.Response(429)]
    _, events = ask(c, query="What easy colour is it?", dataset="hotpot")
    assert any(e["step"] == "waiting" for e in events) and events[-1]["step"] == "logged"
    server.script = [httpx.Response(401, text="bad key sk-secret")]
    _, events = ask(c, query="What hard colour is it?", dataset="hotpot")
    assert events[-1]["step"] == "error" and "sk-secret" not in json.dumps(events)


def test_results_pages_render_real_result_files(rt):
    from cero.retrieval_eval import evaluate_retrieval
    evaluate_retrieval(rt, "dev", log=lambda *_: None)
    collected(rt)
    ev.evaluate_test(rt)
    ev.sensitivity(rt, log=lambda *_: None)
    c = TestClient(create_app(rt))
    assert "cero_always_retrieve" in c.get("/compare").text and "Hybrid" in c.get("/compare").text
    assert "of 27" in c.get("/sensitivity").text
