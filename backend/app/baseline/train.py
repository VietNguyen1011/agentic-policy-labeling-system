"""Train the baseline on the DEV split only (never eval ids).

Picks C by 5-fold stratified CV (PR-AUC), then chooses two thresholds on the out-of-fold
predictions — both on dev data:
  * p_escalate: highest threshold with recall >= 0.9 (router: catch tier-1 misses)
  * p_operating: threshold with the best F1 (used when the baseline is scored as a system)
"""

from __future__ import annotations

import hashlib
from datetime import UTC, datetime

import numpy as np
import pandas as pd
import sklearn
from sklearn.metrics import average_precision_score, precision_recall_curve
from sklearn.model_selection import StratifiedKFold, cross_val_predict

from app.baseline.features import build_frame, build_pipeline


class LeakageError(AssertionError):
    pass


def build_training_frame(df: pd.DataFrame, eval_ids: set[str]) -> pd.DataFrame:
    """Rows usable for training: everything except the eval ids. Asserts the guarantee."""
    train = df[~df["job_id"].astype(str).isin(eval_ids)].copy()
    leaked = set(train["job_id"].astype(str)) & eval_ids
    if leaked:
        raise LeakageError(f"{len(leaked)} eval ids in the training frame")
    return train


def ids_hash(job_ids: list[str]) -> str:
    return hashlib.sha256("\n".join(sorted(job_ids)).encode()).hexdigest()


def threshold_for_recall(y: np.ndarray, p: np.ndarray, target_recall: float) -> float:
    precision, recall, thresholds = precision_recall_curve(y, p)
    ok = [t for r, t in zip(recall[:-1], thresholds, strict=True) if r >= target_recall]
    return float(max(ok)) if ok else float(thresholds.min())


def threshold_best_f1(y: np.ndarray, p: np.ndarray) -> float:
    precision, recall, thresholds = precision_recall_curve(y, p)
    f1 = 2 * precision[:-1] * recall[:-1] / np.maximum(precision[:-1] + recall[:-1], 1e-12)
    return float(thresholds[int(np.argmax(f1))])


def train(
    df: pd.DataFrame,
    eval_ids: set[str],
    c_grid: tuple[float, ...] = (0.3, 1.0, 3.0),
    folds: int = 5,
    seed: int = 42,
    target_recall: float = 0.9,
    log=print,
) -> dict:
    frame_rows = build_training_frame(df, eval_ids)
    rows = frame_rows.to_dict(orient="records")
    X = build_frame(rows)
    y = frame_rows["fraudulent"].astype(int).to_numpy()
    cv = StratifiedKFold(n_splits=folds, shuffle=True, random_state=seed)

    best: tuple[float, float, np.ndarray] | None = None
    scores: dict[str, float] = {}
    for C in c_grid:
        oof = cross_val_predict(build_pipeline(C), X, y, cv=cv, method="predict_proba", n_jobs=-1)[
            :, 1
        ]
        score = float(average_precision_score(y, oof))
        scores[str(C)] = round(score, 4)
        log(f"  C={C}: CV PR-AUC={score:.4f}")
        if best is None or score > best[1]:
            best = (C, score, oof)
    assert best is not None
    C, score, oof = best

    p_escalate = threshold_for_recall(y, oof, target_recall)
    p_operating = threshold_best_f1(y, oof)
    log(
        f"  chosen C={C}; p_escalate={p_escalate:.4f} (recall>={target_recall}); p_operating={p_operating:.4f} (best F1)"
    )

    model = build_pipeline(C).fit(X, y)
    job_ids = frame_rows["job_id"].astype(str).tolist()
    return {
        "pipeline": model,
        "sklearn_version": sklearn.__version__,
        "train_ids_sha256": ids_hash(job_ids),
        "n_train": len(job_ids),
        "n_train_fraud": int(y.sum()),
        "C": C,
        "cv_pr_auc": score,
        "cv_scores": scores,
        "p_escalate": p_escalate,
        "p_operating": p_operating,
        "target_recall": target_recall,
        "trained_at": datetime.now(UTC).isoformat(),
    }
