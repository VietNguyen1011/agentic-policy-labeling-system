"""The labeling agent: a fixed, linear pipeline with one conditional escalation.

    normalize -> signals -> baseline -> tier-1 LLM -> verify evidence (-> repair once)
    -> decide -> confidence -> route -> [tier-2 LLM -> verify -> decide -> confidence]
    -> finalize

`label()` is a pure function: all I/O goes through the injected `llm` client, the optional
`baseline` scorer and the optional `tracer`. Every step appends a TraceStep and opens a
span with the same name, so the DB trace and the OpenTelemetry trace mirror each other.
"""

from __future__ import annotations

import json
import re
import time
from collections.abc import Callable
from dataclasses import dataclass, field

from pydantic import ValidationError

from app.agent.confidence import ConfidenceConfig, compute_confidence
from app.agent.decide import decide
from app.agent.evidence import (
    EvidenceConfig,
    apply_downgrades,
    assert_spans_verbatim,
    verify_assessment,
)
from app.agent.llm import LLMClient, LLMError, LLMRequest, LLMResponse
from app.agent.normalize import normalize_posting
from app.agent.output_schema import build_assessment_schema
from app.agent.prompt import render_parse_retry, render_repair, render_system, render_user
from app.agent.router import RouterConfig, escalation_reason
from app.agent.signals import extract_signals
from app.agent.tracing import StepRecorder, Tracer
from app.agent.types import (
    AgentResult,
    LLMAssessment,
    ModelConfig,
    ModelProfile,
    PolicyDoc,
    Posting,
    SectionResult,
    TierOutcome,
    Usage,
)

BaselineScorer = Callable[[Posting], float]


class AgentError(Exception):
    """The model kept returning unusable output (after the parse retry)."""


@dataclass
class PipelineConfig:
    evidence: EvidenceConfig = field(default_factory=EvidenceConfig)
    confidence: ConfidenceConfig = field(default_factory=ConfidenceConfig)
    router: RouterConfig = field(default_factory=RouterConfig)
    signal_weights: dict[str, float] = field(default_factory=dict)
    signal_cap: float = 1.0
    max_field_chars: int = 6000
    parse_retries: int = 1
    repair_retries: int = 1


# --------------------------------------------------------------------------- LLM call + parsing

FENCE_RE = re.compile(r"^```(?:json)?\s*|\s*```$", re.MULTILINE)


def _extract_json(content: str) -> str:
    """Tolerate code fences or chatter around the JSON object (some local models add them)."""
    text = FENCE_RE.sub("", content.strip())
    start, end = text.find("{"), text.rfind("}")
    return text[start : end + 1] if start != -1 and end > start else text


def parse_assessment(content: str, policy: PolicyDoc) -> LLMAssessment:
    assessment = LLMAssessment.model_validate_json(_extract_json(content))
    missing = [sid for sid in policy.section_ids() if sid not in assessment.sections]
    if missing:
        raise ValueError(f"missing assessments for sections {missing}")
    # drop anything that is not a section of this policy version
    assessment.sections = {sid: assessment.sections[sid] for sid in policy.section_ids()}
    return assessment


def _usage_of(response: LLMResponse) -> Usage:
    return Usage(
        input_tokens=response.input_tokens,
        output_tokens=response.output_tokens,
        cached_tokens=response.cached_tokens,
        cost_usd=response.cost_usd,
    )


def call_assessment(
    llm: LLMClient,
    model_cfg: ModelConfig,
    system: str,
    messages: list[dict],
    schema: dict,
    policy: PolicyDoc,
    parse_retries: int,
    job_id: str,
) -> tuple[LLMAssessment, str, Usage, str]:
    """Call the model; on schema failure retry with the validation error appended.

    Returns (assessment, raw_json, usage, model_used). Raises LLMError (provider) or
    AgentError (unusable output after retries).
    """
    usage = Usage()
    conversation = list(messages)
    last_error = ""
    for _attempt in range(parse_retries + 1):
        response = llm.complete(
            LLMRequest(
                model_cfg=model_cfg,
                system=system,
                messages=conversation,
                json_schema=schema,
                job_id=job_id,
            )
        )
        usage = usage.add(_usage_of(response))
        try:
            assessment = parse_assessment(response.content, policy)
            return assessment, _extract_json(response.content), usage, response.model
        except (ValidationError, ValueError, json.JSONDecodeError) as exc:
            last_error = str(exc)
            conversation = [
                *conversation,
                {"role": "assistant", "content": response.content or "(empty response)"},
                {"role": "user", "content": render_parse_retry(last_error, policy.section_ids())},
            ]
    raise AgentError(
        f"model output failed validation after {parse_retries + 1} attempts: {last_error[:300]}"
    )


