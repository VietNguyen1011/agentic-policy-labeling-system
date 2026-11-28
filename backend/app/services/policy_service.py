"""Policy lifecycle: draft -> published (active) -> archived.

Published versions are immutable; edits create a new draft. Exactly one version per policy
is active. Every label stores the policy_version_id it was produced under.
"""

from __future__ import annotations

import difflib
import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path

import yaml
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agent.prompt import render_system
from app.agent.types import PolicyDoc
from app.core.config import eval_ids
from app.models import PolicyVersion

PROMPT_TOKEN_BUDGET = 4000


class PolicyError(Exception):
    """Invalid policy content or an illegal lifecycle transition. `errors` is field-level."""

    def __init__(self, message: str, errors: list[dict] | None = None) -> None:
        super().__init__(message)
        self.errors = errors or [{"loc": [], "msg": message}]


# --------------------------------------------------------------------------- content


def parse_content(content: str | dict) -> PolicyDoc:
    """Accept raw YAML/JSON text or a dict; validate into a PolicyDoc with field-level errors."""
    if isinstance(content, str):
        try:
            data = yaml.safe_load(content)  # YAML is a superset of JSON
        except yaml.YAMLError as exc:
            raise PolicyError(f"not valid YAML/JSON: {exc}") from exc
    else:
        data = content
    if not isinstance(data, dict):
        raise PolicyError("policy content must be a mapping")
    try:
        doc = PolicyDoc.model_validate(data)
    except ValidationError as exc:
        errors = [{"loc": list(e["loc"]), "msg": e["msg"]} for e in exc.errors()]
        raise PolicyError("policy content is invalid", errors) from exc
    validate_rules(doc)
    return doc


def estimate_tokens(text: str) -> int:
    try:
        import tiktoken

        return len(tiktoken.get_encoding("cl100k_base").encode(text))
    except Exception:
        return len(text) // 4


def validate_rules(doc: PolicyDoc) -> None:
    """Server-side rules beyond the schema."""
    errors: list[dict] = []
    reserved = eval_ids()
    for i, example in enumerate(doc.examples):
        if example.job_id in reserved:
            errors.append(
                {
                    "loc": ["examples", i, "job_id"],
                    "msg": "few-shot examples must come from the dev split, not eval ids",
                }
            )
    tokens = estimate_tokens(render_system(doc))
    if tokens > PROMPT_TOKEN_BUDGET:
        errors.append(
            {
                "loc": [],
                "msg": f"rendered prompt is {tokens} tokens, over the {PROMPT_TOKEN_BUDGET} budget",
            }
        )
    if errors:
        raise PolicyError("policy content breaks validation rules", errors)


def canonical_content(doc: PolicyDoc) -> dict:
    return doc.model_dump(mode="json")


