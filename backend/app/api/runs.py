"""Runs: progress of batch / backfill / eval / dry-run work, and dry-run label flips."""

from __future__ import annotations

from collections import Counter

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.models import Label, LabelingRun, PolicyVersion, Posting
from app.schemas.run import DryRunReport, FlipRow, RunOut
from app.services import run_service

router = APIRouter(prefix="/runs", tags=["runs"])


def run_out(run: LabelingRun, version: str | None) -> RunOut:
    params = {k: v for k, v in run.params.items() if k != "job_ids"}
    params["job_count"] = len(run.params.get("job_ids", []))
    return RunOut(
        id=run.id,
        kind=run.kind,
        policy_version_id=run.policy_version_id,
        policy_version=version,
        model_profile=run.model_profile,
        status=run.status,
        total=run.total,
        done=run.done,
        failed=run.failed,
        params=params,
        created_at=run.created_at,
        finished_at=run.finished_at,
    )


def _version_name(db: Session, version_id: int) -> str:
    row = db.get(PolicyVersion, version_id)
    return (row.version if row else None) or f"draft-{version_id}"


@router.get("", response_model=list[RunOut])
def list_runs(
    kind: str | None = None, limit: int = 50, db: Session = Depends(get_db)
) -> list[RunOut]:
    return [
        run_out(r, _version_name(db, r.policy_version_id))
        for r in run_service.list_runs(db, limit, kind)
    ]


@router.get("/{run_id}", response_model=RunOut)
def get_run(run_id: int, db: Session = Depends(get_db)) -> RunOut:
    run = db.get(LabelingRun, run_id)
    if run is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"run {run_id} not found")
    return run_out(run, _version_name(db, run.policy_version_id))


@router.get("/{run_id}/flips", response_model=DryRunReport)
def run_flips(
    run_id: int, compare_version_id: int | None = None, db: Session = Depends(get_db)
) -> DryRunReport:
    """Labels of this run vs. the latest label of the same postings under another version
    (default: the version the dry run / backfill compares against)."""
    run = db.get(LabelingRun, run_id)
    if run is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"run {run_id} not found")
    compare_id = (
        compare_version_id
        or run.params.get("compare_version_id")
        or run.params.get("from_version_id")
    )
    if compare_id is None:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "no version to compare with")

    after_rows = db.execute(
        select(Label.job_id, Label.label, Label.policy_sections, Label.cost_usd, Posting.title)
        .join(Posting, Posting.job_id == Label.job_id)
        .where(Label.run_id == run_id, Label.status == "DONE")
    ).all()
    job_ids = [r.job_id for r in after_rows]
    before: dict[str, tuple[str | None, list[str]]] = {}
    if job_ids:
        latest = (
            select(Label.job_id, Label.label, Label.policy_sections)
            .where(
                Label.job_id.in_(job_ids),
                Label.policy_version_id == compare_id,
                Label.status == "DONE",
            )
            .distinct(Label.job_id)
            .order_by(Label.job_id, Label.created_at.desc())
        )
        before = {r.job_id: (r.label, list(r.policy_sections or [])) for r in db.execute(latest)}

    flips: list[FlipRow] = []
    counts: Counter[str] = Counter()
    for r in after_rows:
        old_label, old_sections = before.get(r.job_id, (None, []))
        new_sections = list(r.policy_sections or [])
        if old_label != r.label or old_sections != new_sections:
            counts[f"{old_label or '—'}→{r.label}"] += 1
            flips.append(
                FlipRow(
                    job_id=r.job_id,
                    title=r.title or "",
                    before=old_label,
                    after=r.label,
                    before_sections=old_sections,
                    after_sections=new_sections,
                )
            )
    cost = (
        db.scalar(
            select(func.coalesce(func.sum(Label.cost_usd), 0.0)).where(Label.run_id == run_id)
        )
        or 0.0
    )
    return DryRunReport(
        run=run_out(run, _version_name(db, run.policy_version_id)),
        flips=flips,
        flip_counts=dict(counts),
        cost_usd=float(cost),
        done=len(after_rows),
    )
