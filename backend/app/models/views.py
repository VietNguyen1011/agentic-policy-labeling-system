"""Read-only mapping of the `current_labels` view (created in migration 0001_init).

Kept on a separate MetaData so `Base.metadata.create_all` never tries to create it as a table.
"""

from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Float,
    Integer,
    MetaData,
    Numeric,
    SmallInteger,
    Table,
    Text,
)
from sqlalchemy.dialects.postgresql import ARRAY

view_metadata = MetaData()

current_labels = Table(
    "current_labels",
    view_metadata,
    Column("label_id", Integer),
    Column("job_id", Text),
    Column("policy_version_id", Integer),
    Column("policy_version", Text),
    Column("is_active_version", Boolean),
    Column("model_profile", Text),
    Column("label", Text),
    Column("policy_sections", ARRAY(Text)),
    Column("confidence", Float),
    Column("tier_used", SmallInteger),
    Column("cost_usd", Numeric(12, 8, asdecimal=False)),
    Column("latency_ms", Integer),
    Column("created_at", DateTime(timezone=True)),
)
