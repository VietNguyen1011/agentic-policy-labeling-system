from __future__ import annotations

from pydantic import BaseModel


class EvalRunIn(BaseModel):
    model_profile: str
    policy_version: str | None = None  # default: active
    limit: int | None = None  # for smoke tests only; reported as a subset
