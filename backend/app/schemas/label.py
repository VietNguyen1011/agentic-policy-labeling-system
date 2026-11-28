from __future__ import annotations

from typing import Literal

from pydantic import BaseModel

from app.agent.types import AgentResult


class LabelOut(AgentResult):
    label_id: int
    label_status: Literal["PENDING", "DONE", "FAILED"]  # row status; PENDING while queued/running
    run_id: int | None = None
    trace_id: str | None = None
    queue_ms: int | None = None


class ReviewIn(BaseModel):
    decision: Literal["VIOLATING", "ALLOWED"]
    sections: list[str] = []
    note: str | None = None
    reviewer: str = "analyst"
