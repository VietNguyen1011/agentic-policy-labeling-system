"""Step 5 — decide: turn section results into a label using the POLICY's decision rules.

Generic code: no section id, no section text. "This section alone -> NEEDS_REVIEW" is the
policy field `outcome_if_alone: NEEDS_REVIEW`; "combined -> VIOLATING" is
`decision.soft_sections_to_violate`. A new section or a changed outcome is a policy edit.
"""

from __future__ import annotations

from app.agent.types import Label, PolicyDoc, SectionResult


def _ids_in_policy_order(results: list[SectionResult], policy: PolicyDoc) -> list[str]:
    wanted = {r.section_id for r in results}
    return [sid for sid in policy.section_ids() if sid in wanted]


def decide(results: list[SectionResult], policy: PolicyDoc) -> tuple[Label, list[str]]:
    labels = policy.labels
    known = set(policy.section_ids())
    # Results for sections that are not in this policy version are ignored (e.g. a removed section).
    results = [r for r in results if r.section_id in known]

    matched = [r for r in results if r.status == "MATCH" and r.spans]
    hard = [r for r in matched if policy.section(r.section_id).outcome_if_alone == labels.violating]
    soft = [r for r in matched if policy.section(r.section_id).outcome_if_alone == labels.review]
    insufficient = [r for r in results if r.status == "INSUFFICIENT"]

    if hard:
        # A full match of a VIOLATING section is enough; soft sections are listed alongside.
        return labels.violating, _ids_in_policy_order(hard + soft, policy)
    if len(soft) >= policy.decision.soft_sections_to_violate:
        return labels.violating, _ids_in_policy_order(soft, policy)
    if soft or (insufficient and policy.decision.insufficient_yields_review):
        return labels.review, _ids_in_policy_order(soft + insufficient, policy)
    return labels.allowed, []
