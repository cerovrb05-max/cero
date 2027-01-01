"""Every model call goes through here: cache, request rate, retries, energy, cost and spending guard."""
from __future__ import annotations

import json
import threading
import time
from dataclasses import dataclass

from .config import Config, Slot, digest
from .db import DB, now
from .energy import LocalProfile, api_energy
from .models.base import ModelError, RateLimited, TemporaryError, get_adapter


class NoModelConfigured(Exception):
    def __init__(self, tier: str):
        super().__init__(f"No model configured for the {tier} slot")
        self.tier = tier


class CacheMiss(Exception):
    """Replay needed a response that was never collected."""


class LogprobsMissing(ModelError):
    pass


@dataclass
class Call:
    purpose: str
    tier: str
    slot: Slot
    text: str
    input_tokens: int
    output_tokens: int
    logprobs: list[float] | None
    latency_s: float
    from_cache: bool
    energy: dict | None          # EcoLogits estimate, only for hosted models
    local_wh: float | None       # CodeCarbon batch average, only for models on this machine
    ref_cost: float | None
    actual_cost: float

    @property
    def confidence(self) -> float | None:
        """Mean log-probability of the answer tokens."""
        return sum(self.logprobs) / len(self.logprobs) if self.logprobs else None

    def row(self) -> dict:
        e = self.energy or {}
        return {
            "purpose": self.purpose, "tier": self.tier, "provider": self.slot.provider,
            "model_id": self.slot.model_id, "runs_on": self.slot.runs_on, "from_cache": int(self.from_cache),
            "input_tokens": self.input_tokens, "output_tokens": self.output_tokens, "latency_s": self.latency_s,
            "confidence": self.confidence, "api_wh": e.get("api_wh"), "api_wh_min": e.get("api_wh_min"),
            "api_wh_max": e.get("api_wh_max"), "local_wh": self.local_wh, "api_gco2": e.get("api_gco2"),
            "api_embodied_gco2": e.get("api_embodied_gco2"), "ref_cost": self.ref_cost,
            "actual_cost": self.actual_cost}


