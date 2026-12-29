"""Loads settings, model slots and secrets. Everything else receives a Config object."""
from __future__ import annotations

import hashlib
import json
import os
from dataclasses import dataclass
from pathlib import Path

import yaml
from dotenv import dotenv_values

TIERS = ("small", "medium", "large")


@dataclass(frozen=True)
class Slot:
    name: str
    provider: str
    base_url: str | None
    model_id: str | None
    api_key_env: str | None
    runs_on: str
    params_total_b: float | None
    params_active_b: float | None
    params_source: str | None
    price: dict
    generation: dict

    @property
    def filled(self) -> bool:
        return bool(self.model_id and self.base_url)

    def missing(self) -> list[str]:
        """Fields still needed before this slot can be used for reported results."""
        out = [f for f in ("base_url", "model_id") if not getattr(self, f)]
        if self.runs_on == "api":
            out += [f for f in ("params_total_b", "params_active_b", "params_source") if not getattr(self, f)]
        if self.has_price and not (self.price.get("source") and self.price.get("date")):
            out.append("price.source and price.date")
        return out

    @property
    def has_price(self) -> bool:
        return self.price.get("input_per_million") is not None and self.price.get("output_per_million") is not None

    def reference_cost(self, input_tokens: int, output_tokens: int) -> float | None:
        if not self.has_price:
            return None
        return (input_tokens * self.price["input_per_million"] + output_tokens * self.price["output_per_million"]) / 1e6

    def identity(self) -> dict:
        """What makes two calls 'the same model'. Used in cache keys and to keep results apart."""
        return {"provider": self.provider, "base_url": self.base_url, "model_id": self.model_id}


class Config:
    def __init__(self, root: Path | str | None = None):
        self.root = Path(root or os.environ.get("CERO_ROOT") or Path(__file__).resolve().parent.parent)
        self.settings = yaml.safe_load((self.root / "config/settings.yaml").read_text(encoding="utf-8"))
        raw = yaml.safe_load((self.root / "config/models.yaml").read_text(encoding="utf-8"))["slots"]
        self.slots = {name: self._slot(name, d or {}) for name, d in raw.items()}
        env_file = self.root / ".env"
        self._env = dotenv_values(env_file, encoding="utf-8") if env_file.exists() else {}

    @staticmethod
    def _slot(name: str, d: dict) -> Slot:
        runs_on = d.get("runs_on") or "api"
        if runs_on not in ("api", "local"):
            raise ValueError(f"models.yaml: {name}.runs_on must be 'api' or 'local', not {runs_on!r}")
        return Slot(
            name=name, provider=d.get("provider") or "openai_compatible",
            base_url=(d.get("base_url") or "").rstrip("/") or None, model_id=d.get("model_id") or None,
            api_key_env=d.get("api_key_env") or None, runs_on=runs_on,
            params_total_b=d.get("params_total_b"), params_active_b=d.get("params_active_b"),
            params_source=d.get("params_source"), price=d.get("price") or {}, generation=d.get("generation") or {},
        )

    def __getitem__(self, key: str):
        return self.settings[key]

    def api_key(self, slot: Slot) -> str | None:
        if not slot.api_key_env:
            return None
        return self._env.get(slot.api_key_env) or os.environ.get(slot.api_key_env) or None

    @property
    def tiers_ready(self) -> bool:
        return all(self.slots[t].filled for t in TIERS)

    def judge_slot(self) -> Slot:
        judge = self.slots.get("judge")
        return judge if judge and judge.filled else self.slots["large"]

    @property
    def judge_is_large(self) -> bool:
        return self.judge_slot().name == "large"

    def models_fingerprint(self) -> str:
        """Changes when any tier's model or its generation settings change, so results never mix."""
        return digest([{**self.slots[t].identity(), "gen": self.slots[t].generation} for t in TIERS])

    # paths
    @property
    def db_path(self) -> Path:
        return self.root / "data/cero.db"

    def path(self, *parts: str) -> Path:
        p = self.root.joinpath(*parts)
        p.parent.mkdir(parents=True, exist_ok=True)
        return p

    def read_json(self, *parts: str):
        p = self.root.joinpath(*parts)
        return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None

    def write_json(self, obj, *parts: str) -> Path:
        p = self.path(*parts)
        p.write_text(json.dumps(obj, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        return p


def digest(obj) -> str:
    return hashlib.sha256(json.dumps(obj, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()[:16]
