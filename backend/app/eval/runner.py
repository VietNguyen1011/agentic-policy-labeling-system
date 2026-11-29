"""Eval runs over the fixed 400 ids — the ONLY code path that labels eval postings.

Default: enqueue on the `batch` queue so the same worker path as production does the work.
`inline=True` runs the same `label_one` service function in a local thread pool (handy when
no worker is running, e.g. debugging on the host).
"""

from __future__ import annotations

import time
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor, as_completed
from contextlib import contextmanager
from datetime import UTC, datetime

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.core.config import eval_ids, get_settings
from app.core.db import get_engine, new_session, session_scope
from app.models import Label, LabelingRun
from app.services import labeling_service, policy_service, run_service, runtime

# First key of the two-key Postgres advisory lock; the second key is the run id.
RUN_LOCK_NAMESPACE = 4201


class RunBusyError(RuntimeError):
    """Another process is already labeling this run inline."""


@contextmanager
def run_lock(run_id: int) -> Iterator[None]:
    """Hold a Postgres advisory lock while this process labels the run inline.

    A second process for the same run (e.g. a resume started while the original process was
    only paused by a sleeping laptop) is refused instead of labeling the same postings twice.
    Postgres drops the lock when the holder's connection dies, so a crashed run can be
    resumed right away.
    """
    keys = {"ns": RUN_LOCK_NAMESPACE, "run": run_id}
    with get_engine().connect() as conn:
        if not conn.execute(text("SELECT pg_try_advisory_lock(:ns, :run)"), keys).scalar():
            raise RunBusyError(f"run {run_id} is already being labeled by another process")
        try:
            yield
        finally:
            # session-level lock: release it before the connection goes back to the pool
            conn.execute(text("SELECT pg_advisory_unlock(:ns, :run)"), keys)


def create_eval_run(
    session: Session,
    model_profile: str,
    policy_version: str | None = None,
    limit: int | None = None,
    hardware: str | None = None,
    concurrency: int | None = None,
) -> LabelingRun:
    runtime.get_profile(model_profile)
    ids = sorted(eval_ids(), key=lambda x: int(x) if x.isdigit() else x)
    if not ids:
        raise RuntimeError("data/eval_ids.txt is empty or missing")
    if limit:
        ids = ids[:limit]
    policy_id = get_settings().policy_id
    version = (
        policy_service.get_version(session, policy_id, policy_version)
        if policy_version
        else policy_service.get_active(session, policy_id)
    )
    return run_service.create_run(
        session,
        "eval",
        version.id,
        model_profile,
        ids,
        params={
            "force": True,
            "subset": bool(limit),
            "hardware": hardware,
            "concurrency": concurrency,
        },
    )


def run_inline(run_id: int, workers: int, progress: Callable[[str], None] = print) -> None:
    """Label every posting of the run that has no finished label yet in this run.

    Resumable: postings already DONE/FAILED in the run are skipped, and rows left PENDING by
    an interrupted process are reused (their queue clock restarts now). Refuses to start
    while another process still holds the run (`RunBusyError`).
    """
    with run_lock(run_id):
        _label_missing(run_id, workers, progress)


def _label_missing(run_id: int, workers: int, progress: Callable[[str], None]) -> None:
    with session_scope() as session:
        run = session.get(LabelingRun, run_id)
        version_id, profile = run.policy_version_id, run.model_profile
        rows = session.scalars(select(Label).where(Label.run_id == run_id)).all()
        finished = {r.job_id for r in rows if r.status in ("DONE", "FAILED")}
        pending: dict[str, int] = {}
        for r in rows:
            if r.status == "PENDING":
                r.enqueued_at = datetime.now(UTC)
                pending[r.job_id] = r.id
        job_ids = [j for j in run.params["job_ids"] if j not in finished]
        run.status = "running"
    if finished:
        progress(f"  resuming run {run_id}: {len(finished)} already finished, {len(job_ids)} to go")
    done = 0
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = [
            pool.submit(
                labeling_service.label_one,
                job_id,
                version_id,
                profile,
                run_id,
                pending.get(job_id),
                True,
            )
            for job_id in job_ids
        ]
        for future in as_completed(futures):
            future.result()
            done += 1
            if done % 20 == 0 or done == len(job_ids):
                progress(f"  {done}/{len(job_ids)} labeled")


def wait_for_run(
    run_id: int,
    poll_s: float = 3.0,
    timeout_s: float | None = None,
    progress: Callable[[str], None] = print,
) -> LabelingRun:
    started = time.monotonic()
    last = -1
    while True:
        with new_session() as session:
            run = session.get(LabelingRun, run_id)
            if run.done + run.failed != last:
                last = run.done + run.failed
                progress(f"  run {run_id}: {run.done} done, {run.failed} failed / {run.total}")
            if run.status in ("done", "failed", "cancelled"):
                return run
        if timeout_s is not None and time.monotonic() - started > timeout_s:
            raise TimeoutError(f"run {run_id} did not finish in {timeout_s}s")
        time.sleep(poll_s)
