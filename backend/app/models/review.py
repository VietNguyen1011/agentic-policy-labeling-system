from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base


class Review(Base):
    """An analyst override of a label (the feedback loop for golden sets and policy changes)."""

    __tablename__ = "reviews"
    __table_args__ = (
        CheckConstraint("decision IN ('VIOLATING','ALLOWED')", name="reviews_decision_check"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    label_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("labels.id"), nullable=False)
    reviewer: Mapped[str] = mapped_column(
        Text, nullable=False, default="analyst", server_default="analyst"
    )
    decision: Mapped[str] = mapped_column(String(16), nullable=False)
    sections: Mapped[list[str]] = mapped_column(
        ARRAY(Text), nullable=False, default=list, server_default="{}"
    )
    note: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
