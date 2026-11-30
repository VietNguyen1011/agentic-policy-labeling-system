"""Shared dataset access: EMSCAD CSV from Hugging Face, cached under data/raw/."""

from __future__ import annotations

import os
from pathlib import Path

import pandas as pd

from app.core.config import get_settings, read_ids

HF_URL = "https://huggingface.co/datasets/victor/real-or-fake-fake-jobposting-prediction/resolve/main/fake_job_postings.csv"
CSV_NAME = "fake_job_postings.csv"


def csv_path() -> Path:
    override = os.environ.get("DATASET_CSV")
    return Path(override) if override else get_settings().data_dir / "raw" / CSV_NAME


def ensure_csv(log=print) -> Path:
    path = csv_path()
    if path.exists():
        return path
    import httpx

    path.parent.mkdir(parents=True, exist_ok=True)
    log(f"downloading dataset from Hugging Face -> {path}")
    tmp = path.with_suffix(".part")
    with httpx.stream("GET", HF_URL, follow_redirects=True, timeout=120) as response:
        response.raise_for_status()
        with tmp.open("wb") as handle:
            for chunk in response.iter_bytes():
                handle.write(chunk)
    tmp.replace(path)
    return path


def read_dataset(log=print) -> pd.DataFrame:
    """All 17,880 rows; every column as str, missing values as "" (never 'nan')."""
    df = pd.read_csv(ensure_csv(log), dtype=str, keep_default_na=False)
    if "job_id" not in df.columns:
        # No job_id column: number the rows 1..N in file order, as the brief's ids assume.
        # check_eval_mapping() proves it (exactly 100 of the 400 eval ids must be fraudulent).
        df.insert(0, "job_id", [str(i + 1) for i in range(len(df))])
    df["job_id"] = df["job_id"].astype(str).str.strip()
    return df


def check_eval_mapping(df: pd.DataFrame) -> None:
    """Exactly 100 of the 400 eval ids must be fraudulent, or the id mapping is wrong."""
    eval_ids = set(read_ids(get_settings().eval_ids_path))
    subset = df[df["job_id"].isin(eval_ids)]
    fraud = int((subset["fraudulent"] == "1").sum())
    if len(subset) != 400 or fraud != 100:
        raise SystemExit(
            f"eval id mapping check FAILED: {len(subset)} rows found, {fraud} fraudulent (expected 400 / 100)"
        )