# --------------------------------------------------------------------------- one tier


def run_tier(
    tier: int,
    model_cfg: ModelConfig,
    *,
    llm: LLMClient,
    posting: Posting,
    policy: PolicyDoc,
    system: str,
    user: str,
    schema: dict,
    cfg: PipelineConfig,
    recorder: StepRecorder,
) -> TierOutcome:
    user_message = {"role": "user", "content": user}

    with recorder.step(
        f"agent.tier{tier}_llm",
        f"model={model_cfg.model}",
        **{"agent.tier": tier, "gen_ai.request.model": model_cfg.model},
    ) as step:
        assessment, raw_json, usage, model_used = call_assessment(
            llm,
            model_cfg,
            system,
            [user_message],
            schema,
            policy,
            cfg.parse_retries,
            posting.job_id,
        )
        step.usage(usage)
        statuses = {sid: a.status for sid, a in assessment.sections.items()}
        step.output(f"model={model_used} statuses={statuses}")

    with recorder.step("agent.verify_evidence", **{"agent.tier": tier}) as step:
        results, stats = verify_assessment(posting, assessment, policy, cfg.evidence)
        quotes_dropped_initially = stats.dropped
        step.attr("agent.evidence.dropped", stats.dropped)
        step.output(
            f"exact={stats.exact} normalized={stats.normalized} fuzzy={stats.fuzzy} dropped={stats.dropped}"
        )

    match_ids = {sid for sid, a in assessment.sections.items() if a.status == "MATCH"}
    unverified_on_match = [u for u in stats.unverified if u["section_id"] in match_ids]
    repaired = False
    if unverified_on_match and cfg.repair_retries > 0:
        with recorder.step(
            "agent.repair_llm", f"unverified={len(unverified_on_match)}", **{"agent.tier": tier}
        ) as step:
            repair_messages = [
                user_message,
                {"role": "assistant", "content": raw_json},
                {"role": "user", "content": render_repair(unverified_on_match)},
            ]
            try:
                assessment2, raw2, usage2, _ = call_assessment(
                    llm, model_cfg, system, repair_messages, schema, policy, 0, posting.job_id
                )
                usage = usage.add(usage2)
                step.usage(usage2)
                results, stats = verify_assessment(posting, assessment2, policy, cfg.evidence)
                assessment, raw_json, repaired = assessment2, raw2, True
                step.output(f"after repair dropped={stats.dropped} fuzzy={stats.fuzzy}")
            except AgentError as exc:
                # keep the first answer; its unverified quotes are already dropped
                step.output(f"repair output unusable, kept first answer: {str(exc)[:120]}")

    downgrades = apply_downgrades(results)

    with recorder.step("agent.decide", **{"agent.tier": tier}) as step:
        label, sections = decide(results, policy)
        step.attr("agent.label", label)
        step.output(f"label={label} sections={sections} downgrades={downgrades}")

    return TierOutcome(
        tier=tier,
        model=model_used,
        label=label,
        sections=sections,
        section_results=results,
        rationale=assessment.rationale.strip(),
        guidance_applied=assessment.guidance_applied,
        model_confidence=assessment.overall_confidence,
        usage=usage,
        repaired=repaired,
        quotes_dropped=max(quotes_dropped_initially, stats.dropped),
        quotes_fuzzy=stats.fuzzy,
        downgrades=downgrades,
        raw_output=json.loads(raw_json) if raw_json.startswith("{") else None,
    )


# --------------------------------------------------------------------------- the pipeline


def label(
    posting: Posting,
    policy: PolicyDoc,
    profile: ModelProfile,
    llm: LLMClient,
    cfg: PipelineConfig,
    *,
    baseline: BaselineScorer | None = None,
    tracer: Tracer | None = None,
) -> AgentResult:
    """Label one posting under one policy version with one model profile."""
    started = time.perf_counter()
    recorder = StepRecorder(
        tracer,
        {
            "job_id": posting.job_id,
            "policy.version": policy.version or "draft",
            "model.profile": profile.name,
        },
    )
    base = {
        "job_id": posting.job_id,
        "policy_version": policy.version or "draft",
        "model_profile": profile.name,
    }

    try:
        result = _label(posting, policy, profile, llm, cfg, baseline, recorder)
    except (LLMError, AgentError) as exc:
        # A system error is FAILED with no label — never a silent NEEDS_REVIEW.
        result = AgentResult(
            **base, label=None, status="FAILED", error=f"{type(exc).__name__}: {exc}"
        )

    result.trace = recorder.steps
    result.latency_ms = int((time.perf_counter() - started) * 1000)
    return result


