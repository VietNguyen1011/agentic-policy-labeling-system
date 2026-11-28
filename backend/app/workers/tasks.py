"""Celery tasks. Thin wrappers: the logic lives in services so it can be called and tested directly."""

from __future__ import annotations

from app.services import labeling_service, run_service
from app.workers.celery_app import celery_app


@celery_app.task(name="label_posting")
def label_posting(
    job_id: str,
    policy_version_id: int,
    model_profile: str,
    run_id: int | None = None,
    label_id: int | None = None,
    force: bool = False,
    link: dict | None = None,
) -> int:
    return labeling_service.label_one(
        job_id=job_id,
        policy_version_id=policy_version_id,
        model_profile=model_profile,
        run_id=run_id,
        label_id=label_id,
        force=force,
        link=link,
    )


@celery_app.task(name="start_run")
def start_run(run_id: int) -> int:
    return run_service.expand_run(run_id)


@celery_app.task(name="relabel_posting")
def relabel_posting(job_id: str, run_id: int, link: dict | None = None) -> int | None:
    from app.services import relabel_service

    return relabel_service.relabel_one(job_id=job_id, run_id=run_id, link=link)
