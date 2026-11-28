"""OpenTelemetry: one span per pipeline step with the required attributes, no posting text,
and trace context carried into Celery task headers."""

from __future__ import annotations

from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from app.agent import pipeline
from app.agent.fake_llm import FakeLLM
from app.core.telemetry import OTelAgentTracer


def run_with_tracer(policy, profile, cfg, posting):
    exporter = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    tracer = OTelAgentTracer(provider.get_tracer("test"))
    result = pipeline.label(
        posting, policy, profile, FakeLLM(), cfg, baseline=lambda _p: 0.2, tracer=tracer
    )
    return result, exporter.get_finished_spans()


def test_one_span_per_step_mirrors_db_trace(policy_v1, profiles, pipeline_cfg, make_posting):
    posting = make_posting(
        "t1", description="Send your bank details to our recruiter on WhatsApp to finish applying."
    )
    result, spans = run_with_tracer(policy_v1, profiles["fake"], pipeline_cfg, posting)
    span_names = [s.name for s in spans]
    step_names = [s.name for s in result.trace]
    assert sorted(span_names) == sorted(step_names)
    for name in (
        "agent.normalize",
        "agent.signals",
        "agent.baseline",
        "agent.tier1_llm",
        "agent.verify_evidence",
        "agent.decide",
        "agent.route",
        "agent.finalize",
    ):
        assert name in span_names


def test_span_attributes(policy_v1, profiles, pipeline_cfg, make_posting):
    posting = make_posting(
        "t2", description="Send your bank details to our recruiter on WhatsApp to finish applying."
    )
    result, spans = run_with_tracer(policy_v1, profiles["fake"], pipeline_cfg, posting)
    by_name = {s.name: s for s in spans}
    llm = by_name["agent.tier1_llm"]
    assert llm.attributes["job_id"] == "t2"
    assert llm.attributes["policy.version"] == "v1"
    assert llm.attributes["model.profile"] == "fake"
    assert llm.attributes["gen_ai.request.model"] == "fake/rules"
    assert llm.attributes["gen_ai.usage.input_tokens"] > 0
    assert "llm.cost_usd" in llm.attributes
    assert by_name["agent.finalize"].attributes["agent.label"] == result.label
    assert "agent.escalation_reason" in by_name["agent.route"].attributes


def test_no_posting_text_in_span_attributes(policy_v1, profiles, pipeline_cfg, make_posting):
    secret = "UNIQUE-POSTING-PHRASE-42 send bank details via WhatsApp"
    posting = make_posting("t3", description=secret)
    _, spans = run_with_tracer(policy_v1, profiles["fake"], pipeline_cfg, posting)
    for span in spans:
        for value in span.attributes.values():
            assert "UNIQUE-POSTING-PHRASE-42" not in str(value)


def test_celery_publish_carries_traceparent():
    """The Celery instrumentation injects W3C traceparent into task headers on publish."""
    from celery.signals import before_task_publish
    from opentelemetry import trace
    from opentelemetry.instrumentation.celery import CeleryInstrumentor

    from app.workers.celery_app import celery_app

    exporter = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    captured: dict = {}

    def capture(headers=None, **_kwargs):
        captured.update(headers or {})

    instrumentor = CeleryInstrumentor()
    instrumentor.instrument(tracer_provider=provider)
    before_task_publish.connect(capture, weak=False)
    eager = celery_app.conf.task_always_eager
    celery_app.conf.task_always_eager = False
    try:
        with provider.get_tracer("test").start_as_current_span("POST /postings"):
            parent = trace.get_current_span().get_span_context()
            with celery_app.connection_for_write("memory://") as conn:
                celery_app.send_task(
                    "label_posting", kwargs={"job_id": "x"}, connection=conn, queue="realtime"
                )
    finally:
        celery_app.conf.task_always_eager = eager
        before_task_publish.disconnect(capture)
        instrumentor.uninstrument()
    assert "traceparent" in captured
    assert format(parent.trace_id, "032x") in captured["traceparent"]
