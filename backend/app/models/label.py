from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base


class Label(Base):
    """One labeling attempt of one posting under one policy version. Append-only."""

    __tablename__ = "labels"
    __table_args__ = (
        CheckConstraint("status IN ('PENDING','DONE','FAILED')", name="labels_status_check"),
        CheckConstraint(
            "label IN ('VIOLATING','ALLOWED','NEEDS_REVIEW')", name="labels_label_check"
        ),
        UniqueConstraint(
            "job_id", "policy_version_id", "model_profile", "run_id", name="labels_idempotency_key"
        ),
        Index("ix_labels_job_created", "job_id", "created_at"),
        Index("ix_labels_version_label", "policy_version_id", "label"),
        Index("ix_labels_sections", "policy_sections", postgresql_using="gin"),
        Index("ix_labels_run", "run_id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    job_id: Mapped[str] = mapped_column(ForeignKey("postings.job_id"), nullable=False)
    policy_version_id: Mapped[int] = mapped_column(ForeignKey("policy_versions.id"), nullable=False)
    run_id: Mapped[int | None] = mapped_column(ForeignKey("labeling_runs.id"))
    model_profile: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    label: Mapped[str | None] = mapped_column(String(16))
    policy_sections: Mapped[list[str]] = mapped_column(
        ARRAY(Text), nullable=False, default=list, server_default="{}"
    )
    evidence_spans: Mapped[list] = mapped_column(
        JSONB, nullable=False, default=list, server_default="[]"
    )
    section_results: Mapped[list] = mapped_column(
        JSONB, nullable=False, default=list, server_default="[]"
    )
    guidance_applied: Mapped[list[str]] = mapped_column(
        ARRAY(Text), nullable=False, default=list, server_default="{}"
    )
    rationale: Mapped[str | None] = mapped_column(Text)
    confidence: Mapped[float | None] = mapped_column(Float)
    tier_used: Mapped[int | None] = mapped_column(SmallInteger)
    tier1_label: Mapped[str | None] = mapped_column(String(16))
    models_used: Mapped[list[str] | None] = mapped_column(ARRAY(Text))
    input_tokens: Mapped[int | None] = mapped_column(Integer)
    output_tokens: Mapped[int | None] = mapped_column(Integer)
    cached_tokens: Mapped[int | None] = mapped_column(Integer)
    cost_usd: Mapped[float | None] = mapped_column(Numeric(12, 8, asdecimal=False))
    latency_ms: Mapped[int | None] = mapped_column(Integer)  # agent time
    queue_ms: Mapped[int | None] = mapped_column(Integer)  # enqueue -> start
    trace: Mapped[list | None] = mapped_column(JSONB)  # TraceStep[]
    trace_id: Mapped[str | None] = mapped_column(Text)  # OpenTelemetry trace id (32 hex)
    baseline_p: Mapped[float | None] = mapped_column(Float)  # router signal, for analysis only
    escalation_reason: Mapped[str | None] = mapped_column(Text)
    error: Mapped[str | None] = mapped_column(Text)
    enqueued_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
