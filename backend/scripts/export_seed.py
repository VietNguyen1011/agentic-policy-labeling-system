"""Export real labels to data/seed_labels.jsonl so reviewers without API keys see real results.

Exports every finished run (eval, batch; dry runs excluded) and its labels produced under
policy v1. Runs of the scripted `fake` profile are skipped.

    python -m scripts.export_seed
"""

from __future__ import annotations

import json
from pathlib import Path

from sqlalchemy import select

from app.core.config import get_settings
from app.core.db import session_scope
from app.models import Label, LabelingRun, PolicyVersion

LABEL_COLUMNS = [
    c.name for c in Label.__table__.columns if c.name not in ("id", "run_id", "policy_version_id")
]
RUN_COLUMNS = [
    "kind",
    "model_profile",
    "params",
    "status",
    "total",
    "done",
    "failed",
    "created_at",
    "finished_at",
]


def _jsonable(value: object) -> object:
    if hasattr(value, "isoformat"):
        return value.isoformat()
    return value


def main(out: Path | None = None, include_fake: bool = False) -> None:
    """Finished runs only. Runs of the scripted `fake` profile are left out unless asked
    for (tests): the seed is there to show real model output."""
    settings = get_settings()
    out = out or settings.data_dir / "seed_labels.jsonl"
    with session_scope() as session:
        v1 = session.scalar(
            select(PolicyVersion).where(
                PolicyVersion.policy_id == settings.policy_id, PolicyVersion.version == "v1"
            )
        )
        if v1 is None:
            raise SystemExit("no v1 policy version")
        query = select(LabelingRun).where(
            LabelingRun.policy_version_id == v1.id,
            LabelingRun.kind.in_(["eval", "batch"]),
            LabelingRun.status.in_(["done", "failed"]),
        )
        if not include_fake:
            query = query.where(LabelingRun.model_profile != "fake")
        runs = list(session.scalars(query.order_by(LabelingRun.id)))
        n_labels = 0
        with out.open("w", encoding="utf-8") as handle:
            handle.write(
                json.dumps({"type": "meta", "policy_version": "v1", "policy_hash": v1.content_hash})
                + "\n"
            )
            for run in runs:
                handle.write(
                    json.dumps(
                        {
                            "type": "run",
                            "ref": run.id,
                            **{c: _jsonable(getattr(run, c)) for c in RUN_COLUMNS},
                        }
                    )
                    + "\n"
                )
                for label in session.scalars(
                    select(Label).where(Label.run_id == run.id, Label.status == "DONE")
                ):
                    handle.write(
                        json.dumps(
                            {
                                "type": "label",
                                "run_ref": run.id,
                                **{c: _jsonable(getattr(label, c)) for c in LABEL_COLUMNS},
                            }
                        )
                        + "\n"
                    )
                    n_labels += 1
    print(f"exported {len(runs)} runs / {n_labels} labels to {out}")


if __name__ == "__main__":
    main()
