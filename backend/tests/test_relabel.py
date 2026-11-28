"""Re-label planning: the cheapest correct strategy for each kind of policy change."""

from __future__ import annotations

from app.services.relabel_service import plan_relabel


def test_identical_versions_need_nothing(policy_v1):
    assert plan_relabel(policy_v1, policy_v1.model_copy(deep=True), "affected").strategy == "none"


def test_added_section_uses_single_section_check(policy_v1, policy_v2):
    plan = plan_relabel(policy_v1, policy_v2, "affected")
    assert plan.strategy == "section_check"
    assert plan.sections_to_check == ["§6"]


def test_decision_rule_change_needs_no_llm(policy_v1):
    new = policy_v1.model_copy(deep=True)
    new.decision.soft_sections_to_violate = 1
    assert plan_relabel(policy_v1, new, "affected").strategy == "decide_only"


def test_removed_section_needs_no_llm(policy_v2, policy_v1):
    plan = plan_relabel(policy_v2, policy_v1, "affected")
    assert plan.strategy == "decide_only"
    assert plan.removed_sections == ["§6"]


def test_changed_definition_is_scoped(policy_v1):
    new = policy_v1.model_copy(deep=True)
    new.section("§4").definition += " Commission-only pay counts only if no base pay is stated."
    plan = plan_relabel(policy_v1, new, "affected")
    assert plan.strategy == "scoped_full"
    assert plan.changed_sections == ["§4"] and plan.sections_to_check == ["§4"]


def test_guidance_change_is_a_full_relabel(policy_v1):
    new = policy_v1.model_copy(deep=True)
    new.guidance[0].text = "Commission-only roles are ALLOWED only with a stated base pay."
    assert plan_relabel(policy_v1, new, "affected").strategy == "full"


def test_mode_all_forces_full(policy_v1, policy_v2):
    assert plan_relabel(policy_v1, policy_v2, "all").strategy == "full"
