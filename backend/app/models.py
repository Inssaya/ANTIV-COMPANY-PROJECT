# Built by Yassine Sinif - AI & Data Engineer Intern - Aptiv, Tangier
# Development period: 1 July 2026 - 21 August 2026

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
from datetime import date as date_type, datetime, timezone


def _elapsed(later: datetime, earlier: datetime) -> float:
    """Seconds between two timestamps, tolerant of naive/aware mixing.

    PostgreSQL always returns timezone-aware values, but the SQLite test DB and
    some drivers drop tzinfo. Coerce both sides to UTC so subtraction never
    raises 'can't subtract offset-naive and offset-aware datetimes'.
    """
    if later.tzinfo is None:
        later = later.replace(tzinfo=timezone.utc)
    if earlier.tzinfo is None:
        earlier = earlier.replace(tzinfo=timezone.utc)
    return (later - earlier).total_seconds()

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


class InterventionKind(str, enum.Enum):
    """Nature of the work, independent of the failure category.

    - corrective: an unplanned breakdown repair — this is a FAILURE. It is what
      the predictive module counts and what MTBF is built from.
    - preventive: planned/scheduled maintenance — NOT a failure. Excluded from
      failure statistics and the risk engine.

    This is a first-class field so it never has to be inferred from the free-ish
    failure_type string (e.g. the old convention failure_type == 'Preventive').
    """

    corrective = "corrective"
    preventive = "preventive"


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
    # Email ownership confirmed by entering a code we sent there. Deliberately
    # NOT a login gate: the admin sets the password when creating the account,
    # so a technician can start work immediately. This flag tells the admin
    # whether the address on file is one we can actually reach — which is what
    # password recovery depends on.
    is_verified: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    # Written on every successful login; drives "last seen" in the admin view.
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # Avatar stored in-row (small images only); served via its own endpoint so it
    # never bloats the JSON user payloads.
    photo: Mapped[bytes | None] = mapped_column(LargeBinary, nullable=True)
    photo_mime: Mapped[str | None] = mapped_column(String(80), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())

    # A user has two FK paths into interventions (opener + active); this
    # back-reference is the "opened by me" set, matching Intervention.technician.
    interventions: Mapped[list["Intervention"]] = relationship(
        back_populates="technician", foreign_keys="Intervention.technician_id"
    )

    @property
    def has_photo(self) -> bool:
        return self.photo is not None


class CodePurpose(str, enum.Enum):
    """What an emailed code authorises. One code is never valid for another
    purpose, so a password-reset code cannot be replayed to deactivate a user."""

    password_reset = "password_reset"
    email_verification = "email_verification"
    user_deactivation = "user_deactivation"


