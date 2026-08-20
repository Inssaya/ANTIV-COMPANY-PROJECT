# Built by Yassine Sinif - AI & Data Engineer Intern - Aptiv, Tangier
# Development period: 1 July 2026 - 21 August 2026

"""Predictive Maintenance Module: model_versions, predictions, prediction_config.

Additive migration — introduces no change to existing tables, so an existing
deployment upgrades cleanly with `alembic upgrade head`.

Create Date: 2026-07-14
"""
from alembic import op
import sqlalchemy as sa

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "model_versions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(80), nullable=False, unique=True),
        sa.Column("level", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("algorithm", sa.String(60), nullable=False, server_default="weibull"),
        sa.Column("is_champion", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("metrics", sa.Text(), nullable=True),
        sa.Column("artifact_path", sa.String(255), nullable=True),
        sa.Column("notes", sa.Text(), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )

    op.create_table(
        "predictions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("equipment_id", sa.Integer(), sa.ForeignKey("equipment.id"), nullable=False),
        sa.Column("run_date", sa.DateTime(timezone=True), nullable=False),
        sa.Column("score", sa.Numeric(6, 4), nullable=False),
        sa.Column("risk_level", sa.String(10), nullable=False),
        sa.Column("horizon_days", sa.Integer(), nullable=False, server_default="7"),
        sa.Column("model_version", sa.String(80), nullable=False),
        # Reliability figures snapshotted at scoring time (fast read path, NFR-03).
        sa.Column("mtbf_days", sa.Numeric(10, 2), nullable=True),
        sa.Column("days_since_last_failure", sa.Numeric(10, 2), nullable=True),
        sa.Column("n_failures", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("last_failure_type", sa.String(60), nullable=True),
        sa.Column("top_factors", sa.Text(), nullable=False, server_default="[]"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_predictions_run_date", "predictions", ["run_date"])
    op.create_index("ix_predictions_equipment_run", "predictions", ["equipment_id", "run_date"])

    op.create_table(
        "prediction_config",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("red_threshold", sa.Numeric(4, 3), nullable=False, server_default="0.66"),
        sa.Column("orange_threshold", sa.Numeric(4, 3), nullable=False, server_default="0.33"),
        sa.Column("horizon_days", sa.Integer(), nullable=False, server_default="7"),
        sa.Column(
            "champion_model_version_id",
            sa.Integer(),
            sa.ForeignKey("model_versions.id"),
            nullable=True,
        ),
    )
    # Seed the single config row with the default Red/Orange/Green thresholds.
    op.execute(
        "INSERT INTO prediction_config (red_threshold, orange_threshold, horizon_days) "
        "VALUES (0.66, 0.33, 7)"
    )


def downgrade() -> None:
    op.drop_table("prediction_config")
    op.drop_index("ix_predictions_equipment_run", table_name="predictions")
    op.drop_index("ix_predictions_run_date", table_name="predictions")
    op.drop_table("predictions")
    op.drop_table("model_versions")
