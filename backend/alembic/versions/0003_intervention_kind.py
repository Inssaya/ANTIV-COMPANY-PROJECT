# Built by Yassine Sinif - AI & Data Engineer Intern - Aptiv, Tangier
# Development period: 1 July 2026 - 21 August 2026

"""Add intervention_kind (corrective / preventive) to interventions.

First-class distinction between an unplanned breakdown (corrective = a failure)
and planned maintenance (preventive = not a failure), instead of inferring it from
the failure_type string. Existing rows are backfilled: anything whose failure_type
was 'Preventive' becomes preventive, everything else corrective.

Create Date: 2026-07-14
"""
from alembic import op
import sqlalchemy as sa

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None

intervention_kind = sa.Enum("corrective", "preventive", name="intervention_kind")


def upgrade() -> None:
    bind = op.get_bind()
    intervention_kind.create(bind, checkfirst=True)
    op.add_column(
        "interventions",
        sa.Column("kind", intervention_kind, nullable=False, server_default="corrective"),
    )
    # Backfill: legacy convention was failure_type == 'Preventive' for planned work.
    op.execute("UPDATE interventions SET kind = 'preventive' WHERE failure_type = 'Preventive'")
    op.create_index("ix_interventions_kind", "interventions", ["kind"])


def downgrade() -> None:
    op.drop_index("ix_interventions_kind", table_name="interventions")
    op.drop_column("interventions", "kind")
    intervention_kind.drop(op.get_bind(), checkfirst=True)
