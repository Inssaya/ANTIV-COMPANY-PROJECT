# Built by Yassine Sinif - AI & Data Engineer Intern - Aptiv, Tangier
# Development period: 1 July 2026 - 21 August 2026

"""Initial schema: users, projects, lines, equipment, interventions, audit, kpi_targets, failure_types, and kpi_weekly materialized view.

Consolidates:
- 0001_initial.py: core tables (users, projects, lines, equipment, interventions, audit, kpi_targets)
- 0002_kpi_weekly_matview.py: materialized view for weekly KPI precomputation
- 0003_failure_types_table.py: admin-managed failure types table

Create Date: 2026-07-06
"""
from alembic import op
import sqlalchemy as sa

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None

user_role = sa.Enum("technician", "admin", name="user_role")
intervention_status = sa.Enum("in_progress", "finished", name="intervention_status")
target_scope = sa.Enum("global", "project", "line", "equipment", name="target_scope")

DEFAULT_FAILURE_TYPES = [
    "Mechanical",
    "Electrical",
    "Pneumatic",
    "Electronic",
    "Software / PLC",
    "Tooling",
    "Preventive",
    "Other",
]


def upgrade() -> None:
    # Create users table
    op.create_table(
        "users",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("full_name", sa.String(120), nullable=False),
        sa.Column("matricule", sa.String(30), nullable=True, unique=True),
        sa.Column("email", sa.String(255), nullable=False, unique=True),
        sa.Column("phone", sa.String(40), nullable=True),
        sa.Column("password_hash", sa.String(255), nullable=False),
        sa.Column("role", user_role, nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("photo", sa.LargeBinary(), nullable=True),
        sa.Column("photo_mime", sa.String(80), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )

    # Create projects table
    op.create_table(
        "projects",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(120), nullable=False, unique=True),
    )

    # Create lines table
    op.create_table(
        "lines",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("project_id", sa.Integer(), sa.ForeignKey("projects.id"), nullable=False),
        sa.UniqueConstraint("project_id", "name", name="uq_lines_project_name"),
    )

    # Create equipment table
    op.create_table(
        "equipment",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("line_id", sa.Integer(), sa.ForeignKey("lines.id"), nullable=False),
        sa.Column("n_shift", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("h_shift", sa.Numeric(6, 2), nullable=False, server_default="8"),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        # Machine identity fields (serial number is globally unique when present).
        sa.Column("serial_no", sa.String(120), nullable=True, unique=True),
        sa.Column("manufacturer", sa.String(120), nullable=True),
        sa.Column("model", sa.String(120), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.UniqueConstraint("line_id", "name", name="uq_equipment_line_name"),
    )

    # Create interventions table
    op.create_table(
        "interventions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("equipment_id", sa.Integer(), sa.ForeignKey("equipment.id"), nullable=False),
        sa.Column("technician_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("active_technician_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("cw", sa.Integer(), nullable=False),
        sa.Column("date", sa.Date(), nullable=False),
        sa.Column("stop_time", sa.DateTime(timezone=True), nullable=False),
        sa.Column("start_time", sa.DateTime(timezone=True), nullable=True),
        sa.Column("end_time", sa.DateTime(timezone=True), nullable=True),
        sa.Column("status", intervention_status, nullable=False),
        sa.Column("problem_description", sa.Text(), nullable=False, server_default=""),
        sa.Column("action_taken", sa.Text(), nullable=False, server_default=""),
        sa.Column("failure_type", sa.String(60), nullable=False, server_default="Other"),
    )
    op.create_index("ix_interventions_equipment_id", "interventions", ["equipment_id"])
    op.create_index("ix_interventions_date", "interventions", ["date"])
    op.create_index("ix_interventions_cw", "interventions", ["cw"])
    op.create_index("ix_interventions_technician_id", "interventions", ["technician_id"])
    op.create_index("ix_interventions_active_technician_id", "interventions", ["active_technician_id"])
    op.create_index("ix_interventions_status", "interventions", ["status"])

    # Create intervention_segments table (per-technician hands-on work stretches)
    op.create_table(
        "intervention_segments",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("intervention_id", sa.Integer(), sa.ForeignKey("interventions.id"), nullable=False),
        sa.Column("technician_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ended_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_intervention_segments_intervention_id", "intervention_segments", ["intervention_id"])
    # At most one OPEN segment per technician (concurrent-safe replacement of the
    # old "one in-progress intervention per technician" rule).
    op.create_index(
        "uq_segments_one_open_per_tech",
        "intervention_segments",
        ["technician_id"],
        unique=True,
        postgresql_where=sa.text("ended_at IS NULL"),
    )

    # Create intervention_parts table (spare-parts consumption log, not stock mgmt)
    op.create_table(
        "intervention_parts",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("intervention_id", sa.Integer(), sa.ForeignKey("interventions.id"), nullable=False),
        sa.Column("part_name", sa.String(160), nullable=False),
        sa.Column("quantity", sa.Numeric(10, 2), nullable=False, server_default="1"),
    )
    op.create_index("ix_intervention_parts_intervention_id", "intervention_parts", ["intervention_id"])

    # Create intervention_audit table
    op.create_table(
        "intervention_audit",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("intervention_id", sa.Integer(), sa.ForeignKey("interventions.id"), nullable=False),
        sa.Column("changed_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("changed_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("field_changed", sa.String(60), nullable=False),
        sa.Column("old_value", sa.Text(), nullable=True),
        sa.Column("new_value", sa.Text(), nullable=True),
    )
    op.create_index("ix_intervention_audit_intervention_id", "intervention_audit", ["intervention_id"])

    # Create kpi_targets table
    op.create_table(
        "kpi_targets",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("scope_type", target_scope, nullable=False),
        sa.Column("scope_id", sa.Integer(), nullable=True),
        sa.Column("availability_target", sa.Numeric(5, 2), nullable=True),
        sa.Column("mttr_target_minutes", sa.Numeric(10, 2), nullable=True),
        sa.Column("mtbf_target_hours", sa.Numeric(10, 2), nullable=True),
        sa.Column("downtime_rate_target", sa.Numeric(5, 2), nullable=True),
        sa.UniqueConstraint("scope_type", "scope_id", name="uq_kpi_targets_scope"),
    )

    # Create data_operations table (import/export trace)
    op.create_table(
        "data_operations",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("action", sa.String(20), nullable=False),
        sa.Column("category", sa.String(40), nullable=False),
        sa.Column("filename", sa.String(255), nullable=False),
        sa.Column("summary", sa.Text(), nullable=False, server_default=""),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_data_operations_created_at", "data_operations", ["created_at"])

    # Create failure_types table (from 0003)
    op.create_table(
        "failure_types",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(60), nullable=False, unique=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
    )
    # Seed default failure types
    values = ", ".join(f"('{name}', true)" for name in DEFAULT_FAILURE_TYPES)
    op.execute(f"INSERT INTO failure_types (name, is_active) VALUES {values}")

    # Create kpi_weekly materialized view (from 0002).
    # Repair time = Σ of the intervention's work segments (real hands-on time,
    # excluding hand-over pauses). Interventions with no segments (imported
    # history) fall back to the old envelope end_time - start_time.
    op.execute(
        """
        CREATE MATERIALIZED VIEW kpi_weekly AS
        SELECT
            i.equipment_id,
            EXTRACT(ISOYEAR FROM i.date)::int AS year,
            i.cw,
            COUNT(*)::int AS interventions,
            COALESCE(SUM(
                COALESCE(
                    (SELECT SUM(EXTRACT(EPOCH FROM (s.ended_at - s.started_at)))
                     FROM intervention_segments s
                     WHERE s.intervention_id = i.id AND s.ended_at IS NOT NULL),
                    EXTRACT(EPOCH FROM (i.end_time - i.start_time))
                )
            ), 0)::float AS repair_seconds,
            COALESCE(SUM(EXTRACT(EPOCH FROM (i.end_time - i.stop_time))), 0)::float AS downtime_seconds
        FROM interventions i
        WHERE i.status = 'finished'
        GROUP BY i.equipment_id, EXTRACT(ISOYEAR FROM i.date), i.cw
        """
    )
    op.execute("CREATE UNIQUE INDEX uq_kpi_weekly ON kpi_weekly (equipment_id, year, cw)")


def downgrade() -> None:
    op.execute("DROP MATERIALIZED VIEW IF EXISTS kpi_weekly")
    op.drop_table("failure_types")
    op.drop_table("data_operations")
    op.drop_table("kpi_targets")
    op.drop_table("intervention_audit")
    op.drop_table("intervention_parts")
    op.drop_table("intervention_segments")
    op.drop_table("interventions")
    op.drop_table("equipment")
    op.drop_table("lines")
    op.drop_table("projects")
    op.drop_table("users")
    target_scope.drop(op.get_bind(), checkfirst=True)
    intervention_status.drop(op.get_bind(), checkfirst=True)
    user_role.drop(op.get_bind(), checkfirst=True)
