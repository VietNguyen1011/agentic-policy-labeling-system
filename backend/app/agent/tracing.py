"""Tracing seam for the agent.

The agent is a pure library, so it does not set up OpenTelemetry. It accepts any object
with `start_span(name, attributes)` (a context manager). The default is a no-op; the app
passes an OpenTelemetry adapter (app/core/telemetry.py). Each pipeline step records a
`TraceStep` (stored in the DB) and opens a span with the same name.

Never put posting text or prompts in attributes: ids, versions, labels, tokens, costs only.
"""

from __future__ import annotations

import time
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from typing import Any, Protocol

from app.agent.types import TraceStep, Usage


class SpanHandle(Protocol):
    def set_attribute(self, key: str, value: Any) -> None: ...
    def record_exception(self, exc: BaseException) -> None: ...


class Tracer(Protocol):
    def start_span(
        self, name: str, attributes: dict[str, Any]
    ) -> Any:  # ContextManager[SpanHandle]
        ...


class _NoopSpan:
    def set_attribute(self, key: str, value: Any) -> None:
        return None

    def record_exception(self, exc: BaseException) -> None:
        return None


class NoopTracer:
    @contextmanager
    def start_span(self, name: str, attributes: dict[str, Any]) -> Iterator[_NoopSpan]:
        yield _NoopSpan()


class StepHandle:
    """What a pipeline step can write to while it runs."""

    def __init__(self, step: TraceStep, span: SpanHandle) -> None:
        self.step = step
        self.span = span

    def output(self, summary: str) -> None:
        self.step.output_summary = summary[:500]

    def usage(self, usage: Usage) -> None:
        self.step.tokens_in += usage.input_tokens
        self.step.tokens_out += usage.output_tokens
        self.step.cost_usd = round(self.step.cost_usd + usage.cost_usd, 8)
        self.span.set_attribute("gen_ai.usage.input_tokens", self.step.tokens_in)
        self.span.set_attribute("gen_ai.usage.output_tokens", self.step.tokens_out)
        self.span.set_attribute("llm.cost_usd", self.step.cost_usd)

    def attr(self, key: str, value: Any) -> None:
        if value is not None:
            self.span.set_attribute(key, value)


class StepRecorder:
    def __init__(self, tracer: Tracer | None, base_attributes: dict[str, Any]) -> None:
        self.tracer = tracer or NoopTracer()
        self.base_attributes = {k: v for k, v in base_attributes.items() if v is not None}
        self.steps: list[TraceStep] = []

    @contextmanager
    def step(self, name: str, input_summary: str = "", **attributes: Any) -> Iterator[StepHandle]:
        step = TraceStep(
            name=name,
            started_at=datetime.now(UTC).isoformat(timespec="milliseconds"),
            input_summary=input_summary[:500],
        )
        self.steps.append(step)
        attrs = {**self.base_attributes, **{k: v for k, v in attributes.items() if v is not None}}
        started = time.perf_counter()
        with self.tracer.start_span(name, attrs) as span:
            handle = StepHandle(step, span)
            try:
                yield handle
            except Exception as exc:
                step.error = f"{type(exc).__name__}: {str(exc)[:300]}"
                span.record_exception(exc)
                raise
            finally:
                step.duration_ms = int((time.perf_counter() - started) * 1000)
