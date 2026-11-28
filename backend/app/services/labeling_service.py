"""Runs the agent for one posting and persists the result. Called by the Celery task.

Flow (SPEC §8.2): idempotency check -> PENDING row -> pipeline.label (outside any DB
transaction: LLM calls are slow) -> write DONE/FAILED -> bump run counters -> DLQ on failure.
"""

from __future__ import annotations

from datetime import UTC, datetime

from opentelemetry import trace
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.agent import pipeline
from app.agent.types import AgentResult, EvidenceSpan, SectionResult, TraceStep, Usage
from app.agent.types import Posting as AgentPosting
from app.core.db import session_scope
from app.core.logging import get_logger
from app.core.telemetry import OTelAgentTracer, current_trace_id
from app.models import Label, LabelingRun, PolicyVersion, Posting
from app.services import runtime

log = get_logger(__name__)


def to_agent_posting(row: Posting) -> AgentPosting:
    return AgentPosting(
        job_id=row.job_id,
        **{
            name: getattr(row, name)
            for name in AgentPosting.model_fields
            if name != "job_id" and hasattr(row, name)
        },
    )


def span_links(link: dict | None) -> list[trace.Link]:
    """A span link back to the run's root span (batch/backfill items get their own traces)."""
    if not link:
        return []
    try:
        context = trace.SpanContext(
            trace_id=int(link["trace_id"], 16),
            span_id=int(link["span_id"], 16),
            is_remote=True,
            trace_flags=trace.TraceFlags(trace.TraceFlags.SAMPLED),
        )
    except (KeyError, ValueError):
        return []
    return [trace.Link(context)]


def find_done_label(
    session: Session, job_id: str, policy_version_id: int, model_profile: str
) -> Label | None:
    return session.scalar(
        select(Label)
        .where(
            Label.job_id == job_id,
            Label.policy_version_id == policy_version_id,
            Label.model_profile == model_profile,
            Label.status == "DONE",
        )
        .order_by(Label.created_at.desc())
        .limit(1)
    )


def create_pending_label(
    session: Session,
    job_id: str,
    policy_version_id: int,
    model_profile: str,
    run_id: int | None = None,
) -> Label:
    row = Label(
        job_id=job_id,
        policy_version_id=policy_version_id,
        model_profile=model_profile,
        run_id=run_id,
        status="PENDING",
        enqueued_at=datetime.now(UTC),
    )
    session.add(row)
    session.flush()
    return row


def write_result(row: Label, result: AgentResult, trace_id: str | None) -> None:
    row.status = result.status
    row.label = result.label
    row.policy_sections = result.policy_sections
    row.evidence_spans = [s.model_dump() for s in result.evidence_spans]
    row.section_results = [s.model_dump() for s in result.section_results]
    row.guidance_applied = result.guidance_applied
    row.rationale = result.rationale or None
    row.confidence = result.confidence
    row.tier_used = result.tier_used
    row.tier1_label = result.tier1_label
    row.models_used = result.models_used
    row.input_tokens = result.usage.input_tokens
    row.output_tokens = result.usage.output_tokens
    row.cached_tokens = result.usage.cached_tokens
    row.cost_usd = result.usage.cost_usd
    row.latency_ms = result.latency_ms
    row.trace = [s.model_dump() for s in result.trace]
    row.trace_id = trace_id
    row.baseline_p = result.baseline_p
    row.escalation_reason = result.escalation_reason
    row.error = result.error


def bump_run(session: Session, run_id: int, ok: bool) -> None:
    """Atomic counter increment; closes the run when every task has reported."""
    column = LabelingRun.done if ok else LabelingRun.failed
    done, failed, total = session.execute(
        update(LabelingRun)
        .where(LabelingRun.id == run_id)
        .values({column: column + 1, "status": "running"})
        .returning(LabelingRun.done, LabelingRun.failed, LabelingRun.total)
    ).one()
    if done + failed >= total:
        session.execute(
            update(LabelingRun)
            .where(LabelingRun.id == run_id)
            .values(
                status="done" if done > 0 or total == 0 else "failed", finished_at=datetime.now(UTC)
            )
        )


def push_dlq(job_id: str, label_id: int, error: str) -> None:
    """Best-effort dead-letter list in Redis for failed labels (inspect with LRANGE dlq 0 -1)."""
    try:
        import json

        import redis

        from app.core.config import get_settings

        client = redis.Redis.from_url(get_settings().redis_url, socket_timeout=2)
        client.lpush(
            "dlq", json.dumps({"job_id": job_id, "label_id": label_id, "error": error[:500]})
        )
    except Exception as exc:  # the DB row already records the failure
        log.warning("dlq.push_failed", job_id=job_id, error=type(exc).__name__)


