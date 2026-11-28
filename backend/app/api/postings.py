"""Postings: submit (single / batch), browse with filters, inspect one decision."""

from __future__ import annotations

import time

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import Select, and_, case, func, literal, or_, select
from sqlalchemy.orm import Session

from app.agent.types import FLAG_FIELDS, METADATA_FIELDS, TEXT_FIELDS
from app.core.config import eval_ids, get_settings
from app.core.db import get_db
from app.models import Label, LabelingRun, PolicyVersion, Posting, Review
from app.models.views import current_labels
from app.schemas.posting import (
    BatchIn,
    CurrentLabelSummary,
    LabelHistoryItem,
    PostingDetail,
    PostingIn,
    PostingList,
    PostingListItem,
    ReviewOut,
    RunAccepted,
    SubmitAccepted,
)
from app.services import labeling_service, policy_service, posting_service, run_service, runtime

router = APIRouter(prefix="/postings", tags=["postings"])

WAIT_LIMIT_S = 55.0


def _active_version(session: Session) -> PolicyVersion:
    return policy_service.get_active(session, get_settings().policy_id)


def _profile_name(requested: str | None) -> str:
    name = requested or get_settings().model_profile
    runtime.get_profile(name)  # raises ValueError for unknown profiles
    return name


# --------------------------------------------------------------------------- submit


@router.post("", status_code=status.HTTP_202_ACCEPTED, response_model=None)
def submit_posting(
    body: PostingIn,
    response: Response,
    wait: bool = Query(False, description="Block up to 55 s and return the AgentResult"),
    model_profile: str | None = None,
    db: Session = Depends(get_db),
):
    """Store the posting, enqueue it on the realtime queue, return 202 + label_url.

    With wait=true, long-poll until the label is DONE/FAILED (<= 55 s) and return it.
    """
    from app.workers.tasks import label_posting

    profile = _profile_name(model_profile)
    try:
        posting = posting_service.upsert_posting(db, body.model_dump(), split="live", source="api")
    except posting_service.ReservedIdError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc
    active = _active_version(db)
    label_row = labeling_service.create_pending_label(db, posting.job_id, active.id, profile)
    db.commit()

    label_posting.apply_async(
        kwargs={
            "job_id": posting.job_id,
            "policy_version_id": active.id,
            "model_profile": profile,
            "label_id": label_row.id,
        },
        queue="realtime",
    )
    accepted = SubmitAccepted(
        job_id=posting.job_id,
        label_id=label_row.id,
        status="PENDING",
        label_url=f"/api/v1/labels/{label_row.id}",
    )
    if not wait:
        return accepted

    deadline = time.monotonic() + WAIT_LIMIT_S
    while time.monotonic() < deadline:
        db.expire_all()
        row = db.get(Label, label_row.id)
        if row is not None and row.status in ("DONE", "FAILED"):
            response.status_code = status.HTTP_200_OK
            return labeling_service.to_agent_result(row, active.version or "")
        time.sleep(0.5)
    return accepted


@router.post("/batch", status_code=status.HTTP_202_ACCEPTED, response_model=RunAccepted)
def submit_batch(body: BatchIn, db: Session = Depends(get_db)) -> RunAccepted:
    """Label many postings on the `batch` queue: new postings, or existing ids. Eval ids are refused."""
    if not body.postings and not body.job_ids:
        raise HTTPException(422, "provide postings or job_ids")
    profile = _profile_name(body.model_profile)
    job_ids: list[str] = []
    try:
        for item in body.postings or []:
            job_ids.append(
                posting_service.upsert_posting(db, item.model_dump(), split="live").job_id
            )
    except posting_service.ReservedIdError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc
    if body.job_ids:
        reserved = sorted(set(body.job_ids) & eval_ids())
        if reserved:
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                f"{len(reserved)} job_ids are reserved for the evaluation set (use scripts/run_eval.py)",
            )
        existing = set(db.scalars(select(Posting.job_id).where(Posting.job_id.in_(body.job_ids))))
        missing = [j for j in body.job_ids if j not in existing]
        if missing:
            raise HTTPException(status.HTTP_404_NOT_FOUND, f"unknown job_ids: {missing[:10]}")
        job_ids.extend(body.job_ids)
    job_ids = list(dict.fromkeys(job_ids))
    run = run_service.create_run(
        db, "batch", _active_version(db).id, profile, job_ids, params={"force": body.force}
    )
    db.commit()
    run_service.dispatch_run(run.id)
    return RunAccepted(run_id=run.id, total=len(job_ids))


# --------------------------------------------------------------------------- browse


