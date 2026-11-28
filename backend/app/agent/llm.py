"""LLM access behind a tiny protocol, so the pipeline never imports a provider SDK.

`LiteLLMClient` talks to any provider LiteLLM supports (Anthropic, OpenAI, Gemini,
Bedrock, Ollama, ...). `FakeLLM` (agent/fake_llm.py) returns scripted answers for tests and
the offline demo. Both return the same `LLMResponse` with token usage and cost.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Protocol

from app.agent.types import ModelConfig


class LLMError(Exception):
    """The provider call failed after retries and fallbacks (a system error, not a label)."""


@dataclass
class LLMRequest:
    model_cfg: ModelConfig
    system: str
    messages: list[dict]  # user / assistant turns after the system prompt
    json_schema: dict
    schema_name: str = "policy_assessment"
    job_id: str = ""  # used by FakeLLM scripts and for logs; never sent to the provider


@dataclass
class LLMResponse:
    content: str
    model: str
    input_tokens: int = 0  # all prompt tokens, including cached ones
    output_tokens: int = 0
    cached_tokens: int = 0  # cache reads
    cache_write_tokens: int = 0
    cost_usd: float = 0.0
    latency_ms: int = 0
    finish_reason: str | None = None


class LLMClient(Protocol):
    def complete(self, request: LLMRequest) -> LLMResponse: ...


# --------------------------------------------------------------------------- pricing


@dataclass
class Pricing:
    """USD per 1M tokens per model id (config/pricing.yaml)."""

    table: dict[str, dict[str, float]] = field(default_factory=dict)

    def cost(
        self,
        model: str,
        input_tokens: int,
        output_tokens: int,
        cached_tokens: int = 0,
        cache_write_tokens: int = 0,
    ) -> float | None:
        prices = self.table.get(model)
        if prices is None:
            return None
        uncached = max(0, input_tokens - cached_tokens - cache_write_tokens)
        total = (
            uncached * prices.get("input_per_m", 0.0)
            + cached_tokens * prices.get("cached_input_per_m", prices.get("input_per_m", 0.0))
            + cache_write_tokens * prices.get("cache_write_per_m", prices.get("input_per_m", 0.0))
            + output_tokens * prices.get("output_per_m", 0.0)
        ) / 1_000_000
        return round(total, 8)


# --------------------------------------------------------------------------- LiteLLM


def _usage_int(usage: object, name: str) -> int:
    value = getattr(usage, name, None)
    return int(value) if isinstance(value, int | float) else 0


class LiteLLMClient:
    def __init__(
        self,
        pricing: Pricing,
        num_retries: int = 3,
        timeout_s: float = 90.0,
        ollama_api_base: str | None = None,
    ) -> None:
        self.pricing = pricing
        self.num_retries = num_retries
        self.timeout_s = timeout_s
        self.ollama_api_base = ollama_api_base

    def complete(self, request: LLMRequest) -> LLMResponse:
        """Try the primary model (LiteLLM retries 429/5xx with backoff), then each fallback."""
        models = [request.model_cfg.model, *request.model_cfg.fallbacks]
        errors: list[str] = []
        for model in models:
            try:
                return self._call(model, request)
            except (
                Exception
            ) as exc:  # provider SDK errors are many types; all mean "this model failed"
                errors.append(f"{model}: {type(exc).__name__}: {str(exc)[:300]}")
        raise LLMError("; ".join(errors))

    def _system_message(self, request: LLMRequest) -> dict:
        if request.model_cfg.prompt_cache:
            # Anthropic-style cache breakpoint on the stable policy prefix.
            return {
                "role": "system",
                "content": [
                    {"type": "text", "text": request.system, "cache_control": {"type": "ephemeral"}}
                ],
            }
        return {"role": "system", "content": request.system}

    def _call(self, model: str, request: LLMRequest) -> LLMResponse:
        import litellm  # imported lazily: tests with FakeLLM never load it

        cfg = request.model_cfg
        kwargs: dict = {
            "model": model,
            "messages": [self._system_message(request), *request.messages],
            "max_tokens": cfg.max_tokens,
            "response_format": {
                "type": "json_schema",
                "json_schema": {
                    "name": request.schema_name,
                    "schema": request.json_schema,
                    "strict": True,
                },
            },
            "num_retries": self.num_retries,
            "timeout": cfg.timeout_s or self.timeout_s,
            **cfg.params,
        }
        if cfg.temperature is not None:
            kwargs["temperature"] = cfg.temperature
        if model.startswith("ollama") and self.ollama_api_base:
            kwargs["api_base"] = self.ollama_api_base

        started = time.perf_counter()
        response = litellm.completion(**kwargs)
        latency_ms = int((time.perf_counter() - started) * 1000)

        choice = response.choices[0]
        content = choice.message.content or ""
        usage = response.usage
        input_tokens = _usage_int(usage, "prompt_tokens")
        output_tokens = _usage_int(usage, "completion_tokens")
        cached = _usage_int(usage, "cache_read_input_tokens")
        if not cached:
            details = getattr(usage, "prompt_tokens_details", None)
            cached = _usage_int(details, "cached_tokens") if details else 0
        cache_write = _usage_int(usage, "cache_creation_input_tokens")

        cost = self.pricing.cost(model, input_tokens, output_tokens, cached, cache_write)
        if cost is None:
            try:
                cost = float(litellm.completion_cost(completion_response=response))
            except Exception:
                cost = 0.0

        return LLMResponse(
            content=content,
            model=model,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            cached_tokens=cached,
            cache_write_tokens=cache_write,
            cost_usd=cost,
            latency_ms=latency_ms,
            finish_reason=getattr(choice, "finish_reason", None),
        )