def content_hash(doc: PolicyDoc) -> str:
    data = canonical_content(doc)
    data.pop("version", None)
    payload = json.dumps(data, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def to_yaml(doc: PolicyDoc) -> str:
    return yaml.safe_dump(canonical_content(doc), sort_keys=False, allow_unicode=True, width=100)


# --------------------------------------------------------------------------- queries


def list_versions(session: Session, policy_id: str) -> list[PolicyVersion]:
    return list(
        session.scalars(
            select(PolicyVersion)
            .where(PolicyVersion.policy_id == policy_id)
            .order_by(PolicyVersion.id.desc())
        )
    )


def get_active(session: Session, policy_id: str) -> PolicyVersion:
    row = session.scalar(
        select(PolicyVersion).where(
            PolicyVersion.policy_id == policy_id, PolicyVersion.is_active.is_(True)
        )
    )
    if row is None:
        raise PolicyError(f"policy '{policy_id}' has no active version")
    return row


def get_version(session: Session, policy_id: str, version_or_id: str) -> PolicyVersion:
    """Look up by version string ('v2'), by numeric id, or 'active'."""
    if version_or_id == "active":
        return get_active(session, policy_id)
    query = select(PolicyVersion).where(PolicyVersion.policy_id == policy_id)
    if version_or_id.isdigit():
        row = session.scalar(query.where(PolicyVersion.id == int(version_or_id)))
    else:
        row = session.scalar(query.where(PolicyVersion.version == version_or_id))
    if row is None:
        raise LookupError(f"policy version '{version_or_id}' not found")
    return row


def get_draft(session: Session, draft_id: int) -> PolicyVersion:
    row = session.get(PolicyVersion, draft_id)
    if row is None:
        raise LookupError(f"draft {draft_id} not found")
    if row.status != "draft":
        raise PolicyError(f"version {draft_id} is {row.status}; published versions are immutable")
    return row


def _next_version(session: Session, policy_id: str) -> str:
    numbers = [
        int(v[1:])
        for v in session.scalars(
            select(PolicyVersion.version).where(PolicyVersion.policy_id == policy_id)
        )
        if v and v.startswith("v") and v[1:].isdigit()
    ]
    return f"v{max(numbers, default=0) + 1}"


# --------------------------------------------------------------------------- lifecycle


def seed_if_empty(session: Session, policy_id: str, yaml_path: Path) -> PolicyVersion | None:
    """Create v1 (published, active) from YAML when the policy has no versions yet."""
    if session.scalar(select(PolicyVersion.id).where(PolicyVersion.policy_id == policy_id)):
        return None
    doc = parse_content(yaml_path.read_text(encoding="utf-8"))
    draft = create_draft(session, policy_id, content=canonical_content(doc))
    return publish(session, draft.id, change_note=f"Initial policy from {yaml_path.name}")


def create_draft(
    session: Session,
    policy_id: str,
    from_version: str | None = None,
    content: str | dict | None = None,
) -> PolicyVersion:
    parent: PolicyVersion | None = None
    if content is None:
        parent = (
            get_version(session, policy_id, from_version)
            if from_version
            else get_active(session, policy_id)
        )
        doc = PolicyDoc.model_validate(parent.content)
    else:
        doc = parse_content(content)
        if from_version:
            parent = get_version(session, policy_id, from_version)
        else:
            try:
                parent = get_active(session, policy_id)
            except PolicyError:
                parent = None
    if doc.policy_id != policy_id:
        raise PolicyError(f"content policy_id '{doc.policy_id}' does not match '{policy_id}'")
    doc.version = None
    row = PolicyVersion(
        policy_id=policy_id,
        version=None,
        status="draft",
        is_active=False,
        content=canonical_content(doc),
        content_hash=content_hash(doc),
        parent_id=parent.id if parent else None,
    )
    session.add(row)
    session.flush()
    return row


def update_draft(
    session: Session, draft_id: int, content: str | dict, change_note: str | None = None
) -> PolicyVersion:
    row = get_draft(session, draft_id)
    doc = parse_content(content)
    if doc.policy_id != row.policy_id:
        raise PolicyError(
            "policy_id cannot change in a draft", [{"loc": ["policy_id"], "msg": "must not change"}]
        )
    doc.version = None
    row.content = canonical_content(doc)
    row.content_hash = content_hash(doc)
    if change_note is not None:
        row.change_note = change_note
    session.flush()
    return row


def delete_draft(session: Session, draft_id: int) -> None:
    row = get_draft(session, draft_id)
    session.delete(row)
    session.flush()


def publish(session: Session, draft_id: int, change_note: str | None = None) -> PolicyVersion:
    """Make a draft the active version. New labeling uses it immediately."""
    row = get_draft(session, draft_id)
    doc = parse_content(row.content)  # re-validate at publish time
    version = _next_version(session, row.policy_id)
    doc.version = version

    for previous in session.scalars(
        select(PolicyVersion).where(
            PolicyVersion.policy_id == row.policy_id, PolicyVersion.is_active.is_(True)
        )
    ):
        previous.is_active = False
        previous.status = "archived"
    session.flush()  # release the one-active index before activating the new row

    row.version = version
    row.status = "published"
    row.is_active = True
    row.content = canonical_content(doc)
    row.content_hash = content_hash(doc)
    row.published_at = datetime.now(UTC)
    if change_note:
        row.change_note = change_note
    session.flush()
    return row


def activate(session: Session, policy_id: str, version: str) -> PolicyVersion:
    """Roll back / forward: re-activate a previously published version (labels are versioned)."""
    target = get_version(session, policy_id, version)
    if target.status == "draft":
        raise PolicyError("a draft cannot be activated; publish it")
    for previous in session.scalars(
        select(PolicyVersion).where(
            PolicyVersion.policy_id == policy_id, PolicyVersion.is_active.is_(True)
        )
    ):
        previous.is_active = False
        previous.status = "archived"
    session.flush()
    target.is_active = True
    target.status = "published"
    session.flush()
    return target


# --------------------------------------------------------------------------- diff


def structural_diff(old: PolicyDoc, new: PolicyDoc) -> dict:
    old_sections = {s.id: s for s in old.sections}
    new_sections = {s.id: s for s in new.sections}
    changed = []
    for sid in old_sections.keys() & new_sections.keys():
        before, after = old_sections[sid], new_sections[sid]
        fields = [
            f
            for f in ("title", "definition", "outcome_if_alone")
            if getattr(before, f) != getattr(after, f)
        ]
        if fields:
            changed.append({"id": sid, "fields": fields})
    old_guidance = {g.id: g.text for g in old.guidance}
    new_guidance = {g.id: g.text for g in new.guidance}
    return {
        "added_sections": [sid for sid in new.section_ids() if sid not in old_sections],
        "removed_sections": [sid for sid in old.section_ids() if sid not in new_sections],
        "changed_sections": sorted(changed, key=lambda c: new.section_ids().index(c["id"])),
        "added_guidance": [g for g in new_guidance if g not in old_guidance],
        "removed_guidance": [g for g in old_guidance if g not in new_guidance],
        "changed_guidance": [
            g for g in new_guidance if g in old_guidance and new_guidance[g] != old_guidance[g]
        ],
        "changed_decision": old.decision != new.decision,
        "changed_preamble": old.preamble != new.preamble,
        "changed_examples": old.examples != new.examples,
    }


def prompt_diff(old: PolicyDoc, new: PolicyDoc, old_name: str, new_name: str) -> str:
    """Unified diff of the rendered system prompts. The version string is blanked on both
    sides so the diff shows only content changes (names are in the file headers)."""
    lines = difflib.unified_diff(
        render_system(old.model_copy(update={"version": None})).splitlines(),
        render_system(new.model_copy(update={"version": None})).splitlines(),
        fromfile=old_name,
        tofile=new_name,
        lineterm="",
    )
    return "\n".join(lines)


def is_empty_diff(diff: dict) -> bool:
    return not any(bool(v) for v in diff.values())
