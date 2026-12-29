"""The one interface every model provider implements. A new kind of provider needs one new file like
openai_compatible.py plus one line in ADAPTERS below."""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass


@dataclass
class ModelResult:
    text: str
    input_tokens: int
    output_tokens: int            # includes hidden reasoning tokens when the provider reports them
    logprobs: list[float] | None  # one per answer token, None if the provider returned none
    latency_s: float              # request time only, never rate-limit waits
    reasoning_tokens: int = 0


class ModelError(Exception):
    """The model did not give a usable answer. The run must stop, never swap the model."""


class RateLimited(Exception):
    def __init__(self, retry_after: float | None = None):
        super().__init__("rate limited")
        self.retry_after = retry_after


class TemporaryError(Exception):
    """Timeouts and 5xx: worth retrying a few times."""


class Adapter(ABC):
    @abstractmethod
    def complete(self, slot, api_key: str | None, messages: list[dict], params: dict, timeout_s: float) -> ModelResult:
        ...


def get_adapter(provider: str) -> Adapter:
    from .openai_compatible import OpenAICompatible
    ADAPTERS = {"openai_compatible": OpenAICompatible}
    if provider not in ADAPTERS:
        raise ModelError(f"Unknown provider type {provider!r}. Known: {', '.join(ADAPTERS)}")
    return ADAPTERS[provider]()