def _label_source(run_id: int | None):
    """Current label per posting (the view), or the labels of one run (eval drill-down)."""
    if run_id is None:
        return current_labels.alias("cl")
    return (
        select(
            Label.id.label("label_id"),
            Label.job_id,
            Label.policy_version_id,
            PolicyVersion.version.label("policy_version"),
            PolicyVersion.is_active.label("is_active_version"),
            Label.model_profile,
            Label.label,
            Label.policy_sections,
            Label.confidence,
            Label.tier_used,
            Label.cost_usd,
            Label.latency_ms,
            Label.created_at,
        )
        .join(PolicyVersion, PolicyVersion.id == Label.policy_version_id)
        .where(Label.run_id == run_id, Label.status == "DONE")
        .subquery("cl")
    )


def _apply_filters(
    query: Select,
    cl,
    *,
    section: str | None,
    policy_version: str | None,
    split: str | None,
    gold: bool | None,
    min_conf: float | None,
    max_conf: float | None,
    q: str | None,
    stale: bool | None,
    disagreement: bool,
    include_unlabeled: bool,
) -> Select:
    if not include_unlabeled:
        query = query.where(cl.c.label_id.is_not(None))
    if section:
        query = query.where(cl.c.policy_sections.contains([section]))
    if policy_version:
        query = query.where(cl.c.policy_version == policy_version)
    if split:
        query = query.where(Posting.split == split)
    if gold is not None:
        query = query.where(Posting.gold_fraudulent.is_(gold))
    if min_conf is not None:
        query = query.where(cl.c.confidence >= min_conf)
    if max_conf is not None:
        query = query.where(cl.c.confidence <= max_conf)
    if stale is not None:
        query = query.where(cl.c.is_active_version.is_(not stale))
    if disagreement:
        # disagrees with the dataset label, NEEDS_REVIEW counted as "flagged" (assumption A1)
        query = query.where(
            or_(
                and_(Posting.gold_fraudulent.is_(True), cl.c.label == "ALLOWED"),
                and_(
                    Posting.gold_fraudulent.is_(False),
                    cl.c.label.in_(["VIOLATING", "NEEDS_REVIEW"]),
                ),
            )
        )
    if q:
        pattern = f"%{q.strip()}%"
        query = query.where(
            or_(
                Posting.job_id == q.strip(),
                Posting.title.ilike(pattern),
                Posting.company_profile.ilike(pattern),
                Posting.description.ilike(pattern),
            )
        )
    return query


