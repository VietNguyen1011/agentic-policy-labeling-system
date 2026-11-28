"""Score a profile on the DEV sample — the loop for prompt / threshold iteration.

Same service code and metrics as the eval, but on data/dev_sample_ids.txt (never eval ids).

    python -m scripts.dev_eval --profile local --n 30          # stratified subset, inline
    python -m scripts.dev_eval --profile cascade               # all 300 dev-sample ids
"""

from __future__ import annotations

import argparse
import json
import random

from sqlalchemy import select

from app.core.config import eval_ids, get_settings, read_ids
from app.core.db import new_session, session_scope
from app.eval.metrics import compute_report
from app.eval.report import load_predictions
from app.eval.runner import run_inline, wait_for_run
from app.models import Posting
from app.services import policy_service, run_service


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--profile", default=None)
    parser.add_argument("--n", type=int, default=None, help="stratified subset size (1/3 fraud)")
    parser.add_argument("--workers", type=int, default=2)
    parser.add_argument(
        "--queue", action="store_true", help="use the batch queue instead of inline"
    )
    args = parser.parse_args()
    settings = get_settings()
    profile = args.profile or settings.model_profile

    ids = read_ids(settings.dev_sample_path)
    assert not set(ids) & eval_ids(), "dev sample overlaps eval ids"
    if args.n:
        with new_session() as session:
            gold = dict(
                session.execute(
                    select(Posting.job_id, Posting.gold_fraudulent).where(Posting.job_id.in_(ids))
                ).all()
            )
        fraud = [j for j in ids if gold.get(j)]
        legit = [j for j in ids if gold.get(j) is False]
        rng = random.Random(42)
        n_fraud = args.n // 3
        ids = rng.sample(fraud, n_fraud) + rng.sample(legit, args.n - n_fraud)

    with session_scope() as session:
        active = policy_service.get_active(session, settings.policy_id)
        run = run_service.create_run(
            session, "batch", active.id, profile, ids, params={"force": True, "purpose": "dev_eval"}
        )
        run_id = run.id
    print(f"dev eval run {run_id}: {len(ids)} dev postings, profile={profile}")
    if args.queue:
        run_service.dispatch_run(run_id)
    else:
        run_inline(run_id, args.workers)
    wait_for_run(run_id)
    with new_session() as session:
        report = compute_report(load_predictions(session, run_id))
    headline = report["metrics"]["nr_positive"]
    print(
        json.dumps(
            {
                "confusion_matrix": report["confusion_matrix"],
                "nr_positive": headline,
                "nr_negative": report["metrics"]["nr_negative"],
                "nr_rate": report["nr_rate"],
                "evidence": report["evidence"],
                "tiers": report["tiers"],
                "latency": report["latency"],
                "cost_per_1k": report["cost_per_1k_eval_mix"],
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
