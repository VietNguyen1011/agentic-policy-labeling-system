"""Policy-driven decision rules, table-driven. No section id appears in decide.py."""

from __future__ import annotations

import pytest

from app.agent.decide import decide
from app.agent.types import EvidenceSpan, SectionResult


def result(section_id: str, status: str, with_span: bool = True) -> SectionResult:
    spans = (
        [
            EvidenceSpan(
                section_id=section_id,
                field="description",
                start=0,
                end=5,
                text="quote",
                match_type="exact",
            )
        ]
        if with_span and status == "MATCH"
        else []
    )
    return SectionResult(section_id=section_id, status=status, spans=spans)


def all_no_match(policy, **overrides):
    return [result(sid, overrides.get(sid, "NO_MATCH")) for sid in policy.section_ids()]


@pytest.mark.parametrize(
    ("overrides", "expected_label", "expected_sections"),
    [
        ({}, "ALLOWED", []),
        ({"§5": "MATCH"}, "NEEDS_REVIEW", ["§5"]),  # §5 alone -> NEEDS_REVIEW
        ({"§5": "MATCH", "§2": "MATCH"}, "VIOLATING", ["§2", "§5"]),  # combined, both listed
        ({"§1": "MATCH"}, "VIOLATING", ["§1"]),
        ({"§4": "INSUFFICIENT"}, "NEEDS_REVIEW", ["§4"]),
        ({"§5": "MATCH", "§4": "INSUFFICIENT"}, "NEEDS_REVIEW", ["§4", "§5"]),  # assumption A2
        ({"§3": "MATCH", "§4": "INSUFFICIENT"}, "VIOLATING", ["§3"]),
    ],
)
def test_v1_rules(policy_v1, overrides, expected_label, expected_sections):
    label, sections = decide(all_no_match(policy_v1, **overrides), policy_v1)
    assert label == expected_label
    assert sections == expected_sections


def test_match_without_spans_is_ignored(policy_v1):
    results = all_no_match(policy_v1)
    results[0] = result("§1", "MATCH", with_span=False)
    assert decide(results, policy_v1) == ("ALLOWED", [])


def test_insufficient_rule_is_policy_data(policy_v1):
    policy = policy_v1.model_copy(deep=True)
    policy.decision.insufficient_yields_review = False
    assert decide(all_no_match(policy, **{"§4": "INSUFFICIENT"}), policy) == ("ALLOWED", [])


def test_soft_threshold_is_policy_data(policy_v1):
    policy = policy_v1.model_copy(deep=True)
    policy.decision.soft_sections_to_violate = 1
    assert decide(all_no_match(policy, **{"§5": "MATCH"}), policy) == ("VIOLATING", ["§5"])


def test_changing_outcome_is_policy_data(policy_v1):
    policy = policy_v1.model_copy(deep=True)
    policy.section("§5").outcome_if_alone = "VIOLATING"
    assert decide(all_no_match(policy, **{"§5": "MATCH"}), policy) == ("VIOLATING", ["§5"])


def test_v2_new_section_without_code_change(policy_v2):
    assert decide(all_no_match(policy_v2, **{"§6": "MATCH"}), policy_v2) == ("VIOLATING", ["§6"])


def test_results_for_removed_sections_are_ignored(policy_v1):
    results = all_no_match(policy_v1) + [result("§9", "MATCH")]
    assert decide(results, policy_v1) == ("ALLOWED", [])
