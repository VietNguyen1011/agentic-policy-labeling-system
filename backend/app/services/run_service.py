"""Labeling runs: a set of postings labeled under one policy version and profile, with progress.

Kinds map to queues so bulk work can never starve realtime traffic (the local analogue of
separate SQS queues + consumers): realtime -> `realtime`; batch/eval/dry_run -> `batch`;
backfill -> `backfill`.
"""

from __future__ import annotations

from datetime import UTC, datetime

from opentelemetry import context as otel_context
from opentelemetry import trace
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.db import session_scope
from app.core.logging import get_logger
from app.models import LabelingRun

log = get_logger(__name__)

QUEUE_BY_KIND = {
    "realtime": "realtime",
    "batch": "batch",
    "eval": "batch",
    "dry_run": "batch",
    "backfill": "backfill",
}


def create_run(
    session: Session,
    kind: str,
    policy_version_id: int,
    model_profile: str,
    job_ids: list[str],
    params: dict | None = None,
) -> LabelingRun:
    run = LabelingRun(
        kind=kind,
        policy_version_id=policy_version_id,
        model_profile=model_profile,
        params={**(params or {}), "job_ids": job_ids},
        status="queued",
        total=len(job_ids),
    )
    session.add(run)
    session.flush()
    return run


def dispatch_run(run_id: int) -> None:
    """Enqueue the run expander. Call after the run row is committed."""
    from app.workers.tasks import start_run

    start_run.apply_async(args=[run_id], queue="batch")


def expand_run(run_id: int) -> int:
    """Turn a run into one task per posting. Each posting gets its own trace, linked to the run."""
    from app.workers.tasks import label_posting, relabel_posting

    with session_scope() as session:
        run = session.get(LabelingRun, run_id)
        if run is None:
            raise LookupError(f"run {run_id} not found")
        job_ids: list[str] = list(run.params.get("job_ids", []))
        force = bool(run.params.get("force", False))
        strategy = run.params.get("strategy")
        queue = QUEUE_BY_KIND[run.kind]
        run.status = "running" if job_ids else "done"
        if not job_ids:
            run.finished_at = datetime.now(UTC)
        policy_version_id, model_profile = run.policy_version_id, run.model_profile

    run_context = trace.get_current_span().get_span_context()
    link = (
        {
            "trace_id": format(run_context.trace_id, "032x"),
            "span_id": format(run_context.span_id, "016x"),
        }
        if run_context.is_valid
        else None
    )
    for job_id in job_ids:
        # Detach from the run's trace so a large backfill is not one giant trace;
        # the task links back to the run span instead.
        token = otel_context.attach(otel_context.Context())
        try:
            if strategy:
                relabel_posting.apply_async(
                    kwargs={"job_id": job_id, "run_id": run_id, "link": link}, queue=queue
                )
            else:
                label_posting.apply_async(
                    kwargs={
                        "job_id": job_id,
                        "policy_version_id": policy_version_id,
                        "model_profile": model_profile,
                        "run_id": run_id,
                        "force": force,
                        "link": link,
                    },
                    queue=queue,
                )
        finally:
            otel_context.detach(token)
    log.info("run.expanded", run_id=run_id, total=len(job_ids), queue=queue, strategy=strategy)
    return len(job_ids)


def list_runs(session: Session, limit: int = 50, kind: str | None = None) -> list[LabelingRun]:
    query = select(LabelingRun).order_by(LabelingRun.id.desc()).limit(limit)
    if kind:
        query = query.where(LabelingRun.kind == kind)
    return list(session.scalars(query))
