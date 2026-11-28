"""JSON Schema for the model's answer, generated from the policy version.

`sections` is an object with one REQUIRED property per policy section id, so a
schema-constrained model cannot skip a section. Adding a section to the policy adds a property
here automatically — no code change.
"""

from __future__ import annotations

from app.agent.types import TEXT_FIELDS, PolicyDoc

STATUS_ENUM = ["MATCH", "INSUFFICIENT", "NO_MATCH"]


def _section_assessment_schema() -> dict:
    # Property order matters for generation: quotes first, then the status they support.
    return {
        "type": "object",
        "properties": {
            "evidence": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "field": {"type": "string", "enum": list(TEXT_FIELDS)},
                        "quote": {"type": "string"},
                    },
                    "required": ["field", "quote"],
                    "additionalProperties": False,
                },
            },
            "note": {"type": "string"},
            "status": {"type": "string", "enum": STATUS_ENUM},
            "confidence": {"type": "number"},
        },
        "required": ["evidence", "note", "status", "confidence"],
        "additionalProperties": False,
    }


def build_assessment_schema(policy: PolicyDoc) -> dict:
    section_ids = policy.section_ids()
    guidance_ids = [g.id for g in policy.guidance]
    guidance_items: dict = {"type": "string"}
    if guidance_ids:
        guidance_items["enum"] = guidance_ids

    return {
        "type": "object",
        "properties": {
            "sections": {
                "type": "object",
                "properties": {sid: _section_assessment_schema() for sid in section_ids},
                "required": section_ids,
                "additionalProperties": False,
            },
            "guidance_applied": {"type": "array", "items": guidance_items},
            "rationale": {"type": "string"},
            "overall_confidence": {"type": "number"},
        },
        "required": ["sections", "guidance_applied", "rationale", "overall_confidence"],
        "additionalProperties": False,
    }


def build_section_check_schema() -> dict:
    """Single-section answer used by scoped re-labeling (section_check.j2)."""
    return _section_assessment_schema()
