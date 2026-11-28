"""Evaluation runs over the fixed 400 ids. Reports are computed on read from labels + gold."""

from __future__ import annotations

import json

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.db import get_db
from app.eval import report as eval_report
from app.eval.runner import create_eval_run
from app.schemas.eval import EvalRunIn
from app.schemas.posting import RunAccepted
from app.services import run_service

router = APIRouter(prefix="/eval", tags=["eval"])


@router.post("/runs", response_model=RunAccepted, status_code=status.HTTP_202_ACCEPTED)
def start_eval(body: EvalRunIn, db: Session = Depends(get_db)) -> RunAccepted:
    run = create_eval_run(db, body.model_profile, body.policy_version, body.limit)
    db.commit()
    run_service.dispatch_run(run.id)
    return RunAccepted(run_id=run.id, total=run.total)


@router.get("/runs")
def list_eval_runs(db: Session = Depends(get_db)) -> list[dict]:
    """Every eval run with its headline numbers (NR counted as flagged)."""
    rows = []
    for run in run_service.list_runs(db, limit=100, kind="eval"):
        report, _ = eval_report.build_report(db, run.id)
        headline = report["metrics"]["nr_positive"]
        rows.append(
            {
                "meta": report["meta"],
                "n": report["n"],
                "done": run.done,
                "failed": run.failed,
                "precision": headline["precision"],
                "recall": headline["recall"],
                "f1": headline["f1"],
                "nr_rate": report["nr_rate"],
                "cost_per_1k_eval_mix": report["cost_per_1k_eval_mix"],
                "cost_per_1k_at_prevalence": report["cost_per_1k_at_prevalence"],
                "latency": report["latency"],
                "escalation_rate": report["tiers"].get("escalation_rate"),
            }
        )
    return rows


@router.get("/runs/{run_id}/report")
def get_report(run_id: int, db: Session = Depends(get_db)) -> dict:
    report, _ = eval_report.build_report(db, run_id)
    return report


@router.get("/baseline")
def baseline_metrics() -> dict | None:
    """The baseline classifier's eval metrics, written by `run_eval.py --baseline`."""
    results = sorted(get_settings().results_dir.glob("*baseline*/metrics.json"))
    if not results:
        return None
    return json.loads(results[-1].read_text(encoding="utf-8"))
