"""Celery application. Two worker processes in compose:
  worker-realtime: -Q realtime
  worker-bulk:     -Q batch,backfill
so bulk work never blocks realtime labels (Redis has no cross-queue priorities)."""

from __future__ import annotations

import os

from celery import Celery
from celery.signals import worker_process_init

from app.core.config import get_settings

settings = get_settings()

celery_app = Celery(
    "labeler",
    broker=settings.redis_url,
    backend=settings.redis_url,
    include=["app.workers.tasks"],
)
celery_app.conf.update(
    task_acks_late=True,  # a crashed worker's task is redelivered
    worker_prefetch_multiplier=1,  # fair dispatch for long LLM tasks
    task_default_queue="batch",
    task_always_eager=settings.celery_eager,
    task_eager_propagates=True,
    task_ignore_result=True,  # results live in Postgres, not in the broker
    broker_connection_retry_on_startup=True,
    worker_hijack_root_logger=False,
)


@worker_process_init.connect
def _init_worker_process(**_kwargs: object) -> None:
    """Per worker process: logging + OpenTelemetry (prefork children need their own provider)."""
    from app.core.db import get_engine
    from app.core.logging import setup_logging
    from app.core.telemetry import instrument_celery, instrument_common, setup_telemetry

    setup_logging(settings.log_level)
    setup_telemetry(os.environ.get("OTEL_SERVICE_NAME", "labeler-worker"))
    instrument_common(engine=get_engine())
    instrument_celery()