@router.get("", response_model=PostingList)
def list_postings(
    label: str | None = Query(None, description="VIOLATING | ALLOWED | NEEDS_REVIEW | UNLABELED"),
    section: str | None = None,
    policy_version: str | None = None,
    split: str | None = Query(None, pattern="^(eval|dev|live)$"),
    gold: bool | None = None,
    min_conf: float | None = Query(None, ge=0, le=1),
    max_conf: float | None = Query(None, ge=0, le=1),
    q: str | None = None,
    stale: bool | None = None,
    disagreement: bool = False,
    run_id: int | None = None,
    sort: str = Query("queue", pattern="^(queue|newest|confidence|confidence_desc)$"),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db),
) -> PostingList:
    cl = _label_source(run_id)
    include_unlabeled = label == "UNLABELED"
    filters = dict(
        section=section,
        policy_version=policy_version,
        split=split,
        gold=gold,
        min_conf=min_conf,
        max_conf=max_conf,
        q=q,
        stale=stale,
        disagreement=disagreement,
    )
    base = select(Posting.job_id).select_from(Posting).outerjoin(cl, cl.c.job_id == Posting.job_id)

    # label counts: every filter except the label filter (for the filter rail)
    count_query = _apply_filters(
        select(func.coalesce(cl.c.label, literal("UNLABELED")).label("lbl"), func.count())
        .select_from(Posting)
        .outerjoin(cl, cl.c.job_id == Posting.job_id),
        cl,
        include_unlabeled=True,
        **filters,
    ).group_by("lbl")
    counts = {lbl: n for lbl, n in db.execute(count_query)}

    section_col = func.unnest(cl.c.policy_sections).label("sid")
    section_query = _apply_filters(
        select(section_col, func.count())
        .select_from(Posting)
        .join(cl, cl.c.job_id == Posting.job_id),
        cl,
        include_unlabeled=False,
        **filters,
    ).group_by("sid")
    section_counts = {sid: n for sid, n in db.execute(section_query)}

    query = _apply_filters(base, cl, include_unlabeled=include_unlabeled, **filters)
    if label == "UNLABELED":
        query = query.where(cl.c.label_id.is_(None))
    elif label:
        query = query.where(cl.c.label == label)
    total = db.scalar(select(func.count()).select_from(query.subquery())) or 0

    order = {
        "queue": [
            case(
                (cl.c.label == "NEEDS_REVIEW", 0),
                (cl.c.label == "VIOLATING", 1),
                (cl.c.label == "ALLOWED", 2),
                else_=3,
            ),
            cl.c.confidence.asc().nulls_last(),
            func.length(Posting.job_id),  # natural order for numeric ids: 2 before 10
            Posting.job_id,
        ],
        "newest": [cl.c.created_at.desc().nulls_last(), Posting.created_at.desc()],
        "confidence": [cl.c.confidence.asc().nulls_last()],
        "confidence_desc": [cl.c.confidence.desc().nulls_last()],
    }[sort]

    rows = db.execute(
        query.with_only_columns(
            Posting.job_id,
            Posting.title,
            func.left(Posting.company_profile, 90).label("company"),
            Posting.location,
            Posting.split,
            Posting.gold_fraudulent,
            Posting.created_at,
            cl.c.label_id,
            cl.c.label,
            cl.c.policy_sections,
            cl.c.confidence,
            cl.c.tier_used,
            cl.c.policy_version,
            cl.c.model_profile,
            cl.c.is_active_version,
            cl.c.created_at.label("label_created_at"),
        )
        .order_by(*order)
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()

    items = [
        PostingListItem(
            job_id=r.job_id,
            title=r.title or "(untitled)",
            company=(r.company or "").split(".")[0][:80],
            location=r.location or "",
            split=r.split,
            gold_fraudulent=r.gold_fraudulent,
            created_at=r.created_at,
            current=CurrentLabelSummary(
                label_id=r.label_id,
                label=r.label,
                policy_sections=list(r.policy_sections or []),
                confidence=r.confidence,
                tier_used=r.tier_used,
                policy_version=r.policy_version,
                model_profile=r.model_profile,
                stale=not r.is_active_version,
                created_at=r.label_created_at,
            )
            if r.label_id
            else None,
        )
        for r in rows
    ]
    return PostingList(
        items=items,
        total=total,
        page=page,
        page_size=page_size,
        counts=counts,
        section_counts=section_counts,
    )


@router.get("/{job_id}", response_model=PostingDetail)
def get_posting(
    job_id: str, label_id: int | None = None, db: Session = Depends(get_db)
) -> PostingDetail:
    """Posting fields + the current decision (or a specific label_id) + history + reviews."""
    posting = db.get(Posting, job_id)
    if posting is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"posting {job_id} not found")

    try:
        active = _active_version(db)
    except policy_service.PolicyError:
        active = None

    history_rows = db.execute(
        select(Label, PolicyVersion.version, LabelingRun.kind)
        .join(PolicyVersion, PolicyVersion.id == Label.policy_version_id)
        .outerjoin(LabelingRun, LabelingRun.id == Label.run_id)
        .where(Label.job_id == job_id)
        .order_by(Label.created_at.desc(), Label.id.desc())
    ).all()
    history = [
        LabelHistoryItem(
            label_id=row.id,
            policy_version=version or f"draft-{row.policy_version_id}",
            policy_version_id=row.policy_version_id,
            model_profile=row.model_profile,
            status=row.status,
            label=row.label,
            policy_sections=list(row.policy_sections or []),
            confidence=row.confidence,
            run_id=row.run_id,
            run_kind=kind,
            created_at=row.created_at,
        )
        for row, version, kind in history_rows
    ]

    current_row: Label | None = None
    if label_id is not None:
        current_row = db.get(Label, label_id)
        if current_row is None or current_row.job_id != job_id:
            raise HTTPException(
                status.HTTP_404_NOT_FOUND, f"label {label_id} not found for {job_id}"
            )
    else:
        current_id = db.scalar(
            select(current_labels.c.label_id).where(current_labels.c.job_id == job_id)
        )
        current_row = db.get(Label, current_id) if current_id else None

    current = None
    if current_row is not None:
        version_row = db.get(PolicyVersion, current_row.policy_version_id)
        version = (
            version_row.version
            if version_row and version_row.version
            else f"draft-{current_row.policy_version_id}"
        )
        current = labeling_service.to_agent_result(current_row, version)

    label_ids = [h.label_id for h in history]
    reviews = (
        db.scalars(
            select(Review).where(Review.label_id.in_(label_ids)).order_by(Review.created_at.desc())
        ).all()
        if label_ids
        else []
    )

    return PostingDetail(
        job_id=posting.job_id,
        split=posting.split,
        gold_fraudulent=posting.gold_fraudulent,
        source=posting.source,
        fields={f: getattr(posting, f) or "" for f in TEXT_FIELDS},
        metadata={f: getattr(posting, f) for f in (*METADATA_FIELDS, *FLAG_FIELDS)},
        created_at=posting.created_at,
        current=current,
        current_label_id=current_row.id if current_row else None,
        current_trace_id=current_row.trace_id if current_row else None,
        stale=bool(current_row and active and current_row.policy_version_id != active.id),
        active_policy_version=active.version if active else None,
        history=history,
        reviews=[ReviewOut.model_validate(r, from_attributes=True) for r in reviews],
    )