class Gateway:
    """mode: "live" uses the cache first, then the network. "replay" only ever uses the cache.
    "fresh" ignores cached answers and does not store new ones (live check and local-model profiling)."""

    def __init__(self, cfg: Config, db: DB, mode: str = "live", on_wait=None, max_retries: int | None = None):
        assert mode in ("live", "replay", "fresh")
        self.cfg, self.db, self.mode, self.on_wait = cfg, db, mode, on_wait
        self.max_retries = cfg["requests"]["max_retries"] if max_retries is None else max_retries
        self.profile = LocalProfile(db)
        self._memo: dict[str, dict] = {}
        self._lock = threading.Lock()
        self._last_request = 0.0
        self.spent_s = 0.0  # time inside model calls, waits included, so callers can subtract it from local time

    def available(self, tier: str) -> bool:
        return self.cfg.slots[tier].filled

    def key(self, slot: Slot, messages: list[dict], params: dict) -> str:
        return digest({**slot.identity(), "messages": messages, "params": params})

    def _params(self, slot: Slot, max_tokens: int) -> dict:
        return {**slot.generation, "max_tokens": max_tokens}

    def cached(self, tier: str, messages: list[dict], max_tokens: int) -> dict | None:
        slot = self.cfg.slots[tier]
        key = self.key(slot, messages, self._params(slot, max_tokens))
        if key not in self._memo:
            row = self.db.one("SELECT * FROM cache WHERE key = ?", (key,))
            if row is None:
                return None
            row["logprobs"] = json.loads(row["logprobs"]) if row["logprobs"] else None
            self._memo[key] = row
        return self._memo[key]

    def call(self, tier: str, messages: list[dict], purpose: str, max_tokens: int, need_logprobs: bool = False) -> Call:
        slot = self.cfg.slots[tier]
        if not slot.filled:
            raise NoModelConfigured(tier)
        row = None if self.mode == "fresh" else self.cached(tier, messages, max_tokens)
        hit = row is not None
        if not hit:
            if self.mode == "replay":
                raise CacheMiss(f"{purpose} on {tier}: not in the cache. Run the matching 'collect' command first.")
            start = time.perf_counter()
            try:
                row = self._request(slot, messages, self._params(slot, max_tokens))
            finally:
                self.spent_s += time.perf_counter() - start
        if need_logprobs and not row["logprobs"]:
            raise LogprobsMissing(f"{slot.name} model {slot.model_id} returned no log-probabilities. "
                                  "CERO's confidence step needs them, so the run stopped.")
        tin, tout = row["input_tokens"], row["output_tokens"]
        ref = slot.reference_cost(tin, tout)
        paid = bool(slot.price.get("paid")) and not hit
        hosted = slot.runs_on == "api"
        per_token = self.profile.stages.get(f"model:{slot.name}:{slot.model_id}")
        return Call(
            purpose=purpose, tier=tier, slot=slot, text=row["text"], input_tokens=tin, output_tokens=tout,
            logprobs=row["logprobs"], latency_s=row["latency_s"], from_cache=hit,
            energy=api_energy(self.cfg, slot, tout) if hosted else None,
            local_wh=per_token["wh_per_unit"] * tout if per_token and not hosted else None,
            ref_cost=ref, actual_cost=(ref or 0.0) if paid else 0.0)

    def _request(self, slot: Slot, messages: list[dict], params: dict) -> dict:
        if slot.price.get("paid") and not self.cfg["budget"]["allow_paid_calls"]:
            raise ModelError(f"The {slot.name} slot is marked paid, and budget.allow_paid_calls is false. Nothing was sent.")
        if slot.api_key_env and not self.cfg.api_key(slot) and slot.runs_on == "api":
            raise ModelError(f"No API key: set {slot.api_key_env} in .env for the {slot.name} slot.")
        r, adapter = self.cfg["requests"], get_adapter(slot.provider)
        waited, delay, last = 0.0, r["backoff_start_s"], ""
        for attempt in range(self.max_retries + 1):
            waited += self._pace(slot)
            try:
                res = adapter.complete(slot, self.cfg.api_key(slot), messages, params, r["timeout_s"])
                break
            except RateLimited as e:
                last, pause = "rate limited (HTTP 429)", min(e.retry_after or delay, r["backoff_max_s"])
            except TemporaryError as e:
                last, pause = str(e), delay
            if attempt == self.max_retries:
                raise ModelError(f"{slot.name} model {slot.model_id} stopped responding after "
                                 f"{attempt + 1} tries: {last}. The run is stopped; it can be resumed.")
            if self.on_wait:
                self.on_wait(last, pause)
            time.sleep(pause)
            waited += pause
            delay = min(delay * 2, r["backoff_max_s"])
        row = {"key": self.key(slot, messages, params), **slot.identity(),
               "request": json.dumps({"messages": messages, "params": params}, ensure_ascii=False),
               "text": res.text, "input_tokens": res.input_tokens, "output_tokens": res.output_tokens,
               "logprobs": json.dumps(res.logprobs) if res.logprobs else None, "latency_s": res.latency_s,
               "wait_s": waited, "created_at": now()}
        if self.mode != "fresh":
            self.db.insert("cache", row, "INSERT OR REPLACE")
        return {**row, "logprobs": res.logprobs}

    def _pace(self, slot: Slot) -> float:
        """Spaces requests evenly to stay under requests.per_minute. Local models are not paced."""
        if slot.runs_on == "local":
            return 0.0
        with self._lock:
            gap = 60.0 / self.cfg["requests"]["per_minute"]
            wait = max(0.0, self._last_request + gap - time.monotonic())
            self._last_request = time.monotonic() + wait
        time.sleep(wait)
        return wait
