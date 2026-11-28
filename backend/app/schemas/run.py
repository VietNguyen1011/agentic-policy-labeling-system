from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel


class RunOut(BaseModel):
    id: int
    kind: str
    policy_version_id: int
    policy_version: str | None
    model_profile: str
    status: str
    total: int
    done: int
    failed: int
    params: dict
    created_at: datetime
    finished_at: datetime | None


class FlipRow(BaseModel):
    job_id: str
    title: str
    before: str | None
    after: str | None
    before_sections: list[str]
    after_sections: list[str]


class DryRunReport(BaseModel):
    run: RunOut
    flips: list[FlipRow]
    flip_counts: dict[str, int]
    cost_usd: float
    done: int
