"""Policy documents load, validate and render; invalid docs are rejected with clear errors."""

from __future__ import annotations

import re
from pathlib import Path

import pytest
import yaml

from app.agent.output_schema import build_assessment_schema
from app.agent.prompt import render_system
from app.agent.types import PolicyDoc
from app.services.policy_service import PolicyError, content_hash, parse_content, structural_diff

REPO_ROOT = Path(__file__).resolve().parents[2]
APP_DIR = REPO_ROOT / "backend" / "app"


def test_v1_and_v2_load(policy_v1, policy_v2):
    assert policy_v1.section_ids() == ["§1", "§2", "§3", "§4", "§5"]
    assert policy_v2.section_ids() == ["§1", "§2", "§3", "§4", "§5", "§6"]
    assert policy_v1.section("§5").outcome_if_alone == "NEEDS_REVIEW"


def test_schema_has_one_required_property_per_section(policy_v2):
    schema = build_assessment_schema(policy_v2)
    sections = schema["properties"]["sections"]
    assert sections["required"] == policy_v2.section_ids()
    assert schema["properties"]["guidance_applied"]["items"]["enum"] == ["G1", "G2", "G3"]


def test_rendered_prompt_contains_every_section_and_guidance(policy_v2):
    prompt = render_system(policy_v2)
    for section in policy_v2.sections:
        assert section.id in prompt and section.definition in prompt
    for item in policy_v2.guidance:
        assert item.text in prompt


def _raw(policy_v1) -> dict:
    return policy_v1.model_dump(mode="json")


def test_duplicate_section_ids_rejected(policy_v1):
    data = _raw(policy_v1)
    data["sections"][1]["id"] = "§1"
    with pytest.raises(PolicyError) as exc:
        parse_content(data)
    assert "unique" in str(exc.value.errors)


def test_bad_outcome_rejected_with_field_location(policy_v1):
    data = _raw(policy_v1)
    data["sections"][0]["outcome_if_alone"] = "ALLOWED"
    with pytest.raises(PolicyError) as exc:
        parse_content(data)
    assert exc.value.errors[0]["loc"][:3] == ["sections", 0, "outcome_if_alone"]


def test_empty_definition_rejected(policy_v1):
    data = _raw(policy_v1)
    data["sections"][2]["definition"] = ""
    with pytest.raises(PolicyError):
        parse_content(data)


def test_eval_id_as_few_shot_example_rejected(policy_v1):
    eval_id = (REPO_ROOT / "data" / "eval_ids.txt").read_text().split()[0]
    data = _raw(policy_v1)
    data["examples"] = [
        {"job_id": eval_id, "excerpt": "x", "expected": {"label": "VIOLATING", "sections": ["§1"]}}
    ]
    with pytest.raises(PolicyError) as exc:
        parse_content(data)
    assert "dev split" in str(exc.value.errors)


def test_yaml_text_is_accepted(policy_v1):
    text = (REPO_ROOT / "policies" / "recruitment_fraud_v1.yaml").read_text(encoding="utf-8")
    assert parse_content(text).section_ids() == policy_v1.section_ids()


def test_content_hash_ignores_version(policy_v1):
    other = policy_v1.model_copy(update={"version": "v9"})
    assert content_hash(policy_v1) == content_hash(other)


def test_structural_diff_v1_v2(policy_v1, policy_v2):
    diff = structural_diff(policy_v1, policy_v2)
    assert diff["added_sections"] == ["§6"]
    assert diff["changed_sections"] == [] and not diff["changed_decision"]


def test_policy_is_data_not_code():
    """Hard rule 2: no section ids or section text in Python code or prompt templates."""
    policy = yaml.safe_load(
        (REPO_ROOT / "policies" / "recruitment_fraud_v2.yaml").read_text(encoding="utf-8")
    )
    phrases = [s["title"] for s in policy["sections"]] + [g["text"] for g in policy["guidance"]]
    section_id = re.compile(r"(?<!SPEC )§\d")  # "SPEC §7.4" references are docs, not policy
    offenders = []
    for path in [*APP_DIR.rglob("*.py"), *APP_DIR.rglob("*.j2")]:
        text = path.read_text(encoding="utf-8")
        if section_id.search(text):
            offenders.append(f"{path.name}: section id")
        offenders += [f"{path.name}: '{p[:30]}'" for p in phrases if p in text]
    assert offenders == []


def test_policy_doc_roundtrip(policy_v1):
    assert PolicyDoc.model_validate(policy_v1.model_dump(mode="json")) == policy_v1
