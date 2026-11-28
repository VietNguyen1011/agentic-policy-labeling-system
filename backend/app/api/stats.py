"""Health, stats and UI configuration."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.db import get_db
from app.models import Label, LabelingRun, Posting
from app.models.views import current_labels
from app.services import policy_service, runtime

router = APIRouter(tags=["stats"])


@router.get("/health")
def health(db: Session = Depends(get_db)) -> dict:
    status = {"db": "ok", "redis": "ok"}
    try:
        db.execute(text("SELECT 1"))
    except Exception as exc:
        status["db"] = f"error: {type(exc).__name__}"
    try:
        import redis

        redis.Redis.from_url(get_settings().redis_url, socket_timeout=2).ping()
    except Exception as exc:
        status["redis"] = f"error: {type(exc).__name__}"
    status["status"] = "ok" if status["db"] == "ok" and status["redis"] == "ok" else "degraded"
    return status


@router.get("/stats")
def stats(db: Session = Depends(get_db)) -> dict:
    settings = get_settings()
    by_label = dict(
        db.execute(
            select(current_labels.c.label, func.count()).group_by(current_labels.c.label)
        ).all()
    )
    sid = func.unnest(current_labels.c.policy_sections).label("sid")
    by_section = dict(db.execute(select(sid, func.count()).group_by("sid")).all())
    by_version = dict(
        db.execute(
            select(current_labels.c.policy_version, func.count()).group_by(
                current_labels.c.policy_version
            )
        ).all()
    )
    try:
        active = policy_service.get_active(db, settings.policy_id).version
    except policy_service.PolicyError:
        active = None
    return {
        "postings": db.scalar(select(func.count()).select_from(Posting)),
        "postings_by_split": dict(
            db.execute(select(Posting.split, func.count()).group_by(Posting.split)).all()
        ),
        "labeled": sum(by_label.values()),
        "by_label": by_label,
        "by_section": by_section,
        "by_policy_version": by_version,
        "stale": db.scalar(
            select(func.count())
            .select_from(current_labels)
            .where(current_labels.c.is_active_version.is_(False))
        ),
        "needs_review_queue": by_label.get("NEEDS_REVIEW", 0),
        "failed_labels": db.scalar(
            select(func.count()).select_from(Label).where(Label.status == "FAILED")
        ),
        "total_cost_usd": float(db.scalar(select(func.coalesce(func.sum(Label.cost_usd), 0))) or 0),
        "active_runs": db.scalar(
            select(func.count())
            .select_from(LabelingRun)
            .where(LabelingRun.status.in_(["queued", "running"]))
        ),
        "active_policy_version": active,
    }


@router.get("/config")
def ui_config() -> dict:
    """What the UI needs to know about this deployment."""
    settings = get_settings()
    return {
        "policy_id": settings.policy_id,
        "default_model_profile": settings.model_profile,
        "model_profiles": {
            name: {
                "description": p.description,
                "tier1": p.tier1.model if p.tier1 else None,
                "tier2": p.tier2.model if p.tier2 else None,
            }
            for name, p in runtime.profiles().items()
        },
        "jaeger_ui_url": settings.jaeger_ui_url,
    }
