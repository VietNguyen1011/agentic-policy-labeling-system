"""Single-section check, used by scoped re-labeling after a policy change (design document,
section "Re-labeling after a policy change").

When a new version adds a section, most postings only need one cheap question — "does the
new section match?" — not a full relabel. Postings that come back MATCH/INSUFFICIENT get
the full pipeline.
"""

from __future__ import annotations

import time
from dataclasses import dataclass

from pydantic import ValidationError

from app.agent.evidence import VerificationStats, apply_downgrades, verify_section
from app.agent.llm import LLMClient, LLMRequest
from app.agent.normalize import normalize_posting
from app.agent.output_schema import build_section_check_schema
from app.agent.pipeline import AgentError, PipelineConfig, _extract_json, _usage_of
from app.agent.prompt import render_section_check, render_user
from app.agent.signals import extract_signals
from app.agent.tracing import StepRecorder, Tracer
from app.agent.types import (
    LLMSectionAssessment,
    ModelConfig,
    PolicyDoc,
    Posting,
    SectionResult,
    TraceStep,
    Usage,
)


@dataclass
class SectionCheckResult:
    results: list[SectionResult]
    usage: Usage
    model: str
    latency_ms: int
    trace: list[TraceStep]

    def needs_full_relabel(self) -> bool:
        return any(r.status in ("MATCH", "INSUFFICIENT") for r in self.results)


def check_sections(
    posting: Posting,
    policy: PolicyDoc,
    section_ids: list[str],
    model_cfg: ModelConfig,
    llm: LLMClient,
    cfg: PipelineConfig,
    tracer: Tracer | None = None,
) -> SectionCheckResult:
    started = time.perf_counter()
    recorder = StepRecorder(
        tracer, {"job_id": posting.job_id, "policy.version": policy.version or "draft"}
    )
    normalized = normalize_posting(posting, cfg.max_field_chars)
    signals = extract_signals(posting, cfg.signal_weights, cfg.signal_cap)
    user = render_user(normalized, signals.summary())
    schema = build_section_check_schema()

    usage = Usage()
    results: list[SectionResult] = []
    model_used = model_cfg.model
    for section_id in section_ids:
        section = policy.section(section_id)
        with recorder.step(
            "agent.section_check",
            f"section={section_id}",
            **{"gen_ai.request.model": model_cfg.model},
        ) as step:
            response = llm.complete(
                LLMRequest(
                    model_cfg=model_cfg,
                    system=render_section_check(policy, section),
                    messages=[{"role": "user", "content": user}],
                    json_schema=schema,
                    schema_name="section_check",
                    job_id=posting.job_id,
                )
            )
            model_used = response.model
            step_usage = _usage_of(response)
            usage = usage.add(step_usage)
            step.usage(step_usage)
            try:
                assessment = LLMSectionAssessment.model_validate_json(
                    _extract_json(response.content)
                )
            except (ValidationError, ValueError) as exc:
                raise AgentError(
                    f"section check output invalid for {section_id}: {str(exc)[:200]}"
                ) from exc
            result = verify_section(
                posting, section_id, assessment, cfg.evidence, VerificationStats()
            )
            apply_downgrades([result])
            step.output(f"{section_id}={result.status} spans={len(result.spans)}")
            results.append(result)

    return SectionCheckResult(
        results=results,
        usage=usage,
        model=model_used,
        latency_ms=int((time.perf_counter() - started) * 1000),
        trace=recorder.steps,
    )