class VerificationCode(Base):
    """A short-lived, single-use code sent by email.

    The code itself is never stored — only its bcrypt hash — so a leaked
    database dump does not hand over live reset codes. `attempts` burns the
    code after a few wrong guesses, which is what makes 8 digits sufficient:
    the search space only matters when guessing is unlimited.

    `user_id` is the RECIPIENT (who must type the code). `target_user_id` is
    the subject of the action, used by user_deactivation where an admin
    confirms an operation on somebody else's account.
    """

    __tablename__ = "verification_codes"
    __table_args__ = (
        Index("ix_verification_codes_user_purpose", "user_id", "purpose"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    target_user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=True
    )
    purpose: Mapped[CodePurpose] = mapped_column(Enum(CodePurpose, name="code_purpose"), nullable=False)
    code_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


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
    # Machine identity: a machine name may repeat across lines, but its serial
    # number is globally unique (a physical asset tag). Nullable — legacy /
    # imported machines may not have one yet.
    serial_no: Mapped[str | None] = mapped_column(String(120), unique=True, nullable=True)
    manufacturer: Mapped[str | None] = mapped_column(String(120), nullable=True)
    model: Mapped[str | None] = mapped_column(String(120), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    line: Mapped[Line] = relationship(back_populates="equipment")
    interventions: Mapped[list["Intervention"]] = relationship(back_populates="equipment")


class Intervention(Base):
    __tablename__ = "interventions"
    __table_args__ = (
        Index("ix_interventions_equipment_id", "equipment_id"),
        Index("ix_interventions_date", "date"),
        Index("ix_interventions_cw", "cw"),
        Index("ix_interventions_technician_id", "technician_id"),
        Index("ix_interventions_active_technician_id", "active_technician_id"),
        Index("ix_interventions_status", "status"),
        Index("ix_interventions_kind", "kind"),
        # NB: the "one active repair per technician" rule now lives on
        # intervention_segments (uq_segments_one_open_per_tech), not here — a
        # technician who hands over is free to open another repair even though
        # the handed-over intervention is still in_progress.
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    equipment_id: Mapped[int] = mapped_column(ForeignKey("equipment.id"), nullable=False)
    # The technician who OPENED the intervention (first responder). Kept for
    # history/ownership; the person currently working it is active_technician_id.
    technician_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    # Who is actively repairing right now. NULL means the intervention is
    # in_progress but "waiting" — someone handed it over and nobody has taken it
    # yet (this is what drives the takeover notification).
    active_technician_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    cw: Mapped[int] = mapped_column(Integer, nullable=False)  # ISO calendar week of `date`
    date: Mapped[date_type] = mapped_column(Date, nullable=False)
    stop_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    # Overall repair envelope: first segment start → final finish. Downtime is
    # end_time - stop_time (one continuous breakdown, one failure for MTBF).
    start_time: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    end_time: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    status: Mapped[InterventionStatus] = mapped_column(
        Enum(InterventionStatus, name="intervention_status"), nullable=False, default=InterventionStatus.in_progress
    )
    problem_description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    action_taken: Mapped[str] = mapped_column(Text, nullable=False, default="")
    failure_type: Mapped[str] = mapped_column(String(60), nullable=False, default="Other")
    # Corrective (breakdown = a failure) vs preventive (planned = not a failure).
    kind: Mapped[InterventionKind] = mapped_column(
        Enum(InterventionKind, name="intervention_kind"),
        nullable=False,
        default=InterventionKind.corrective,
        server_default=InterventionKind.corrective.value,
    )

    equipment: Mapped[Equipment] = relationship(back_populates="interventions")
    technician: Mapped[User] = relationship(back_populates="interventions", foreign_keys=[technician_id])
    active_technician: Mapped["User | None"] = relationship(foreign_keys=[active_technician_id])
    audit_entries: Mapped[list["InterventionAudit"]] = relationship(back_populates="intervention")
    segments: Mapped[list["InterventionSegment"]] = relationship(
        back_populates="intervention", cascade="all, delete-orphan", order_by="InterventionSegment.started_at"
    )
    parts: Mapped[list["InterventionPart"]] = relationship(
        back_populates="intervention", cascade="all, delete-orphan"
    )

    # Computed, never stored.
    @property
    def downtime_seconds(self) -> float | None:
        if self.end_time is None:
            return None
        return _elapsed(self.end_time, self.stop_time)

    @property
    def repair_time_seconds(self) -> float | None:
        """Real hands-on time = sum of every work segment (excludes the pause
        gaps between technicians during a hand-over)."""
        total = 0.0
        counted = False
        for seg in self.segments:
            if seg.ended_at is not None:
                total += _elapsed(seg.ended_at, seg.started_at)
                counted = True
        # Legacy / imported interventions have no segments: fall back to the
        # old envelope definition so historical KPIs stay valid.
        if not counted:
            if self.end_time is None or self.start_time is None:
                return None
            return _elapsed(self.end_time, self.start_time)
        return total

    @property
    def pause_seconds(self) -> float:
        """Total time the machine sat waiting between technicians (hand-over gaps)."""
        ordered = [s for s in self.segments if s.ended_at is not None]
        ordered.sort(key=lambda s: s.started_at)
        pause = 0.0
        for prev, nxt in zip(ordered, ordered[1:]):
            gap = _elapsed(nxt.started_at, prev.ended_at)
            if gap > 0:
                pause += gap
        return pause


class InterventionSegment(Base):
    """One continuous stretch of hands-on repair by a single technician.

    A hand-over closes the current segment (ended_at set) and leaves the
    intervention with no active technician; a take-over opens a new segment.
    Repair time = Σ segment durations; pause time = gaps between segments.
    """

    __tablename__ = "intervention_segments"
    __table_args__ = (
        Index("ix_intervention_segments_intervention_id", "intervention_id"),
        # At most ONE open segment per technician, enforced by the DB so a
        # technician can never be working two repairs at once.
        Index(
            "uq_segments_one_open_per_tech",
            "technician_id",
            unique=True,
            postgresql_where=text("ended_at IS NULL"),
            sqlite_where=text("ended_at IS NULL"),
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    intervention_id: Mapped[int] = mapped_column(ForeignKey("interventions.id"), nullable=False)
    technician_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    intervention: Mapped[Intervention] = relationship(back_populates="segments")
    technician: Mapped[User] = relationship()

    @property
    def seconds(self) -> float | None:
        if self.ended_at is None:
            return None
        return _elapsed(self.ended_at, self.started_at)


class InterventionPart(Base):
    """A spare part consumed during an intervention. Free-text name + quantity.

    This is NOT stock management: it is a consumption log (mirrors the Excel's
    'PIECES DE RECHANGE' / 'QTY' columns) used for parts-usage analytics. A link
    to a real stock system can be added later.
    """

    __tablename__ = "intervention_parts"
    __table_args__ = (Index("ix_intervention_parts_intervention_id", "intervention_id"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    intervention_id: Mapped[int] = mapped_column(ForeignKey("interventions.id"), nullable=False)
    part_name: Mapped[str] = mapped_column(String(160), nullable=False)
    quantity: Mapped[float] = mapped_column(Numeric(10, 2), nullable=False, default=1)

    intervention: Mapped[Intervention] = relationship(back_populates="parts")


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


class ModelVersion(Base):
    """Metadata of each trained / registered risk model (FR-06 audit trail).

    Level 1 is a virtual, always-present model (no artifact); Level 2 models point
    at a joblib artifact on the mounted ./models volume. Exactly one row is the
    champion (is_champion) — the model the nightly job actually uses.
    """

    __tablename__ = "model_versions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(80), unique=True, nullable=False)  # e.g. "L2-20260714-020001"
    level: Mapped[int] = mapped_column(Integer, nullable=False, default=1)  # 1 = statistical, 2 = ML
    algorithm: Mapped[str] = mapped_column(String(60), nullable=False, default="weibull")
    is_champion: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    # JSON blobs kept as Text (matches this codebase's no-exotic-types convention
    # and stays SQLite-test-safe).
    metrics: Mapped[str | None] = mapped_column(Text, nullable=True)  # backtest / CV metrics as JSON
    artifact_path: Mapped[str | None] = mapped_column(String(255), nullable=True)  # joblib path (L2 only)
    notes: Mapped[str] = mapped_column(Text, nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())


class Prediction(Base):
    """One risk score for one machine from one scoring run (FR-06).

    Every score is stored with the model version that produced it and its top
    contributing factors (JSON), so later accuracy audits and the machine detail
    view can reconstruct exactly what was shown and why.
    """

    __tablename__ = "predictions"
    __table_args__ = (
        Index("ix_predictions_run_date", "run_date"),
        Index("ix_predictions_equipment_run", "equipment_id", "run_date"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    equipment_id: Mapped[int] = mapped_column(ForeignKey("equipment.id"), nullable=False)
    run_date: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    score: Mapped[float] = mapped_column(Numeric(6, 4), nullable=False)  # P(fail in horizon), [0,1]
    risk_level: Mapped[str] = mapped_column(String(10), nullable=False)  # red | orange | green
    horizon_days: Mapped[int] = mapped_column(Integer, nullable=False, default=7)
    model_version: Mapped[str] = mapped_column(String(80), nullable=False)
    # Reliability figures snapshotted at scoring time so the ranked-list read is a
    # pure DB query (no per-request feature rebuild → keeps it under the 500 ms
    # latency budget, NFR-03).
    mtbf_days: Mapped[float | None] = mapped_column(Numeric(10, 2), nullable=True)
    days_since_last_failure: Mapped[float | None] = mapped_column(Numeric(10, 2), nullable=True)
    n_failures: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    last_failure_type: Mapped[str | None] = mapped_column(String(60), nullable=True)
    # Ordered list of {factor, value, contribution} as JSON — explainability (FR-07).
    top_factors: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())

    equipment: Mapped[Equipment] = relationship()


class PredictionConfig(Base):
    """Single-row configuration for the risk engine: band thresholds and horizon
    (FR-02 — configurable Red/Orange/Green), plus which model is champion."""

    __tablename__ = "prediction_config"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    red_threshold: Mapped[float] = mapped_column(Numeric(4, 3), nullable=False, default=0.66)
    orange_threshold: Mapped[float] = mapped_column(Numeric(4, 3), nullable=False, default=0.33)
    horizon_days: Mapped[int] = mapped_column(Integer, nullable=False, default=7)
    champion_model_version_id: Mapped[int | None] = mapped_column(
        ForeignKey("model_versions.id"), nullable=True
    )

    champion: Mapped["ModelVersion | None"] = relationship()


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


class AiReport(Base):
    """One AI-generated weekly report (Monday scheduler job or manual trigger).

    `data` holds everything numeric — KPI rollups, chart payloads, tables —
    produced DETERMINISTICALLY by the platform's own query code (never by the
    LLM). `narrative` holds only the LLM-written prose around those figures;
    when the LLM is unreachable the report still exists with status "no_ai".
    One report per ISO week; regenerating replaces it.
    """

    __tablename__ = "ai_reports"
    __table_args__ = (UniqueConstraint("year", "cw", name="uq_ai_reports_week"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    year: Mapped[int] = mapped_column(Integer, nullable=False)
    cw: Mapped[int] = mapped_column(Integer, nullable=False)
    period_start: Mapped[date_type] = mapped_column(Date, nullable=False)
    period_end: Mapped[date_type] = mapped_column(Date, nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="complete")  # complete | no_ai
    model: Mapped[str] = mapped_column(String(80), nullable=False, default="")
    data: Mapped[str] = mapped_column(Text, nullable=False, default="{}")       # tool-computed JSON
    narrative: Mapped[str] = mapped_column(Text, nullable=False, default="{}")  # LLM prose JSON
    generated_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)  # null = scheduler
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
