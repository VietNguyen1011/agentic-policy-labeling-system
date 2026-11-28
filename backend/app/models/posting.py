from __future__ import annotations

from datetime import datetime

from sqlalchemy import Boolean, CheckConstraint, DateTime, Index, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base


class Posting(Base):
    __tablename__ = "postings"
    __table_args__ = (
        CheckConstraint("split IN ('eval','dev','live')", name="postings_split_check"),
        Index("ix_postings_split", "split"),
        Index("ix_postings_created_at", "created_at"),
    )

    job_id: Mapped[str] = mapped_column(Text, primary_key=True)
    source: Mapped[str] = mapped_column(
        Text, nullable=False, default="emscad", server_default="emscad"
    )
    split: Mapped[str] = mapped_column(
        String(8), nullable=False, default="live", server_default="live"
    )
    gold_fraudulent: Mapped[bool | None] = mapped_column(Boolean)

    title: Mapped[str] = mapped_column(Text, default="", server_default="")
    company_profile: Mapped[str] = mapped_column(Text, default="", server_default="")
    description: Mapped[str] = mapped_column(Text, default="", server_default="")
    requirements: Mapped[str] = mapped_column(Text, default="", server_default="")
    benefits: Mapped[str] = mapped_column(Text, default="", server_default="")

    location: Mapped[str] = mapped_column(Text, default="", server_default="")
    department: Mapped[str] = mapped_column(Text, default="", server_default="")
    salary_range: Mapped[str] = mapped_column(Text, default="", server_default="")
    employment_type: Mapped[str] = mapped_column(Text, default="", server_default="")
    required_experience: Mapped[str] = mapped_column(Text, default="", server_default="")
    required_education: Mapped[str] = mapped_column(Text, default="", server_default="")
    industry: Mapped[str] = mapped_column(Text, default="", server_default="")
    function: Mapped[str] = mapped_column(Text, default="", server_default="")

    telecommuting: Mapped[bool | None] = mapped_column(Boolean)
    has_company_logo: Mapped[bool | None] = mapped_column(Boolean)
    has_questions: Mapped[bool | None] = mapped_column(Boolean)

    raw: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    text_hash: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
