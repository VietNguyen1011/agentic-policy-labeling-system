"""Policy versions: list, read, draft, edit, preview prompt, dry run, publish (+ re-label), diff."""

from __future__ import annotations

import random

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agent.prompt import render_system
from app.agent.types import PolicyDoc
from app.core.config import get_settings, read_ids
from app.core.db import get_db
from app.models import PolicyVersion, Posting
from app.schemas.policy import (
    DraftCreate,
    DraftUpdate,
    DryRunIn,
    PolicyDiff,
    PolicyVersionOut,
    PolicyVersionSummary,
    PromptPreview,
    PublishIn,
    PublishOut,
)
from app.schemas.posting import RunAccepted
from app.services import policy_service, relabel_service, run_service, runtime

router = APIRouter(prefix="/policies", tags=["policies"])


def summary(row: PolicyVersion) -> PolicyVersionSummary:
    return PolicyVersionSummary(
        id=row.id,
        policy_id=row.policy_id,
        version=row.version,
        status=row.status,
        is_active=row.is_active,
        content_hash=row.content_hash,
        parent_id=row.parent_id,
        change_note=row.change_note,
        created_at=row.created_at,
        published_at=row.published_at,
        section_ids=[s["id"] for s in row.content.get("sections", [])],
    )


def full(row: PolicyVersion) -> PolicyVersionOut:
    doc = PolicyDoc.model_validate(row.content)
    return PolicyVersionOut(
        **summary(row).model_dump(), content=doc, yaml=policy_service.to_yaml(doc)
    )


def _draft_or_404(db: Session, draft_id: int) -> PolicyVersion:
    row = db.get(PolicyVersion, draft_id)
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"policy version {draft_id} not found")
    return row


@router.get("/{policy_id}/versions", response_model=list[PolicyVersionSummary])
def list_versions(policy_id: str, db: Session = Depends(get_db)) -> list[PolicyVersionSummary]:
    return [summary(r) for r in policy_service.list_versions(db, policy_id)]


@router.get("/{policy_id}/versions/{version_or_id}", response_model=PolicyVersionOut)
def get_version(
    policy_id: str, version_or_id: str, db: Session = Depends(get_db)
) -> PolicyVersionOut:
    return full(policy_service.get_version(db, policy_id, version_or_id))


@router.post(
    "/{policy_id}/drafts", response_model=PolicyVersionOut, status_code=status.HTTP_201_CREATED
)
def create_draft(
    policy_id: str, body: DraftCreate, db: Session = Depends(get_db)
) -> PolicyVersionOut:
    """New draft from a version (default: active), or from raw YAML/JSON content."""
    row = policy_service.create_draft(
        db, policy_id, from_version=body.from_version, content=body.content
    )
    if body.change_note:
        row.change_note = body.change_note
    db.commit()
    return full(row)


@router.put("/drafts/{draft_id}", response_model=PolicyVersionOut)
def update_draft(
    draft_id: int, body: DraftUpdate, db: Session = Depends(get_db)
) -> PolicyVersionOut:
    """Replace a draft's content. 422 with field-level errors when invalid."""
    row = policy_service.update_draft(db, draft_id, body.content, body.change_note)
    db.commit()
    return full(row)


