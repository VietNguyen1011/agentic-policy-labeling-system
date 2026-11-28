"""Train the TF-IDF + LR baseline on the dev split -> backend/artifacts/baseline.joblib.

python -m scripts.train_baseline
"""

from __future__ import annotations

import time

import joblib

from app.baseline.train import train
from app.core.config import get_settings, read_ids
from scripts.dataset import read_dataset


def main() -> None:
    settings = get_settings()
    started = time.perf_counter()
    df = read_dataset()
    eval_ids = set(read_ids(settings.eval_ids_path))
    print(f"training baseline on {len(df) - len(eval_ids)} dev rows (eval ids excluded)")
    bundle = train(df, eval_ids)
    settings.artifacts_dir.mkdir(parents=True, exist_ok=True)
    joblib.dump(bundle, settings.baseline_path, compress=3)
    print(
        f"saved {settings.baseline_path} in {time.perf_counter() - started:.0f}s (CV PR-AUC {bundle['cv_pr_auc']:.3f})"
    )


if __name__ == "__main__":
    main()