def label_one(
    job_id: str,
    policy_version_id: int,
    model_profile: str,
    run_id: int | None = None,
    label_id: int | None = None,
    force: bool = False,
    link: dict | None = None,
) -> int:
    """Label one posting. Returns the label row id. Idempotent on (job, version, profile).

    `link` ({trace_id, span_id} hex) links this posting's trace to the run that spawned it.
    """
    with session_scope() as session:
        if not force and label_id is None:
            existing = find_done_label(session, job_id, policy_version_id, model_profile)
            if existing is not None:
                if run_id is not None:
                    bump_run(session, run_id, ok=True)
                log.info("label.idempotent_hit", job_id=job_id, label_id=existing.id)
                return existing.id

        row = session.get(Label, label_id) if label_id else None
        if row is None:
            row = create_pending_label(session, job_id, policy_version_id, model_profile, run_id)
        started_at = datetime.now(UTC)
        queue_ms = (
            int((started_at - row.enqueued_at).total_seconds() * 1000) if row.enqueued_at else None
        )
        row.queue_ms = queue_ms
        label_row_id = row.id

        posting_row = session.get(Posting, job_id)
        if posting_row is None:
            raise LookupError(f"posting {job_id} not found")
        posting = to_agent_posting(posting_row)
        policy = runtime.policy_doc(session, policy_version_id)
        version_row = session.get(PolicyVersion, policy_version_id)
        if policy.version is None and version_row is not None:
            policy = policy.model_copy(
                update={"version": version_row.version or f"draft-{version_row.id}"}
            )

    profile = runtime.get_profile(model_profile)
    span_attributes = {
        "job_id": job_id,
        "policy.version": policy.version or "draft",
        "model.profile": model_profile,
        "label.id": label_row_id,
    }
    tracer = trace.get_tracer("labeler.service")
    with tracer.start_as_current_span(
        "labeling.label_one", attributes=span_attributes, links=span_links(link)
    ) as span:
        trace_id = current_trace_id()
        try:
            result = pipeline.label(
                posting,
                policy,
                profile,
                runtime.llm_for(profile),
                runtime.pipeline_config(),
                baseline=runtime.baseline_scorer(),
                tracer=OTelAgentTracer(),
            )
        except Exception as exc:  # a bug, not a model answer: FAILED, never NEEDS_REVIEW
            log.exception("label.crashed", job_id=job_id)
            result = AgentResult(
                job_id=job_id,
                label=None,
                status="FAILED",
                policy_version=policy.version or "draft",
                model_profile=model_profile,
                error=f"{type(exc).__name__}: {exc}",
            )
        span.set_attribute("agent.status", result.status)
        if result.label:
            span.set_attribute("agent.label", result.label)

    with session_scope() as session:
        row = session.get(Label, label_row_id)
        write_result(row, result, trace_id)
        if run_id is not None:
            bump_run(session, run_id, ok=result.status == "DONE")

    log.info(
        "label.done",
        job_id=job_id,
        label_id=label_row_id,
        status=result.status,
        label=result.label,
        tier=result.tier_used,
        policy_version=result.policy_version,
        profile=model_profile,
        cost_usd=result.usage.cost_usd,
        latency_ms=result.latency_ms,
    )
    if result.status == "FAILED":
        push_dlq(job_id, label_row_id, result.error or "")
    return label_row_id


def to_agent_result(row: Label, policy_version: str) -> AgentResult:
    """Rebuild the API output contract from a stored label row."""
    spans = [EvidenceSpan.model_validate(s) for s in (row.evidence_spans or [])]
    return AgentResult(
        job_id=row.job_id,
        label=row.label,  # type: ignore[arg-type]
        policy_sections=list(row.policy_sections or []),
        evidence=[s.text for s in spans],
        rationale=row.rationale or "",
        confidence=row.confidence,
        policy_version=policy_version,
        evidence_spans=spans,
        section_results=[SectionResult.model_validate(s) for s in (row.section_results or [])],
        guidance_applied=list(row.guidance_applied or []),
        model_profile=row.model_profile,
        tier_used=row.tier_used,
        models_used=list(row.models_used or []),
        tier1_label=row.tier1_label,  # type: ignore[arg-type]
        usage=Usage(
            input_tokens=row.input_tokens or 0,
            output_tokens=row.output_tokens or 0,
            cached_tokens=row.cached_tokens or 0,
            cost_usd=float(row.cost_usd or 0.0),
        ),
        latency_ms=row.latency_ms or 0,
        status="FAILED" if row.status == "FAILED" else "DONE",
        baseline_p=row.baseline_p,
        escalation_reason=row.escalation_reason,
        error=row.error,
        trace=[TraceStep.model_validate(s) for s in (row.trace or [])],
    )
