"""Evaluation on the fixed 400 ids — the only script allowed to label them.

    python -m scripts.run_eval --profile cascade            # via the batch queue (workers)
    python -m scripts.run_eval --profile local --inline     # same service code, local threads
    python -m scripts.run_eval --baseline                   # classifier only, no LLM
    python -m scripts.run_eval --report-only 12             # rebuild artifacts for run 12

Writes results/run-<id>-<profile>/{metrics.json, predictions.jsonl, errors.md} and refreshes
the tables between the AUTO markers in RESULTS.md.
"""

from __future__ import annotations

import argparse
import json
from datetime import UTC, datetime

from sqlalchemy import select

from app.core.config import eval_ids, get_settings
from app.core.db import new_session, session_scope
from app.eval import report as eval_report
from app.eval.metrics import baseline_report
from app.eval.runner import create_eval_run, run_inline, wait_for_run
from app.models import Posting
from app.services import run_service, runtime


def run_baseline() -> None:
    settings = get_settings()
    bundle = runtime.baseline_bundle()
    if bundle is None:
        raise SystemExit("no baseline artifact: run `make seed` (scripts.train_baseline) first")
    from app.baseline.predict import score_rows

    with new_session() as session:
        rows = session.scalars(select(Posting).where(Posting.job_id.in_(eval_ids()))).all()
        records = [{c.name: getattr(r, c.name) for c in Posting.__table__.columns} for r in rows]
    gold = [bool(r["gold_fraudulent"]) for r in records]
    probabilities = score_rows(bundle, records)
    metrics = baseline_report(gold, probabilities, float(bundle["p_operating"]))
    report = {
        "meta": {
            "model_profile": "baseline",
            "models": ["tfidf+logreg"],
            "subset": False,
            "n": len(records),
            "trained_on": f"dev split ({bundle['n_train']} rows, sha256 {bundle['train_ids_sha256'][:12]})",
            "finished_at": datetime.now(UTC).isoformat(),
        },
        "n": len(records),
        "metrics": metrics,
    }
    out = settings.results_dir / "baseline"
    out.mkdir(parents=True, exist_ok=True)
    (out / "metrics.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    with (out / "predictions.jsonl").open("w", encoding="utf-8") as handle:
        for record, p in zip(records, probabilities, strict=True):
            handle.write(
                json.dumps(
                    {
                        "job_id": record["job_id"],
                        "gold": bool(record["gold_fraudulent"]),
                        "baseline_p": round(p, 5),
                    }
                )
                + "\n"
            )
    print(json.dumps(metrics, indent=2))


def finish(run_id: int) -> None:
    settings = get_settings()
    with new_session() as session:
        report, preds = eval_report.build_report(session, run_id)
        out_dir = eval_report.write_artifacts(session, report, preds, settings.results_dir)
    eval_report.update_results_md(settings.results_dir, settings.repo_root / "RESULTS.md")
    headline = report["metrics"]["nr_positive"]
    print(
        f"\nrun {run_id} ({report['meta']['model_profile']}, policy {report['meta']['policy_version']}): "
        f"P={headline['precision']:.3f} R={headline['recall']:.3f} F1={headline['f1']:.3f} "
        f"NR rate={report['nr_rate']:.3f} failed={report['failed']} "
        f"$/1k={report['cost_per_1k_eval_mix']:.3f} p50={report['latency']['agent_p50_ms']} ms"
    )
    print(f"artifacts: {out_dir}")


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--profile", default=None, help="model profile (config/models.yaml)")
    parser.add_argument("--policy-version", default=None, help="default: the active version")
    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="smoke test on the first N ids (reported as a subset)",
    )
    parser.add_argument(
        "--inline", action="store_true", help="label in this process instead of the batch queue"
    )
    parser.add_argument("--workers", type=int, default=4, help="threads for --inline")
    parser.add_argument(
        "--hardware", default=None, help="recorded in the report (useful for the local profile)"
    )
    parser.add_argument(
        "--baseline", action="store_true", help="score the baseline classifier only"
    )
    parser.add_argument("--report-only", type=int, default=None, metavar="RUN_ID")
    parser.add_argument(
        "--resume",
        type=int,
        default=None,
        metavar="RUN_ID",
        help="wait for an existing run, then report",
    )
    parser.add_argument(
        "--resume-inline",
        type=int,
        default=None,
        metavar="RUN_ID",
        help="finish an interrupted inline run (labels only the missing postings), then report",
    )
    args = parser.parse_args()

    if args.baseline:
        run_baseline()
        eval_report.update_results_md(
            get_settings().results_dir, get_settings().repo_root / "RESULTS.md"
        )
        return
    if args.report_only:
        finish(args.report_only)
        return
    if args.resume_inline:
        run_inline(args.resume_inline, args.workers)
        wait_for_run(args.resume_inline)
        finish(args.resume_inline)
        return
    if args.resume:
        wait_for_run(args.resume)
        finish(args.resume)
        return

    profile = args.profile or get_settings().model_profile
    with session_scope() as session:
        run = create_eval_run(
            session,
            profile,
            args.policy_version,
            args.limit,
            hardware=args.hardware,
            concurrency=args.workers if args.inline else get_settings().worker_concurrency,
        )
        run_id, total = run.id, run.total
    print(
        f"eval run {run_id}: {total} postings, profile={profile}, {'inline' if args.inline else 'batch queue'}"
    )
    if args.inline:
        run_inline(run_id, args.workers)
    else:
        run_service.dispatch_run(run_id)
    wait_for_run(run_id)
    finish(run_id)


if __name__ == "__main__":
    main()
