from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field

from app.agent.types import AgentResult, Label


class PostingIn(BaseModel):
    """A posting submitted by the marketplace. job_id is generated when omitted."""

    job_id: str | None = Field(default=None, max_length=64)
    title: str = ""
    company_profile: str = ""
    description: str = ""
    requirements: str = ""
    benefits: str = ""
    location: str = ""
    department: str = ""
    salary_range: str = ""
    employment_type: str = ""
    required_experience: str = ""
    required_education: str = ""
    industry: str = ""
    function: str = ""
    telecommuting: bool | None = None
    has_company_logo: bool | None = None
    has_questions: bool | None = None


class SubmitAccepted(BaseModel):
    job_id: str
    label_id: int
    status: str
    label_url: str


class BatchIn(BaseModel):
    postings: list[PostingIn] | None = Field(default=None, max_length=1000)
    job_ids: list[str] | None = Field(default=None, max_length=20000)
    model_profile: str | None = None
    force: bool = False


class RunAccepted(BaseModel):
    run_id: int
    total: int


class CurrentLabelSummary(BaseModel):
    label_id: int
    label: Label | None
    policy_sections: list[str]
    confidence: float | None
    tier_used: int | None
    policy_version: str | None
    model_profile: str
    stale: bool
    created_at: datetime


class PostingListItem(BaseModel):
    job_id: str
    title: str
    company: str
    location: str
    split: str
    gold_fraudulent: bool | None
    created_at: datetime
    current: CurrentLabelSummary | None


class PostingList(BaseModel):
    items: list[PostingListItem]
    total: int
    page: int
    page_size: int
    counts: dict[str, int]  # label -> count under the current filters (except the label filter)
    section_counts: dict[str, int]


class LabelHistoryItem(BaseModel):
    label_id: int
    policy_version: str | None
    policy_version_id: int
    model_profile: str
    status: str
    label: Label | None
    policy_sections: list[str]
    confidence: float | None
    run_id: int | None
    run_kind: str | None
    created_at: datetime


class ReviewOut(BaseModel):
    id: int
    label_id: int
    reviewer: str
    decision: str
    sections: list[str]
    note: str | None
    created_at: datetime


class PostingDetail(BaseModel):
    job_id: str
    split: str
    gold_fraudulent: bool | None
    source: str
    fields: dict[str, str]
    metadata: dict[str, str | bool | None]
    created_at: datetime
    current: AgentResult | None
    current_label_id: int | None
    current_trace_id: str | None
    stale: bool
    active_policy_version: str | None
    history: list[LabelHistoryItem]
    reviews: list[ReviewOut]
