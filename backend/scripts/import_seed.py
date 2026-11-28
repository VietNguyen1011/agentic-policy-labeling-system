"""Import data/seed_labels.jsonl (written by export_seed.py) into an empty database.

Labels are attached to the local v1 only if its content hash matches the exported one,
so imported results always correspond to the policy text they were produced under.
"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

from sqlalchemy import select

from app.core.config import get_settings
from app.core.db import session_scope
from app.models import Label, LabelingRun, PolicyVersion, Posting

DATETIME_KEYS = ("created_at", "finished_at", "enqueued_at")


def _parse_dates(item: dict) -> dict:
    for key in DATETIME_KEYS:
        if isinstance(item.get(key), str):
            item[key] = datetime.fromisoformat(item[key])
    return item


def main(path: Path | None = None) -> None:
    settings = get_settings()
    path = path or settings.data_dir / "seed_labels.jsonl"
    lines = [
        json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()
    ]
    meta = lines[0]
    with session_scope() as session:
        v1 = session.scalar(
            select(PolicyVersion).where(
                PolicyVersion.policy_id == settings.policy_id, PolicyVersion.version == "v1"
            )
        )
        if v1 is None or v1.content_hash != meta["policy_hash"]:
            print("seed labels skipped: local v1 differs from the exported policy")
            return
        known = set(session.scalars(select(Posting.job_id)))
        run_ids: dict[int, int] = {}
        n_labels = 0
        for item in lines[1:]:
            item = _parse_dates(item)
            kind = item.pop("type")
            if kind == "run":
                ref = item.pop("ref")
                run = LabelingRun(policy_version_id=v1.id, **item)
                session.add(run)
                session.flush()
                run_ids[ref] = run.id
            elif kind == "label" and item["job_id"] in known:
                ref = item.pop("run_ref")
                session.add(Label(policy_version_id=v1.id, run_id=run_ids[ref], **item))
                n_labels += 1
    print(f"imported {len(run_ids)} runs / {n_labels} labels from {path.name}")


if __name__ == "__main__":
    main()
