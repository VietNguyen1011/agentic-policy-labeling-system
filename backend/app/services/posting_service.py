"""Posting ingest shared by the API and the dataset loader."""

from __future__ import annotations

import hashlib
import math
import uuid

from sqlalchemy.orm import Session

from app.agent.types import FLAG_FIELDS, METADATA_FIELDS, TEXT_FIELDS
from app.core.config import eval_ids
from app.models import Posting

STRING_FIELDS = (*TEXT_FIELDS, *METADATA_FIELDS)


class ReservedIdError(ValueError):
    """Eval ids are reserved for scripts/run_eval.py (no-leakage rule)."""


def clean_str(value: object) -> str:
    """NaN/None -> "" (never the literal 'nan'); everything else as str."""
    if value is None:
        return ""
    if isinstance(value, float) and math.isnan(value):
        return ""
    text = str(value)
    return "" if text.lower() == "nan" else text


def clean_flag(value: object) -> bool | None:
    if value is None or (isinstance(value, float) and math.isnan(value)) or value == "":
        return None
    if isinstance(value, str):
        return value.strip().lower() in {"1", "true", "t", "yes"}
    return bool(value)


def text_hash(values: dict) -> str:
    joined = "\x1f".join(values.get(f, "") for f in TEXT_FIELDS)
    return hashlib.sha256(joined.encode("utf-8")).hexdigest()


def posting_values(data: dict) -> dict:
    values: dict = {f: clean_str(data.get(f)) for f in STRING_FIELDS}
    values.update({f: clean_flag(data.get(f)) for f in FLAG_FIELDS})
    return values


def new_job_id() -> str:
    return f"live-{uuid.uuid4().hex[:10]}"


def upsert_posting(
    session: Session,
    data: dict,
    *,
    split: str = "live",
    gold: bool | None = None,
    source: str = "api",
    allow_eval: bool = False,
) -> Posting:
    job_id = clean_str(data.get("job_id")) or new_job_id()
    if not allow_eval and job_id in eval_ids():
        raise ReservedIdError(f"job_id {job_id} is reserved for the evaluation set")
    values = posting_values(data)
    raw = {
        k: (clean_str(v) if not isinstance(v, bool | int | type(None)) else v)
        for k, v in data.items()
    }
    row = session.get(Posting, job_id)
    if row is None:
        row = Posting(
            job_id=job_id,
            split=split,
            gold_fraudulent=gold,
            source=source,
            raw=raw,
            text_hash=text_hash(values),
            **values,
        )
        session.add(row)
    else:
        for key, value in values.items():
            setattr(row, key, value)
        row.raw = raw
        row.text_hash = text_hash(values)
    session.flush()
    return row
