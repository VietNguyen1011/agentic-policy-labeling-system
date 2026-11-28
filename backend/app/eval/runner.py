"""Eval runs over the fixed 400 ids — the ONLY code path that labels eval postings.

Default: enqueue on the `batch` queue so the same worker path as production does the work.
`inline=True` runs the same `label_one` service function in a local thread pool (handy when
no worker is running, e.g. debugging on the host).
"""

from __future__ import annotations

import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor, as_completed

from sqlalchemy.orm import Session

from app.core.config import eval_ids, get_settings
from app.core.db import new_session
from app.models import LabelingRun
from app.services import labeling_service, policy_service, run_service, runtime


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
    with new_session() as session:
        run = session.get(LabelingRun, run_id)
        job_ids = list(run.params["job_ids"])
        version_id, profile = run.policy_version_id, run.model_profile
    done = 0
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = [
            pool.submit(labeling_service.label_one, job_id, version_id, profile, run_id, None, True)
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
