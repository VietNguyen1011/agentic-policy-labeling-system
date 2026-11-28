"""`make seed`: policy v1, dataset, dev sample, baseline, and pre-computed demo labels.

python -m scripts.seed            # everything (skips steps already done)
python -m scripts.seed --if-empty # used by the compose `seed` service on first start
"""

from __future__ import annotations

import argparse

from sqlalchemy import func, select

from app.core.config import get_settings
from app.core.db import session_scope
from app.models import Label, Posting
from scripts import bootstrap, build_dev_sample, import_seed, load_dataset, train_baseline


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--if-empty", action="store_true", help="skip dataset load when postings exist"
    )
    parser.add_argument(
        "--retrain", action="store_true", help="retrain the baseline even if the artifact exists"
    )
    args = parser.parse_args()
    settings = get_settings()

    bootstrap.main()

    with session_scope() as session:
        postings = session.scalar(select(func.count()).select_from(Posting)) or 0
    if postings and args.if_empty:
        print(f"{postings} postings already loaded")
    else:
        load_dataset.main()

    if not settings.dev_sample_path.exists():
        build_dev_sample.main()
    else:
        print(f"dev sample present: {settings.dev_sample_path.name}")

    with session_scope() as session:
        labels = session.scalar(select(func.count()).select_from(Label)) or 0
    seed_file = settings.data_dir / "seed_labels.jsonl"
    if labels == 0 and seed_file.exists():
        import_seed.main(seed_file)
    # last: training takes minutes, and the UI is already usable with the imported labels
    if args.retrain or not settings.baseline_path.exists():
        train_baseline.main()
    else:
        print(f"baseline present: {settings.baseline_path.name}")
    print("seed complete")


if __name__ == "__main__":
    main()
