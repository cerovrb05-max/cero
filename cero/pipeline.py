"""The CERO pipeline. The website, the evaluation and the live check all run this same code."""
from __future__ import annotations

import re
import time
from dataclasses import dataclass, field, replace

import numpy as np

from . import metrics, prompts
from .classifier import Classification, ClassifierA, bucket, classify_b
from .config import Config, TIERS
from .db import DB
from .energy import LocalProfile, local_gco2
from .gateway import Gateway, NoModelConfigured
from .retrieval import Retriever, SearchResult
from .router import Router, next_tier, predictor_features, static_tier


@dataclass(frozen=True)
class Strategy:
    name: str
    route: str = "cero"            # cero, static, or a fixed tier name
    retrieval: str = "conditional"  # conditional or always
    hyde: bool = True
    escalate: bool = True

    @property
    def classifies(self) -> bool:
        return self.route in ("cero", "static")


STRATEGIES = {s.name: s for s in [
    Strategy("large_only", "large", "always", False, False),
    Strategy("medium_only", "medium", "always", False, False),
    Strategy("small_only", "small", "always", False, False),
    Strategy("static_routing", "static", "conditional", True, False),
    Strategy("cero", "cero", "conditional", True, True),
    Strategy("cero_always_retrieve", "cero", "always", False, True),
]}


@dataclass(frozen=True)
class Params:
    """Everything that is tuned on dev and then frozen."""
    classifier: str | None         # "a", "b" or None when neither can run
    use_predictor: bool
    weights: dict
    min_quality: float
    confidence: dict
    hyde_min_complexity: float
    hyde_min_relevance: float
    always_search: bool = False    # True if skipping the search did not pay on dev
    energy_scale: dict = field(default_factory=lambda: dict.fromkeys(TIERS, 1.0))

    @staticmethod
    def load(cfg: Config) -> "Params":
        """Tuned values if they exist for the current models, otherwise the starting values in settings.yaml."""
        tuned = load_artifact(cfg, "tuned.json")
        has_a = load_artifact(cfg, "classifier_a.json") is not None
        base = Params(classifier="a" if has_a else "b" if cfg.slots["small"].filled else None, use_predictor=False,
                      weights=cfg["router"]["weights"], min_quality=cfg["router"]["min_quality"],
                      confidence=cfg["confidence"], hyde_min_complexity=cfg["hyde"]["min_complexity"],
                      hyde_min_relevance=cfg["hyde"]["min_relevance"])
        if tuned:
            base = replace(base, **tuned["params"])
        if cfg["classifier"]["use"] in ("a", "b"):
            base = replace(base, classifier=cfg["classifier"]["use"])
        return base


def load_artifact(cfg: Config, name: str) -> dict | None:
    """Reads artifacts/<name>, but only if it was made with the models now in the slots."""
    d = cfg.read_json("artifacts", name)
    return d if d and d.get("models") == cfg.models_fingerprint() else None


@dataclass
class Outcome:
    row: dict
    calls: list
    contexts: list
    trace: list