@router.delete("/drafts/{draft_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_draft(draft_id: int, db: Session = Depends(get_db)) -> None:
    policy_service.delete_draft(db, draft_id)
    db.commit()


@router.get("/drafts/{version_id}/prompt", response_model=PromptPreview)
def preview_prompt(version_id: int, db: Session = Depends(get_db)) -> PromptPreview:
    """Exactly the system prompt the model will read for this version (draft or published)."""
    row = _draft_or_404(db, version_id)
    doc = PolicyDoc.model_validate(row.content)
    prompt = render_system(doc)
    return PromptPreview(
        version_id=row.id, prompt=prompt, tokens=policy_service.estimate_tokens(prompt)
    )


@router.post(
    "/drafts/{draft_id}/dry-run", response_model=RunAccepted, status_code=status.HTTP_202_ACCEPTED
)
def dry_run(draft_id: int, body: DryRunIn, db: Session = Depends(get_db)) -> RunAccepted:
    """Label dev postings with the draft (never eval ids) and compare with the active version.

    Also makes sure the same postings have a label under the active version (idempotent),
    so GET /runs/{id}/flips can show before -> after.
    """
    draft = policy_service.get_draft(db, draft_id)
    settings = get_settings()
    profile = body.model_profile or settings.model_profile
    runtime.get_profile(profile)
    sample = read_ids(settings.dev_sample_path)
    if not sample:
        raise HTTPException(status.HTTP_409_CONFLICT, "no dev sample: run `make seed` first")
    if isinstance(body.sample, int):
        sample = random.Random(draft_id).sample(sample, min(body.sample, len(sample)))
    existing = set(db.scalars(select(Posting.job_id).where(Posting.job_id.in_(sample))))
    sample = [j for j in sample if j in existing]

    active = policy_service.get_active(db, draft.policy_id)
    run = run_service.create_run(
        db,
        "dry_run",
        draft.id,
        profile,
        sample,
        params={"force": True, "compare_version_id": active.id},
    )
    baseline_run = run_service.create_run(
        db, "batch", active.id, profile, sample, params={"purpose": f"dry-run {run.id} baseline"}
    )
    db.commit()
    run_service.dispatch_run(baseline_run.id)
    run_service.dispatch_run(run.id)
    return RunAccepted(run_id=run.id, total=len(sample))


@router.post("/drafts/{draft_id}/publish", response_model=PublishOut)
def publish(draft_id: int, body: PublishIn, db: Session = Depends(get_db)) -> PublishOut:
    """Activate the draft. New realtime traffic uses it immediately; old labels stay (stale)
    until the scoped re-label (relabel=affected|all) writes new ones."""
    draft = policy_service.get_draft(db, draft_id)
    previous = policy_service.get_active(db, draft.policy_id)
    published = policy_service.publish(db, draft_id, body.change_note)
    run_id, plan = None, None
    if body.relabel != "none":
        profile = body.model_profile or get_settings().model_profile
        runtime.get_profile(profile)
        run_id, relabel_plan = relabel_service.start_relabel(
            db, previous, published, body.relabel, body.scope, profile, body.window_days
        )
        plan = relabel_plan.__dict__
    db.commit()
    if run_id is not None:
        run_service.dispatch_run(run_id)
    return PublishOut(version=summary(published), relabel_run_id=run_id, relabel_plan=plan)


@router.post("/{policy_id}/versions/{version}/activate", response_model=PolicyVersionSummary)
def activate(policy_id: str, version: str, db: Session = Depends(get_db)) -> PolicyVersionSummary:
    """Instant rollback: re-activate a previous version (its labels already exist)."""
    row = policy_service.activate(db, policy_id, version)
    db.commit()
    return summary(row)


@router.get("/{policy_id}/diff", response_model=PolicyDiff)
def diff(
    policy_id: str,
    from_: str = Query(..., alias="from"),
    to: str = Query(...),
    db: Session = Depends(get_db),
) -> PolicyDiff:
    """Structural + rendered-prompt diff. `from`/`to` accept 'v1', 'active' or a version id (drafts)."""
    old_row = policy_service.get_version(db, policy_id, from_)
    new_row = policy_service.get_version(db, policy_id, to)
    old_doc, new_doc = (
        PolicyDoc.model_validate(old_row.content),
        PolicyDoc.model_validate(new_row.content),
    )
    old_name = old_row.version or f"draft-{old_row.id}"
    new_name = new_row.version or f"draft-{new_row.id}"
    return PolicyDiff(
        from_version=old_name,
        to_version=new_name,
        structural=policy_service.structural_diff(old_doc, new_doc),
        prompt_diff=policy_service.prompt_diff(old_doc, new_doc, old_name, new_name),
    )


@router.get("/{policy_id}/relabel-plan")
def relabel_plan(
    policy_id: str, draft_id: int, mode: str = "affected", db: Session = Depends(get_db)
) -> dict:
    """What a publish with relabel=<mode> would do, and how many postings it touches."""
    draft = _draft_or_404(db, draft_id)
    active = policy_service.get_active(db, policy_id)
    plan = relabel_service.plan_relabel(
        PolicyDoc.model_validate(active.content), PolicyDoc.model_validate(draft.content), mode
    )
    scope_size = len(relabel_service.scope_job_ids(db, "labeled", active.id, None))
    return {"plan": plan.__dict__, "labeled_postings_in_scope": scope_size}
