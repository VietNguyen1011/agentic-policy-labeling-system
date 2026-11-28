from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel

from app.agent.types import PolicyDoc


class PolicyVersionSummary(BaseModel):
    id: int
    policy_id: str
    version: str | None
    status: str
    is_active: bool
    content_hash: str
    parent_id: int | None
    change_note: str | None
    created_at: datetime
    published_at: datetime | None
    section_ids: list[str]


class PolicyVersionOut(PolicyVersionSummary):
    content: PolicyDoc
    yaml: str


class DraftCreate(BaseModel):
    from_version: str | None = None
    content: str | dict | None = None  # raw YAML/JSON text or an object
    change_note: str | None = None


class DraftUpdate(BaseModel):
    content: str | dict
    change_note: str | None = None


class PromptPreview(BaseModel):
    version_id: int
    prompt: str
    tokens: int


class DryRunIn(BaseModel):
    sample: Literal["dev_sample"] | int = "dev_sample"
    model_profile: str | None = None


class PublishIn(BaseModel):
    change_note: str | None = None
    relabel: Literal["none", "affected", "all"] = "none"
    window_days: int | None = None
    scope: Literal["labeled", "dev_sample", "demo_v2"] = "labeled"
    model_profile: str | None = None


class PublishOut(BaseModel):
    version: PolicyVersionSummary
    relabel_run_id: int | None
    relabel_plan: dict | None


class PolicyDiff(BaseModel):
    from_version: str
    to_version: str
    structural: dict
    prompt_diff: str
