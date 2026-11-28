"""Labels: full decision incl. trace; analyst review (override) of a decision."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.models import Label, PolicyVersion, Review
from app.schemas.label import LabelOut, ReviewIn
from app.schemas.posting import ReviewOut
from app.services import labeling_service

router = APIRouter(prefix="/labels", tags=["labels"])


@router.get("/{label_id}", response_model=LabelOut)
def get_label(label_id: int, db: Session = Depends(get_db)) -> LabelOut:
    row = db.get(Label, label_id)
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"label {label_id} not found")
    version_row = db.get(PolicyVersion, row.policy_version_id)
    version = (version_row.version if version_row else None) or f"draft-{row.policy_version_id}"
    if row.status == "PENDING":
        return LabelOut(
            job_id=row.job_id,
            label=None,
            policy_version=version,
            model_profile=row.model_profile,
            label_id=row.id,
            run_id=row.run_id,
            label_status="PENDING",
        )
    result = labeling_service.to_agent_result(row, version)
    return LabelOut(
        **result.model_dump(),
        label_id=row.id,
        run_id=row.run_id,
        trace_id=row.trace_id,
        queue_ms=row.queue_ms,
        label_status=row.status,
    )


@router.post("/{label_id}/review", response_model=ReviewOut, status_code=status.HTTP_201_CREATED)
def review_label(label_id: int, body: ReviewIn, db: Session = Depends(get_db)) -> ReviewOut:
    """Analyst override. Stored next to the label (never replaces it): the feedback loop for
    a reviewed golden set, override-rate monitoring and policy changes."""
    row = db.get(Label, label_id)
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"label {label_id} not found")
    review = Review(
        label_id=label_id,
        reviewer=body.reviewer,
        decision=body.decision,
        sections=body.sections,
        note=body.note,
    )
    db.add(review)
    db.commit()
    db.refresh(review)
    return ReviewOut.model_validate(review, from_attributes=True)
