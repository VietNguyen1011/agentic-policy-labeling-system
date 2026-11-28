"""OpenTelemetry setup: one trace per posting, API -> queue -> worker -> pipeline steps -> LLM HTTP.

* No exporter unless OTEL_EXPORTER_OTLP_ENDPOINT is set (zero cost by default). Trace ids
  are still generated, so every label row gets a trace_id either way.
* Auto-instrumentation: FastAPI, SQLAlchemy, Celery (W3C traceparent in task headers),
  Redis, httpx (LiteLLM's HTTP client).
* `OTelAgentTracer` adapts OTel to the agent's tracing seam (agent/tracing.py), so the agent
  library stays free of OTel setup code.
* Attributes: ids, versions, labels, tokens, costs. Never posting text or prompts.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

from opentelemetry import trace
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor

from app.core.config import get_settings

_configured = False


def setup_telemetry(service_name: str | None = None) -> None:
    """Install the global tracer provider once per process."""
    global _configured
    if _configured:
        return
    settings = get_settings()
    provider = TracerProvider(
        resource=Resource.create({"service.name": service_name or settings.otel_service_name})
    )
    if settings.otel_exporter_otlp_endpoint:
        from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import OTLPSpanExporter

        provider.add_span_processor(
            BatchSpanProcessor(
                OTLPSpanExporter(endpoint=settings.otel_exporter_otlp_endpoint, insecure=True)
            )
        )
    trace.set_tracer_provider(provider)
    _configured = True


def instrument_common(engine: Any | None = None) -> None:
    """Instrumentation shared by the API and the workers."""
    from opentelemetry.instrumentation.httpx import HTTPXClientInstrumentor
    from opentelemetry.instrumentation.redis import RedisInstrumentor
    from opentelemetry.instrumentation.sqlalchemy import SQLAlchemyInstrumentor

    if engine is not None:
        SQLAlchemyInstrumentor().instrument(engine=engine)
    RedisInstrumentor().instrument()
    HTTPXClientInstrumentor().instrument()


def instrument_celery() -> None:
    from opentelemetry.instrumentation.celery import CeleryInstrumentor

    CeleryInstrumentor().instrument()


def current_trace_id() -> str | None:
    context = trace.get_current_span().get_span_context()
    return format(context.trace_id, "032x") if context.is_valid else None


class _SpanAdapter:
    def __init__(self, span: trace.Span) -> None:
        self._span = span

    def set_attribute(self, key: str, value: Any) -> None:
        if isinstance(value, str | bool | int | float):
            self._span.set_attribute(key, value)

    def record_exception(self, exc: BaseException) -> None:
        # start_as_current_span already records the exception and sets ERROR status
        return None


class OTelAgentTracer:
    """Implements the agent's Tracer protocol on top of OpenTelemetry."""

    def __init__(self, tracer: trace.Tracer | None = None) -> None:
        self._tracer = tracer or trace.get_tracer("labeler.agent")

    @contextmanager
    def start_span(self, name: str, attributes: dict[str, Any]) -> Iterator[_SpanAdapter]:
        clean = {k: v for k, v in attributes.items() if isinstance(v, str | bool | int | float)}
        with self._tracer.start_as_current_span(name, attributes=clean) as span:
            yield _SpanAdapter(span)
