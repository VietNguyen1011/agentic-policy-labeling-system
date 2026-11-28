"""Initial schema: postings, policy versions, runs, labels, reviews, current_labels view.

Revision ID: 0001_init
Revises:
Create Date: 2026-11-28
"""

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import ARRAY, JSONB

from alembic import op

revision = "0001_init"
down_revision = None
branch_labels = None
depends_on = None

CURRENT_LABELS_VIEW = """
CREATE VIEW current_labels AS
SELECT DISTINCT ON (l.job_id)
    l.id               AS label_id,
    l.job_id,
    l.policy_version_id,
    pv.version         AS policy_version,
    pv.is_active       AS is_active_version,
    l.model_profile,
    l.label,
    l.policy_sections,
    l.confidence,
    l.tier_used,
    l.cost_usd,
    l.latency_ms,
    l.created_at
FROM labels l
JOIN policy_versions pv ON pv.id = l.policy_version_id
LEFT JOIN labeling_runs r ON r.id = l.run_id
WHERE l.status = 'DONE'
  AND pv.status <> 'draft'
  AND (r.kind IS NULL OR r.kind <> 'dry_run')
ORDER BY l.job_id, pv.is_active DESC, l.created_at DESC, l.id DESC
"""


def upgrade() -> None:
    op.create_table(
        "postings",
        sa.Column("job_id", sa.Text(), primary_key=True),
        sa.Column("source", sa.Text(), nullable=False, server_default="emscad"),
        sa.Column("split", sa.String(8), nullable=False, server_default="live"),
        sa.Column("gold_fraudulent", sa.Boolean()),
        *[
            sa.Column(name, sa.Text(), server_default="")
            for name in (
                "title",
                "company_profile",
                "description",
                "requirements",
                "benefits",
                "location",
                "department",
                "salary_range",
                "employment_type",
                "required_experience",
                "required_education",
                "industry",
                "function",
            )
        ],
        sa.Column("telecommuting", sa.Boolean()),
        sa.Column("has_company_logo", sa.Boolean()),
        sa.Column("has_questions", sa.Boolean()),
        sa.Column("raw", JSONB(), nullable=False),
        sa.Column("text_hash", sa.Text(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.CheckConstraint("split IN ('eval','dev','live')", name="postings_split_check"),
    )
    op.create_index("ix_postings_split", "postings", ["split"])
    op.create_index("ix_postings_created_at", "postings", ["created_at"])

    op.create_table(
        "policy_versions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("policy_id", sa.Text(), nullable=False),
        sa.Column("version", sa.Text()),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("content", JSONB(), nullable=False),
        sa.Column("content_hash", sa.Text(), nullable=False),
        sa.Column("parent_id", sa.Integer(), sa.ForeignKey("policy_versions.id")),
        sa.Column("change_note", sa.Text()),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column("published_at", sa.DateTime(timezone=True)),
        sa.CheckConstraint(
            "status IN ('draft','published','archived')", name="policy_versions_status_check"
        ),
        sa.UniqueConstraint("policy_id", "version", name="policy_versions_policy_id_version_key"),
    )
    op.create_index(
        "one_active_policy",
        "policy_versions",
        ["policy_id"],
        unique=True,
        postgresql_where=sa.text("is_active"),
    )

    op.create_table(
        "labeling_runs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column(
            "policy_version_id", sa.Integer(), sa.ForeignKey("policy_versions.id"), nullable=False
        ),
        sa.Column("model_profile", sa.Text(), nullable=False),
        sa.Column("params", JSONB(), nullable=False, server_default="{}"),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("total", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("done", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("failed", sa.Integer(), nullable=False, server_default="0"),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column("finished_at", sa.DateTime(timezone=True)),
        sa.CheckConstraint(
            "kind IN ('realtime','batch','backfill','eval','dry_run')",
            name="labeling_runs_kind_check",
        ),
        sa.CheckConstraint(
            "status IN ('queued','running','done','failed','cancelled')",
            name="labeling_runs_status_check",
        ),
    )

    op.create_table(
        "labels",
        sa.Column("id", sa.BigInteger(), primary_key=True),
        sa.Column("job_id", sa.Text(), sa.ForeignKey("postings.job_id"), nullable=False),
        sa.Column(
            "policy_version_id", sa.Integer(), sa.ForeignKey("policy_versions.id"), nullable=False
        ),
        sa.Column("run_id", sa.Integer(), sa.ForeignKey("labeling_runs.id")),
        sa.Column("model_profile", sa.Text(), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("label", sa.String(16)),
        sa.Column("policy_sections", ARRAY(sa.Text()), nullable=False, server_default="{}"),
        sa.Column("evidence_spans", JSONB(), nullable=False, server_default="[]"),
        sa.Column("section_results", JSONB(), nullable=False, server_default="[]"),
        sa.Column("guidance_applied", ARRAY(sa.Text()), nullable=False, server_default="{}"),
        sa.Column("rationale", sa.Text()),
        sa.Column("confidence", sa.Float()),
        sa.Column("tier_used", sa.SmallInteger()),
        sa.Column("tier1_label", sa.String(16)),
        sa.Column("models_used", ARRAY(sa.Text())),
        sa.Column("input_tokens", sa.Integer()),
        sa.Column("output_tokens", sa.Integer()),
        sa.Column("cached_tokens", sa.Integer()),
        sa.Column("cost_usd", sa.Numeric(12, 8)),
        sa.Column("latency_ms", sa.Integer()),
        sa.Column("queue_ms", sa.Integer()),
        sa.Column("trace", JSONB()),
        sa.Column("trace_id", sa.Text()),
        sa.Column("baseline_p", sa.Float()),
        sa.Column("escalation_reason", sa.Text()),
        sa.Column("error", sa.Text()),
        sa.Column("enqueued_at", sa.DateTime(timezone=True)),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.CheckConstraint("status IN ('PENDING','DONE','FAILED')", name="labels_status_check"),
        sa.CheckConstraint(
            "label IN ('VIOLATING','ALLOWED','NEEDS_REVIEW')", name="labels_label_check"
        ),
        sa.UniqueConstraint(
            "job_id", "policy_version_id", "model_profile", "run_id", name="labels_idempotency_key"
        ),
    )
    op.create_index("ix_labels_job_created", "labels", ["job_id", "created_at"])
    op.create_index("ix_labels_version_label", "labels", ["policy_version_id", "label"])
    op.create_index("ix_labels_sections", "labels", ["policy_sections"], postgresql_using="gin")
    op.create_index("ix_labels_run", "labels", ["run_id"])

    op.create_table(
        "reviews",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("label_id", sa.BigInteger(), sa.ForeignKey("labels.id"), nullable=False),
        sa.Column("reviewer", sa.Text(), nullable=False, server_default="analyst"),
        sa.Column("decision", sa.String(16), nullable=False),
        sa.Column("sections", ARRAY(sa.Text()), nullable=False, server_default="{}"),
        sa.Column("note", sa.Text()),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.CheckConstraint("decision IN ('VIOLATING','ALLOWED')", name="reviews_decision_check"),
    )

    op.execute(CURRENT_LABELS_VIEW)


def downgrade() -> None:
    op.execute("DROP VIEW IF EXISTS current_labels")
    op.drop_table("reviews")
    op.drop_table("labels")
    op.drop_table("labeling_runs")
    op.drop_table("policy_versions")
    op.drop_table("postings")