class Pipeline:
    def __init__(self, cfg: Config, db: DB, gateway: Gateway, retriever: Retriever, embedder,
                 params: Params | None = None, router: Router | None = None, memo: dict | None = None):
        self.cfg, self.db, self.gateway, self.retriever, self.embedder = cfg, db, gateway, retriever, embedder
        self.params = params or Params.load(cfg)
        a = load_artifact(cfg, "classifier_a.json")
        self.classifier_a = ClassifierA(a) if a else None
        p = self.params
        saved = load_artifact(cfg, "router.json") or {}
        # Each classifier rates complexity on its own scale, so each has its own table.
        self.router = router or Router(saved.get("by_classifier", {}).get(p.classifier), p.weights, p.min_quality,
                                       p.use_predictor, p.energy_scale)
        self.profile = LocalProfile(db)
        self.memo = memo if memo is not None else None  # evaluation passes a dict to reuse embeddings and searches

    # ---------- steps shared with data collection ----------
    def _remember(self, key, make):
        if self.memo is None:
            return make()
        if key not in self.memo:
            self.memo[key] = make()
        return self.memo[key]

    def embed(self, query: str) -> np.ndarray:
        return self._remember(("vec", query), lambda: self.embedder.queries([query])[0])

    def search(self, query: str) -> SearchResult:
        return self._remember(("plain", query), lambda: self.retriever.search(query, self.embed(query)))

    def search_hyde(self, query: str, passage: str) -> SearchResult:
        def run():
            return self.retriever.search(query, self.retriever.hyde_vector(self.embed(query), passage))
        return self._remember(("hyde", query, passage), run)

    def hyde_call(self, query: str):
        return self.gateway.call("small", prompts.hyde(query), "hyde", prompts.HYDE_TOKENS)

    def answer_call(self, tier: str, query: str, contexts: list, purpose: str = "answer"):
        return self.gateway.call(tier, prompts.answer(query, contexts), purpose, self.cfg["answer"]["max_tokens"],
                                 need_logprobs=True)

    def hyde_reason(self, query: str, complexity: float | None, relevance: float | None) -> str | None:
        p = self.params
        if complexity is not None and complexity >= p.hyde_min_complexity:
            return f"complex query (complexity {complexity:.2f} is at least {p.hyde_min_complexity:.2f})"
        if len(re.findall(r"\w+", query)) <= self.cfg["hyde"]["short_query_words"]:
            return "very short, so possibly ambiguous, query"
        if relevance is not None and relevance < p.hyde_min_relevance:
            return f"first search looked weak (best similarity {relevance:.2f} is below {p.hyde_min_relevance:.2f})"
        return None

    # ---------- the run ----------
    def run(self, query: str, strategy: Strategy, gold: str | None = None, qid: str | None = None,
            source: str = "website", on_event=None, log: bool = True) -> Outcome:
        started, spent = time.perf_counter(), self.gateway.spent_s
        trace, calls, stages = [], [], []
        emit = on_event or (lambda e: None)

        def step(name: str, **info):
            trace.append({"step": name, **info})
            emit(trace[-1])

        cls: Classification | None = None
        contexts, relevance, top_score = [], None, None
        retrieved = hyde_used = False
        hyde_why = answer = conf = tier_first = tier = None
        escalations, status = 0, "ok"

        try:
            # 1. classify
            if strategy.classifies:
                if self.params.classifier == "a" and self.classifier_a:
                    stages.append("embed_query")
                    vec = self.embed(query)
                    stages.append("classifier_a")
                    cls = self.classifier_a(vec)
                elif self.params.classifier == "b" and self.gateway.available("small"):
                    cls, call = classify_b(self.gateway, query)
                    calls.append(call)
                if cls:
                    step("classify", complexity=cls.complexity, retrieval_dependence=cls.retrieval_dependence,
                         classifier=cls.kind, note=cls.note)
                else:
                    step("classify", unavailable="No model configured, so the query cannot be classified. "
                                                 "CERO retrieves by default.")

            # 2. retrieve
            need = strategy.retrieval == "always" or cls is None or self.params.always_search \
                or cls.retrieval_dependence >= self.cfg["classifier"]["retrieval_threshold"]
            if need:
                if "embed_query" not in stages:
                    stages.append("embed_query")
                found = self.search(query)
                stages += ["bm25_search", "dense_search"]
                retrieved, relevance = True, found.relevance
                first_pass = found
                if strategy.hyde:
                    hyde_why = self.hyde_reason(query, cls.complexity if cls else None, relevance)
                    if hyde_why and self.gateway.available("small"):
                        call = self.hyde_call(query)
                        calls.append(call)
                        found = self.search_hyde(query, call.text)
                        stages += ["embed_passage", "bm25_search", "dense_search"]
                        hyde_used = True
                contexts = found.hits
                top_score = contexts[0].score if contexts else None
                step("retrieve", relevance=relevance, dataset=self.retriever.dataset,
                     sources=[{"title": h.title, "text": h.text, "pid": h.pid} for h in contexts])
                if strategy.hyde:
                    step("hyde", used=hyde_used, reason=hyde_why or (
                        "not needed: simple query and a good first search" if cls else
                        "not needed: the first search looked good (complexity is unknown without a model)"),
                         unavailable=None if hyde_used or not hyde_why else "No model configured for the small slot.",
                         passage=calls[-1].text if hyde_used else None,
                         changed=hyde_used and [h.pid for h in contexts] != [h.pid for h in first_pass.hits])
            else:
                step("retrieve", skipped="The classifier judged that this query does not need looking up.")

            # 3. route
            if strategy.route == "cero":
                if not self.cfg.tiers_ready:
                    missing = next(t for t in TIERS if not self.gateway.available(t))
                    raise NoModelConfigured(missing)
                features = None
                if self.router.predictors is not None:
                    if "embed_query" not in stages:
                        stages.append("embed_query")
                    stages.append("router_predictor")
                    features = predictor_features(self.embed(query), cls.complexity, relevance, top_score)
                d = self.router.choose(bucket(cls.complexity, self.cfg["classifier"]["bucket_edges"]), retrieved, features)
                tier = d.tier
                step("route", tier=tier, reason=d.reason, scores=d.scores, min_quality=self.router.min_quality)
            elif strategy.route == "static":
                if cls is None:
                    raise NoModelConfigured("small")
                tier = static_tier(cls.complexity, self.cfg["static_routing"]["cutoffs"])
                step("route", tier=tier, reason="Fixed cut-offs on complexity.", scores={})
            else:
                tier = strategy.route
                step("route", tier=tier, reason="This strategy always uses the same tier.", scores={})
            tier_first = tier

            # 4. answer, then escalate while confidence is low
            while True:
                call = self.answer_call(tier, query, contexts, "escalation" if escalations else "answer")
                calls.append(call)
                answer, conf = call.text, call.confidence
                up = next_tier(tier, getattr(self.router, "tiers", TIERS)) if strategy.escalate else None
                threshold = self.params.confidence.get(tier) if up else None
                low = threshold is not None and conf < threshold
                step("answer", tier=tier, model=call.slot.model_id, answer=answer, confidence=conf,
                     threshold=threshold, escalate_to=up if low else None, from_cache=call.from_cache)
                if not low:
                    break
                tier, escalations = up, escalations + 1
        except NoModelConfigured as e:
            status, tier, tier_first = "no_model", None, None
            step("no_model", tier=e.tier, message=f"No model configured for the {e.tier} slot.")

        local_s = None
        if self.gateway.mode != "replay":
            local_s = time.perf_counter() - started - (self.gateway.spent_s - spent)
        row = self._totals(calls, stages, local_s)
        row.update({
            "source": source, "strategy": strategy.name, "dataset": self.retriever.dataset, "qid": qid, "query": query,
            "answer": answer, "status": status, "complexity": cls.complexity if cls else None,
            "retrieval_dependence": cls.retrieval_dependence if cls else None, "classifier": cls.kind if cls else None,
            "retrieved": int(retrieved), "hyde": int(hyde_used), "hyde_reason": hyde_why if hyde_used else None,
            "tier_first": tier_first, "tier_final": tier, "escalations": escalations, "confidence": conf,
            "em": metrics.exact_match(answer, gold) if gold is not None and answer is not None else None,
            "f1": metrics.f1(answer, gold) if gold is not None and answer is not None else None,
            "relevance": None, "models_fp": self.cfg.models_fingerprint() if self.cfg.tiers_ready else None,
            "trace": trace})
        step("totals", **{k: row[k] for k in ("local_wh", "local_label", "api_wh", "api_wh_min", "api_wh_max", "local_gco2",
                                              "api_gco2", "api_embodied_gco2", "latency_s", "ref_cost", "actual_cost")},
             stages=stages, calls=[c.row() for c in calls])
        if log:
            row["id"] = self.db.log_query(row, [c.row() for c in calls])
            emit({"step": "logged", "id": row["id"], "status": status})
        return Outcome(row, calls, contexts, trace)

    def _totals(self, calls: list, stages: list[str], local_s: float | None) -> dict:
        """Adds up every attempt. A missing part makes the total None: a partial sum would look like a real total."""
        def total(values):
            values = list(values)
            return None if any(v is None for v in values) else sum(values)

        hosted = [c for c in calls if c.slot.runs_on == "api"]
        own = [c for c in calls if c.slot.runs_on == "local"]
        scale = self.params.energy_scale

        def api(key):
            return total(None if c.energy is None else c.energy[key] * scale[c.tier] for c in hosted)

        stage_wh, stage_s = self.profile.total(stages)
        local_wh = total([stage_wh, *(c.local_wh for c in own)])
        model_s = sum(c.latency_s for c in calls)
        # Live: real local time. Replay: the profiled time per stage, because nothing is recomputed.
        latency = model_s + (local_s if local_s is not None else stage_s or 0.0)
        return {"local_wh": local_wh, "local_label": self.profile.label(), "local_gco2": local_gco2(self.cfg, local_wh),
                "api_wh": api("api_wh"), "api_wh_min": api("api_wh_min"), "api_wh_max": api("api_wh_max"),
                "api_gco2": api("api_gco2"), "api_embodied_gco2": api("api_embodied_gco2"), "latency_s": latency,
                "ref_cost": total(c.ref_cost for c in calls), "actual_cost": sum(c.actual_cost for c in calls)}
