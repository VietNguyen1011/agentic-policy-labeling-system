"""The real LiteLLM client on a failing provider call.

Pipeline tests inject FakeLLM, so this is the test that runs LiteLLM's own error path:
a failed call is retried (LiteLLM needs `tenacity` for that) and then surfaces as LLMError,
which the labeling service records as status=FAILED. No network: LiteLLM's `mock_response`
raises the provider error locally.
"""

from __future__ import annotations

import pytest

from app.agent.llm import LiteLLMClient, LLMError, LLMRequest, Pricing
from app.agent.types import ModelConfig


def test_failed_provider_call_is_retried_then_reported_as_llm_error():
    client = LiteLLMClient(Pricing(), num_retries=1, timeout_s=5)
    request = LLMRequest(
        model_cfg=ModelConfig(
            model="anthropic/test-model",
            params={"mock_response": Exception("provider unavailable")},
        ),
        system="system prompt",
        messages=[{"role": "user", "content": "posting text"}],
        json_schema={"type": "object"},
    )

    with pytest.raises(LLMError) as exc:
        client.complete(request)

    message = str(exc.value)
    assert "tenacity" not in message  # the retry path itself must work
    assert "provider unavailable" in message
