"""Features for the baseline classifier: TF-IDF over the text fields + binary metadata flags."""

from __future__ import annotations

import math
import re

import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline

from app.agent.types import TEXT_FIELDS

CONTACT_RE = {
    kind: re.compile(rf"#{kind}_[0-9a-f]+#", re.IGNORECASE) for kind in ("EMAIL", "PHONE", "URL")
}
META_COLUMNS = [
    "has_company_logo",
    "has_questions",
    "telecommuting",
    "empty_company_profile",
    "has_salary",
    "n_email",
    "n_phone",
    "n_url",
]


def _flag(value: object) -> float:
    if isinstance(value, str):
        return 1.0 if value.strip().lower() in {"1", "true", "t"} else 0.0
    return 1.0 if value else 0.0


def posting_text(row: dict) -> str:
    return "\n".join(f"[{f}] {row.get(f) or ''}" for f in TEXT_FIELDS)


def feature_row(row: dict) -> dict:
    text = posting_text(row)
    features = {
        "text": text,
        "has_company_logo": _flag(row.get("has_company_logo")),
        "has_questions": _flag(row.get("has_questions")),
        "telecommuting": _flag(row.get("telecommuting")),
        "empty_company_profile": 0.0 if str(row.get("company_profile") or "").strip() else 1.0,
        "has_salary": 1.0 if str(row.get("salary_range") or "").strip() else 0.0,
    }
    for kind, pattern in CONTACT_RE.items():
        features[f"n_{kind.lower()}"] = math.log1p(len(pattern.findall(text)))
    return features


def build_frame(rows: list[dict]) -> pd.DataFrame:
    return pd.DataFrame([feature_row(r) for r in rows], columns=["text", *META_COLUMNS])


def build_pipeline(C: float = 1.0) -> Pipeline:
    features = ColumnTransformer(
        [
            (
                "word",
                TfidfVectorizer(
                    ngram_range=(1, 2), max_features=50_000, min_df=2, sublinear_tf=True
                ),
                "text",
            ),
            (
                "char",
                TfidfVectorizer(
                    analyzer="char_wb",
                    ngram_range=(3, 5),
                    max_features=50_000,
                    min_df=3,
                    sublinear_tf=True,
                ),
                "text",
            ),
            ("meta", "passthrough", META_COLUMNS),
        ]
    )
    model = LogisticRegression(C=C, class_weight="balanced", solver="liblinear", max_iter=2000)
    return Pipeline([("features", features), ("model", model)])
