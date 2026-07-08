"""Database models.

Design notes:
- All timestamps are stored in UTC (timestamptz); the frontend renders local time.
- downtime and repair_time are NEVER stored: they are computed from the
  timestamps (downtime = end_time - stop_time, repair_time = end_time - start_time).
- Equipment uses soft-delete (is_active) so history referencing it is preserved.
- Equipment is always scoped to its line: the same machine name under two
  different lines is two distinct records (unique constraint on line_id+name).
"""
import enum
from datetime import date as date_type, datetime

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .database import Base


class UserRole(str, enum.Enum):
    technician = "technician"
    admin = "admin"


class InterventionStatus(str, enum.Enum):
    in_progress = "in_progress"
    finished = "finished"


class FailureType(Base):
    """Admin-managed failure categories for KPI grouping.

    Interventions store the category NAME (text); a rename cascades to the
    existing interventions so KPI grouping stays consistent. Types already
    used by an intervention are never hard-deleted, only deactivated.
    The technician's problem description (cause) and action taken remain
    free text — this table only constrains the short Type category.
    """

    __tablename__ = "failure_types"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(60), unique=True, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    full_name: Mapped[str] = mapped_column(String(120), nullable=False)
    # Badge/employee number ("matricule") — how technicians are identified on site.
    matricule: Mapped[str | None] = mapped_column(String(30), unique=True, nullable=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    phone: Mapped[str | None] = mapped_column(String(40), nullable=True)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[UserRole] = mapped_column(Enum(UserRole, name="user_role"), nullable=False, default=UserRole.technician)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    # Avatar stored in-row (small images only); served via its own endpoint so it
    # never bloats the JSON user payloads.
    photo: Mapped[bytes | None] = mapped_column(LargeBinary, nullable=True)
    photo_mime: Mapped[str | None] = mapped_column(String(80), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())

    interventions: Mapped[list["Intervention"]] = relationship(back_populates="technician")

    @property
    def has_photo(self) -> bool:
        return self.photo is not None


class Project(Base):
    __tablename__ = "projects"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(120), unique=True, nullable=False)

    lines: Mapped[list["Line"]] = relationship(back_populates="project")


class Line(Base):
    __tablename__ = "lines"
    __table_args__ = (UniqueConstraint("project_id", "name", name="uq_lines_project_name"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"), nullable=False)

    project: Mapped[Project] = relationship(back_populates="lines")
    equipment: Mapped[list["Equipment"]] = relationship(back_populates="line")


class Equipment(Base):
    __tablename__ = "equipment"
    __table_args__ = (UniqueConstraint("line_id", "name", name="uq_equipment_line_name"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    line_id: Mapped[int] = mapped_column(ForeignKey("lines.id"), nullable=False)
    n_shift: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    h_shift: Mapped[float] = mapped_column(Numeric(6, 2), nullable=False, default=8)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    line: Mapped[Line] = relationship(back_populates="equipment")
    interventions: Mapped[list["Intervention"]] = relationship(back_populates="equipment")


class Intervention(Base):
    __tablename__ = "interventions"
    __table_args__ = (
        Index("ix_interventions_equipment_id", "equipment_id"),
        Index("ix_interventions_date", "date"),
        Index("ix_interventions_cw", "cw"),
        Index("ix_interventions_technician_id", "technician_id"),
        Index("ix_interventions_status", "status"),
        # At most ONE in-progress intervention per technician, enforced by the DB
        # itself so concurrent requests cannot race past the application check.
        Index(
            "uq_interventions_one_in_progress_per_tech",
            "technician_id",
            unique=True,
            postgresql_where=text("status = 'in_progress'"),
            sqlite_where=text("status = 'in_progress'"),  # keeps the SQLite test DB faithful
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    equipment_id: Mapped[int] = mapped_column(ForeignKey("equipment.id"), nullable=False)
    technician_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    cw: Mapped[int] = mapped_column(Integer, nullable=False)  # ISO calendar week of `date`
    date: Mapped[date_type] = mapped_column(Date, nullable=False)
    stop_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    start_time: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    end_time: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    status: Mapped[InterventionStatus] = mapped_column(
        Enum(InterventionStatus, name="intervention_status"), nullable=False, default=InterventionStatus.in_progress
    )
    problem_description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    action_taken: Mapped[str] = mapped_column(Text, nullable=False, default="")
    failure_type: Mapped[str] = mapped_column(String(60), nullable=False, default="Other")

    equipment: Mapped[Equipment] = relationship(back_populates="interventions")
    technician: Mapped[User] = relationship(back_populates="interventions")
    audit_entries: Mapped[list["InterventionAudit"]] = relationship(back_populates="intervention")

    # Computed, never stored.
    @property
    def downtime_seconds(self) -> float | None:
        if self.end_time is None:
            return None
        return (self.end_time - self.stop_time).total_seconds()

    @property
    def repair_time_seconds(self) -> float | None:
        if self.end_time is None or self.start_time is None:
            return None
        return (self.end_time - self.start_time).total_seconds()


class InterventionAudit(Base):
    __tablename__ = "intervention_audit"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    intervention_id: Mapped[int] = mapped_column(ForeignKey("interventions.id"), nullable=False, index=True)
    changed_by: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    changed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    field_changed: Mapped[str] = mapped_column(String(60), nullable=False)
    old_value: Mapped[str | None] = mapped_column(Text, nullable=True)
    new_value: Mapped[str | None] = mapped_column(Text, nullable=True)

    intervention: Mapped[Intervention] = relationship(back_populates="audit_entries")


class TargetScope(str, enum.Enum):
    global_ = "global"
    project = "project"
    line = "line"
    equipment = "equipment"


class KpiTarget(Base):
    """Admin-defined KPI targets. The most specific matching scope wins
    (equipment > line > project > global)."""

    __tablename__ = "kpi_targets"
    __table_args__ = (UniqueConstraint("scope_type", "scope_id", name="uq_kpi_targets_scope"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    scope_type: Mapped[TargetScope] = mapped_column(Enum(TargetScope, name="target_scope"), nullable=False)
    scope_id: Mapped[int | None] = mapped_column(Integer, nullable=True)  # null for global
    availability_target: Mapped[float | None] = mapped_column(Numeric(5, 2), nullable=True)  # percent
    mttr_target_minutes: Mapped[float | None] = mapped_column(Numeric(10, 2), nullable=True)
    mtbf_target_hours: Mapped[float | None] = mapped_column(Numeric(10, 2), nullable=True)
    downtime_rate_target: Mapped[float | None] = mapped_column(Numeric(5, 2), nullable=True)  # percent


class DataOperation(Base):
    """Trace of every data import and export (the "file management" log).

    We deliberately do NOT store the uploaded/generated files themselves —
    only a dated, categorized record of what happened, who did it, and a
    summary. Database backups live on disk (./backups) and are listed
    separately; keeping the app free of large blobs keeps it fast.
    """

    __tablename__ = "data_operations"
    __table_args__ = (Index("ix_data_operations_created_at", "created_at"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    action: Mapped[str] = mapped_column(String(20), nullable=False)  # "import" | "export"
    category: Mapped[str] = mapped_column(String(40), nullable=False)  # e.g. "workbook", "kpi", "interventions"
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    summary: Mapped[str] = mapped_column(Text, nullable=False, default="")
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())

    user: Mapped["User | None"] = relationship()
