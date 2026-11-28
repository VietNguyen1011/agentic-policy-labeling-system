"""The full pipeline with FakeLLM: repair, downgrade, escalation, failures, empty postings."""

from __future__ import annotations

import pytest

from app.agent import pipeline
from app.agent.fake_llm import FakeLLM


def answer(
    policy, overrides: dict | None = None, confidence: float = 0.9, rationale: str = "scripted"
) -> dict:
    sections = {
        sid: {"evidence": [], "note": "none", "status": "NO_MATCH", "confidence": 0.9}
        for sid in policy.section_ids()
    }
    sections.update(overrides or {})
    return {
        "sections": sections,
        "guidance_applied": [],
        "rationale": rationale,
        "overall_confidence": confidence,
    }


def match(field: str, quote: str) -> dict:
    return {
        "evidence": [{"field": field, "quote": quote}],
        "note": "matched",
        "status": "MATCH",
        "confidence": 0.9,
    }


SCAM = "To complete your application, send a copy of your passport and your bank details to our recruiter on WhatsApp."


def test_happy_path_violating_with_verbatim_evidence(
    policy_v1, profiles, pipeline_cfg, make_posting
):
    posting = make_posting("p1", description=SCAM)
    t1 = answer(
        policy_v1,
        {"§2": match("description", "send a copy of your passport and your bank details")},
    )
    t2 = answer(
        policy_v1,
        {
            "§2": match(
                "description", "send a copy of your passport and your bank details to our recruiter"
            )
        },
        0.92,
    )
    llm = FakeLLM(script={"p1": [t1, t2]})
    result = pipeline.label(posting, policy_v1, profiles["fake"], llm, pipeline_cfg)
    assert result.status == "DONE"
    assert result.label == "VIOLATING" and result.policy_sections == ["§2"]
    assert result.tier_used == 2 and result.escalation_reason == "tier1_violating"
    for quote in result.evidence:
        assert quote in posting.description
    assert [s.name for s in result.trace][:3] == [
        "agent.normalize",
        "agent.signals",
        "agent.tier1_llm",
    ]


def test_hallucinated_quote_repair_then_downgrade(policy_v1, profiles, pipeline_cfg, make_posting):
    """A MATCH with an invented quote triggers one repair call; still invented -> downgraded."""
    posting = make_posting("p2", description=SCAM)
    invented = answer(
        policy_v1, {"§1": match("description", "pay a 200 dollar starter kit fee before training")}
    )
    llm = FakeLLM(script={"p2": [invented, invented, invented, invented]})
    result = pipeline.label(
        posting, policy_v1, profiles["fake"].model_copy(update={"tier2": None}), llm, pipeline_cfg
    )
    s1 = next(r for r in result.section_results if r.section_id == "§1")
    assert s1.status == "INSUFFICIENT" and s1.downgraded
    assert result.label == "NEEDS_REVIEW"
    assert result.evidence == []
    assert "agent.repair_llm" in [s.name for s in result.trace]
    assert len(llm.calls) == 2  # original + one repair


def test_repair_fixes_the_quote(policy_v1, profiles, pipeline_cfg, make_posting):
    posting = make_posting("p3", description=SCAM)
    bad = answer(
        policy_v1, {"§2": match("description", "send us your passport and bank info via WhatsApp")}
    )
    good = answer(
        policy_v1, {"§2": match("description", "your bank details to our recruiter on WhatsApp")}
    )
    llm = FakeLLM(script={"p3": [bad, good]})
    result = pipeline.label(
        posting, policy_v1, profiles["fake"].model_copy(update={"tier2": None}), llm, pipeline_cfg
    )
    assert result.label == "VIOLATING"
    assert result.evidence == ["your bank details to our recruiter on WhatsApp"]
    assert result.confidence < 0.9  # penalized: a quote had to be repaired


