"""Re-labeling after a policy change, scoped by a structural diff (see the design document,
section "Re-labeling after a policy change"; the brief asks how existing items are re-labeled).

Strategy per diff (cheapest that is still correct):
  * none          — nothing that affects labels changed
  * decide_only   — only the decision rules changed and/or sections were removed:
                    re-run decide() on stored section results. No LLM call, free, instant.
  * section_check — sections were added: ask one short single-section question per
                    posting; only postings that come back MATCH/INSUFFICIENT get a full relabel.
  * scoped_full   — section definitions/outcomes changed: full relabel where a changed
                    section was MATCH/INSUFFICIENT before; section check on the rest.
  * full          — guidance/preamble/examples changed (or relabel=all): full relabel.

Old labels are kept (append-only); until a posting's new label lands, the UI shows the old
one with a "stale" badge. Eval ids are never re-labeled here (only scripts/run_eval.py).
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import UTC, datetime, timedelta

from opentelemetry import trace
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agent.decide import decide
from app.agent.section_check import check_sections
from app.agent.types import AgentResult, PolicyDoc, SectionResult, TraceStep, Usage
from app.core.config import get_settings, read_ids
from app.core.db import session_scope
from app.core.logging import get_logger
from app.core.telemetry import OTelAgentTracer
from app.models import Label, LabelingRun, PolicyVersion, Posting
from app.models.views import current_labels
from app.services import labeling_service, policy_service, run_service, runtime

log = get_logger(__name__)


@dataclass
class RelabelPlan:
    strategy: str
    sections_to_check: list[str]
    removed_sections: list[str]
    changed_sections: list[str]
    reason: str


def plan_relabel(old: PolicyDoc, new: PolicyDoc, mode: str) -> RelabelPlan:
    diff = policy_service.structural_diff(old, new)
    added = diff["added_sections"]
    removed = diff["removed_sections"]
    changed = [c["id"] for c in diff["changed_sections"]]
    if mode == "all":
        return RelabelPlan("full", [], removed, changed, "relabel=all requested")
    if mode == "none" or policy_service.is_empty_diff(diff):
        return RelabelPlan("none", [], removed, changed, "no label-affecting change")
    prompt_wide = (
        diff["changed_preamble"]
        or diff["changed_examples"]
        or diff["added_guidance"]
        or diff["removed_guidance"]
        or diff["changed_guidance"]
    )
    if prompt_wide:
        return RelabelPlan(
            "full",
            [],
            removed,
            changed,
            "guidance/preamble/examples changed: every section may shift",
        )
    if changed:
        return RelabelPlan(
            "scoped_full",
            added + changed,
            removed,
            changed,
            f"sections changed {changed}; added {added}",
        )
    if added:
        return RelabelPlan("section_check", added, removed, [], f"sections added {added}")
    return RelabelPlan(
        "decide_only", [], removed, [], "only decision rules / removed sections changed"
    )


def scope_job_ids(
    session: Session, scope: str, from_version_id: int, window_days: int | None
) -> list[str]:
    """Which postings to re-label. Never eval ids. Ordered: currently flagged first, newest first."""
    settings = get_settings()
    if scope == "dev_sample":
        return read_ids(settings.dev_sample_path)
    if scope == "demo_v2":
        return read_ids(settings.data_dir / "demo_v2_ids.txt")

    query = (
        select(Posting.job_id)
        .join(current_labels, current_labels.c.job_id == Posting.job_id)
        .where(Posting.split != "eval", current_labels.c.policy_version_id == from_version_id)
    )
    if window_days:
        query = query.where(Posting.created_at >= datetime.now(UTC) - timedelta(days=window_days))
    query = query.order_by(
        (current_labels.c.label == "ALLOWED").asc(),  # VIOLATING / NEEDS_REVIEW first
        Posting.created_at.desc(),
    )
    return list(session.scalars(query))


def start_relabel(
    session: Session,
    old_version: PolicyVersion,
    new_version: PolicyVersion,
    mode: str,
    scope: str,
    model_profile: str,
    window_days: int | None = None,
) -> tuple[int | None, RelabelPlan]:
    old_doc = PolicyDoc.model_validate(old_version.content)
    new_doc = PolicyDoc.model_validate(new_version.content)
    plan = plan_relabel(old_doc, new_doc, mode)
    if plan.strategy == "none":
        return None, plan
    job_ids = [j for j in scope_job_ids(session, scope, old_version.id, window_days)]
    run = run_service.create_run(
        session,
        "backfill",
        new_version.id,
        model_profile,
        job_ids,
        params={
            "strategy": plan.strategy,
            "plan": asdict(plan),
            "from_version_id": old_version.id,
            "scope": scope,
        },
    )
    return run.id, plan


# --------------------------------------------------------------------------- per posting


def _old_label(session: Session, job_id: str, version_id: int, profile: str) -> Label | None:
    query = (
        select(Label)
        .where(
            Label.job_id == job_id, Label.policy_version_id == version_id, Label.status == "DONE"
        )
        .order_by((Label.model_profile == profile).desc(), Label.created_at.desc())
        .limit(1)
    )
    return session.scalar(query)


def _write_carry_over(
    run_id: int,
    job_id: str,
    new_version_id: int,
    profile: str,
    policy: PolicyDoc,
    old: Label,
    results: list[SectionResult],
    usage: Usage,
    trace_steps: list[TraceStep],
    note: str,
) -> int:
    """New label row under the new version, built from stored + newly checked section results."""
    label, sections = decide(results, policy)
    decisive = set(sections)
    spans = [s for r in results if r.section_id in decisive for s in r.spans]
    old_usage_cost = 0.0  # the carried-over sections were paid for under the old version
    result = AgentResult(
        job_id=job_id,
        label=label,
        policy_sections=sections,
        evidence=[s.text for s in spans],
        evidence_spans=spans,
        section_results=results,
        rationale=(old.rationale or "") + f" [{note}]",
        guidance_applied=list(old.guidance_applied or []),
        confidence=old.confidence,
        policy_version=policy.version or "",
        model_profile=profile,
        tier_used=old.tier_used,
        models_used=list(old.models_used or []),
        tier1_label=old.tier1_label,  # type: ignore[arg-type]
        usage=Usage(
            input_tokens=usage.input_tokens,
            output_tokens=usage.output_tokens,
            cached_tokens=usage.cached_tokens,
            cost_usd=usage.cost_usd + old_usage_cost,
        ),
        latency_ms=sum(s.duration_ms for s in trace_steps),
        baseline_p=old.baseline_p,
        escalation_reason=old.escalation_reason,
        trace=trace_steps,
    )
    with session_scope() as session:
        row = labeling_service.create_pending_label(
            session, job_id, new_version_id, profile, run_id
        )
        labeling_service.write_result(row, result, None)
        labeling_service.bump_run(session, run_id, ok=True)
        return row.id


def relabel_one(job_id: str, run_id: int, link: dict | None = None) -> int | None:
    with session_scope() as session:
        run = session.get(LabelingRun, run_id)
        if run is None:
            raise LookupError(f"run {run_id} not found")
        plan = RelabelPlan(**run.params["plan"])
        from_version_id = int(run.params["from_version_id"])
        new_version_id, profile_name = run.policy_version_id, run.model_profile
        new_policy = runtime.policy_doc(session, new_version_id)
        old = _old_label(session, job_id, from_version_id, profile_name)
        if old is not None:
            session.expunge(old)
        posting = labeling_service.to_agent_posting(session.get(Posting, job_id))

    def full() -> int:
        return labeling_service.label_one(
            job_id, new_version_id, profile_name, run_id=run_id, force=True, link=link
        )

    if plan.strategy == "full" or old is None:
        return full()

    old_results = [
        SectionResult.model_validate(r)
        for r in (old.section_results or [])
        if r["section_id"] not in plan.removed_sections
    ]

    if plan.strategy == "decide_only":
        step = TraceStep(
            name="relabel.decide_only",
            started_at=datetime.now(UTC).isoformat(timespec="milliseconds"),
            output_summary=f"re-ran decide() on stored section results of label {old.id}",
        )
        return _write_carry_over(
            run_id,
            job_id,
            new_version_id,
            profile_name,
            new_policy,
            old,
            old_results,
            Usage(),
            [step],
            f"relabel {plan.strategy}: decision rules re-applied, no LLM call",
        )

    if plan.strategy == "scoped_full":
        was_flagged = any(
            r.section_id in plan.changed_sections and r.status in ("MATCH", "INSUFFICIENT")
            for r in old_results
        )
        if was_flagged:
            return full()

    profile = runtime.get_profile(profile_name)
    model_cfg = profile.tier1 or profile.tier2
    assert model_cfg is not None
    tracer = trace.get_tracer("labeler.service")
    with tracer.start_as_current_span(
        "relabel.section_check",
        attributes={"job_id": job_id, "relabel.strategy": plan.strategy},
        links=labeling_service.span_links(link),
    ):
        try:
            checked = check_sections(
                posting,
                new_policy,
                plan.sections_to_check,
                model_cfg,
                runtime.llm_for(profile),
                runtime.pipeline_config(),
                tracer=OTelAgentTracer(),
            )
        except Exception as exc:
            log.warning("relabel.section_check_failed", job_id=job_id, error=type(exc).__name__)
            return full()

    if checked.needs_full_relabel():
        return full()

    checked_ids = {r.section_id for r in checked.results}
    combined = [r for r in old_results if r.section_id not in checked_ids] + checked.results
    order = {sid: i for i, sid in enumerate(new_policy.section_ids())}
    combined = sorted(
        [r for r in combined if r.section_id in order], key=lambda r: order[r.section_id]
    )
    return _write_carry_over(
        run_id,
        job_id,
        new_version_id,
        profile_name,
        new_policy,
        old,
        combined,
        checked.usage,
        checked.trace,
        f"relabel {plan.strategy}: {', '.join(plan.sections_to_check)} checked NO_MATCH, other sections carried over",
    )
