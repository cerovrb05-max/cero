"""Adapter for any server with an OpenAI-style POST /chat/completions endpoint."""
from __future__ import annotations

import time

import httpx

from .base import Adapter, ModelError, ModelResult, RateLimited, TemporaryError


def _seconds(value: str | None) -> float | None:
    try:
        return max(0.0, float(value))
    except (TypeError, ValueError):
        return None


def _answer_tokens(content: list[dict] | None) -> list[dict]:
    """Drops thinking tokens, so confidence is about the answer. Servers list them first, closed by </think>."""
    content = content or []
    ends = [i for i, t in enumerate(content) if t.get("token", "").strip() == "</think>"]
    return content[ends[-1] + 1:] if ends else content


class OpenAICompatible(Adapter):
    transport: httpx.BaseTransport | None = None  # tests plug in a fake server here

    def complete(self, slot, api_key, messages, params, timeout_s) -> ModelResult:
        params = dict(params)
        extra = params.pop("extra", None) or {}
        body = {"model": slot.model_id, "messages": messages, "logprobs": True, **params, **extra}
        headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
        start = time.perf_counter()
        try:
            with httpx.Client(timeout=timeout_s, transport=self.transport) as client:
                r = client.post(f"{slot.base_url}/chat/completions", json=body, headers=headers)
        except httpx.TransportError as e:
            raise TemporaryError(f"{type(e).__name__} from {slot.base_url}") from e
        latency = time.perf_counter() - start

        if r.status_code == 429:
            raise RateLimited(_seconds(r.headers.get("retry-after")))
        if r.status_code >= 500:
            raise TemporaryError(f"HTTP {r.status_code} from {slot.base_url}")
        if r.status_code >= 400:
            raise ModelError(f"{slot.name} model {slot.model_id}: HTTP {r.status_code}: {r.text[:300]}")
        try:
            data = r.json()
            choice = data["choices"][0]
            text = choice["message"].get("content") or ""
            usage = data["usage"]
            tokens_in, tokens_out = int(usage["prompt_tokens"]), int(usage["completion_tokens"])
        except (ValueError, KeyError, IndexError, TypeError) as e:
            raise ModelError(f"{slot.name} model {slot.model_id}: reply had no answer or token counts ({e!r})") from e
        content = _answer_tokens((choice.get("logprobs") or {}).get("content"))
        details = usage.get("completion_tokens_details") or {}
        return ModelResult(
            text=text.strip(), input_tokens=tokens_in, output_tokens=tokens_out,
            logprobs=[float(t["logprob"]) for t in content] if content else None,
            latency_s=latency, reasoning_tokens=int(details.get("reasoning_tokens") or 0),
        )