def test_schema_failure_retries_once_then_fails_cleanly(
    policy_v1, profiles, pipeline_cfg, make_posting
):
    posting = make_posting("p4")
    llm = FakeLLM(script={"p4": ["not json", '{"sections": {}}']})
    result = pipeline.label(posting, policy_v1, profiles["fake"], llm, pipeline_cfg)
    assert result.status == "FAILED" and result.label is None  # never a silent NEEDS_REVIEW
    assert "AgentError" in (result.error or "")


def test_provider_failure_is_failed_not_needs_review(
    policy_v1, profiles, pipeline_cfg, make_posting
):
    posting = make_posting("p5")
    llm = FakeLLM(script={"p5": [RuntimeError("429 rate limited")]})
    result = pipeline.label(posting, policy_v1, profiles["fake"], llm, pipeline_cfg)
    assert result.status == "FAILED" and result.label is None
    assert "LLMError" in (result.error or "")


def test_confident_allowed_stops_at_tier1(policy_v1, profiles, pipeline_cfg, make_posting):
    posting = make_posting("p6")
    llm = FakeLLM(script={"p6": [answer(policy_v1, confidence=0.95)]})
    result = pipeline.label(
        posting, policy_v1, profiles["fake"], llm, pipeline_cfg, baseline=lambda _p: 0.01
    )
    assert result.label == "ALLOWED" and result.tier_used == 1 and result.escalation_reason is None
    assert len(llm.calls) == 1


def test_low_confidence_escalates_and_disagreement_is_penalized(
    policy_v1, profiles, pipeline_cfg, make_posting
):
    posting = make_posting("p7", description=SCAM)
    t1 = answer(policy_v1, confidence=0.5)
    t2 = answer(
        policy_v1,
        {"§2": match("description", "your bank details to our recruiter on WhatsApp")},
        0.9,
    )
    llm = FakeLLM(script={"p7": [t1, t2]})
    result = pipeline.label(posting, policy_v1, profiles["fake"], llm, pipeline_cfg)
    assert result.escalation_reason == "low_confidence"
    assert result.tier1_label == "ALLOWED" and result.label == "VIOLATING"
    assert result.confidence == pytest.approx(0.9 - 0.20 - 0.10)  # disagreement + single quote


def test_baseline_disagreement_escalates(policy_v1, profiles, pipeline_cfg, make_posting):
    posting = make_posting("p8")
    llm = FakeLLM(
        script={"p8": [answer(policy_v1, confidence=0.95), answer(policy_v1, confidence=0.9)]}
    )
    result = pipeline.label(
        posting, policy_v1, profiles["fake"], llm, pipeline_cfg, baseline=lambda _p: 0.97
    )
    assert result.escalation_reason == "baseline_disagrees" and result.tier_used == 2
    assert result.label == "ALLOWED"


def test_empty_posting_skips_llm(policy_v1, profiles, pipeline_cfg, make_posting):
    posting = make_posting(
        "p9", title="", company_profile="", description="", requirements="", benefits=""
    )
    llm = FakeLLM()
    result = pipeline.label(posting, policy_v1, profiles["fake"], llm, pipeline_cfg)
    assert result.label == "NEEDS_REVIEW" and result.confidence == 0.0 and llm.calls == []


def test_large_only_profile_skips_tier1(policy_v1, profiles, pipeline_cfg, make_posting):
    posting = make_posting("p10")
    profile = profiles["fake"].model_copy(update={"tier1": None})
    result = pipeline.label(posting, policy_v1, profile, FakeLLM(), pipeline_cfg)
    assert result.tier_used == 2 and result.tier1_label is None


def test_v2_policy_runs_without_code_change(policy_v2, profiles, pipeline_cfg, make_posting):
    posting = make_posting(
        "p11",
        description="Build your downline and earn residual income from every person you recruit.",
    )
    result = pipeline.label(posting, policy_v2, profiles["fake"], FakeLLM(), pipeline_cfg)
    assert "§6" in result.policy_sections and result.label == "VIOLATING"
    assert {r.section_id for r in result.section_results} == set(policy_v2.section_ids())