def _label(
    posting: Posting,
    policy: PolicyDoc,
    profile: ModelProfile,
    llm: LLMClient,
    cfg: PipelineConfig,
    baseline: BaselineScorer | None,
    recorder: StepRecorder,
) -> AgentResult:
    base = {
        "job_id": posting.job_id,
        "policy_version": policy.version or "draft",
        "model_profile": profile.name,
    }

    with recorder.step("agent.normalize") as step:
        normalized = normalize_posting(posting, cfg.max_field_chars)
        step.output(f"chars={normalized.total_chars()} truncated={normalized.truncated_fields}")

    with recorder.step("agent.signals") as step:
        signals = extract_signals(posting, cfg.signal_weights, cfg.signal_cap)
        step.attr("agent.risk_score", signals.risk_score)
        step.output(f"risk_score={signals.risk_score} {signals.summary()}"[:500])

    baseline_p: float | None = None
    if baseline is not None:
        with recorder.step("agent.baseline") as step:
            try:
                baseline_p = round(float(baseline(posting)), 4)
                step.attr("agent.baseline_p", baseline_p)
                step.output(f"baseline_p={baseline_p} (routing only)")
            except Exception as exc:  # the router signal is optional; never fail a label on it
                step.output(f"baseline unavailable: {type(exc).__name__}")

    if posting.is_empty():
        with recorder.step("agent.finalize") as step:
            step.output("empty posting: no LLM call")
        return AgentResult(
            **base,
            label=policy.labels.review,
            rationale="No posting text to assess.",
            confidence=0.0,
            baseline_p=baseline_p,
        )

    system = render_system(policy)
    user = render_user(normalized, signals.summary())
    schema = build_assessment_schema(policy)
    tier_kwargs = dict(
        llm=llm,
        posting=posting,
        policy=policy,
        system=system,
        user=user,
        schema=schema,
        cfg=cfg,
        recorder=recorder,
    )

    tier1: TierOutcome | None = None
    tier2: TierOutcome | None = None
    reason: str | None = None

    if profile.tier1 is not None:
        tier1 = run_tier(1, profile.tier1, **tier_kwargs)
        tier1_confidence, _ = compute_confidence(tier1, cfg.confidence)
        if profile.tier2 is not None:
            with recorder.step("agent.route") as step:
                reason = escalation_reason(
                    tier1, tier1_confidence, signals.risk_score, baseline_p, cfg.router
                )
                step.attr("agent.escalation_reason", reason or "none")
                step.output(
                    f"tier1={tier1.label} conf={tier1_confidence} escalate={reason or 'no'}"
                )
        if reason:
            tier2 = run_tier(2, profile.tier2, **tier_kwargs)
    else:
        tier2 = run_tier(2, profile.tier2, **tier_kwargs)  # large_only

    final = tier2 or tier1
    assert final is not None
    other = tier1 if (tier2 is not None and tier1 is not None) else None
    confidence, penalties = compute_confidence(final, cfg.confidence, other_tier=other)

    with recorder.step("agent.finalize") as step:
        decisive = set(final.sections)
        spans = [s for r in final.section_results if r.section_id in decisive for s in r.spans]
        assert_spans_verbatim(posting, [s for r in final.section_results for s in r.spans])
        usage = Usage()
        for outcome in (tier1, tier2):
            if outcome is not None:
                usage = usage.add(outcome.usage)
        step.attr("agent.label", final.label)
        step.attr("agent.tier", final.tier)
        step.output(f"label={final.label} conf={confidence} penalties={penalties}")

    return AgentResult(
        **base,
        label=final.label,
        policy_sections=final.sections,
        evidence=[s.text for s in spans],
        evidence_spans=spans,
        section_results=final.section_results,
        rationale=final.rationale,
        guidance_applied=final.guidance_applied,
        confidence=confidence,
        tier_used=final.tier,
        models_used=[o.model for o in (tier1, tier2) if o is not None],
        tier1_label=tier1.label if tier1 else None,
        usage=usage,
        baseline_p=baseline_p,
        escalation_reason=reason,
        truncated=normalized.truncated,
    )


def section_results_from_raw(raw: list[dict]) -> list[SectionResult]:
    """Rebuild stored section results (used by decision-only re-labeling)."""
    return [SectionResult.model_validate(item) for item in raw]
