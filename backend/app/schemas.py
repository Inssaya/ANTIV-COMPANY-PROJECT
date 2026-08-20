# Built by Yassine Sinif - AI & Data Engineer Intern - Aptiv, Tangier
# Development period: 1 July 2026 - 21 August 2026

"""Pydantic v2 request/response schemas for the whole API."""
from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field

from .models import InterventionKind, InterventionStatus, TargetScope, UserRole


# ---------- Auth / users ----------
# NOTE: emails are treated as plain login identifiers (e.g. admin@local), not
# validated internet addresses — plant-internal accounts rarely have real ones.
class LoginRequest(BaseModel):
    email: str
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    full_name: str
    matricule: str | None
    email: str = Field(min_length=3, max_length=255)
    phone: str | None = None
    role: UserRole
    is_active: bool
    created_at: datetime
    has_photo: bool = False
    is_verified: bool = False
    last_login_at: datetime | None = None


class UserCreate(BaseModel):
    full_name: str = Field(min_length=1, max_length=120)
    matricule: str | None = Field(default=None, max_length=30)
    email: str = Field(min_length=3, max_length=255)
    phone: str | None = Field(default=None, max_length=40)
    # Optional: when omitted the server generates one and emails it, which is
    # the normal path — an admin should not have to invent passwords.
    password: str | None = Field(default=None, min_length=6)
    role: UserRole = UserRole.technician


class UserCreated(UserOut):
    """Returned once, at creation, so the admin can pass the password on if the
    welcome email could not be delivered."""

    generated_password: str | None = None
    email_sent: bool = False


# ---------- Emailed codes (password reset, verification, deactivation) ----------
class ForgotPasswordRequest(BaseModel):
    email: str = Field(min_length=3, max_length=255)


class ResetPasswordRequest(BaseModel):
    email: str = Field(min_length=3, max_length=255)
    code: str = Field(min_length=4, max_length=12)
    new_password: str = Field(min_length=6)


class VerifyEmailRequest(BaseModel):
    code: str = Field(min_length=4, max_length=12)


class ChangeEmailRequest(BaseModel):
    new_email: str = Field(min_length=3, max_length=255)


class CodeSentOut(BaseModel):
    """Whether a code actually left the building. `sent=False` means SMTP is
    unconfigured or refused — the caller is waiting for an email that is not
    coming, so this is surfaced rather than swallowed."""

    sent: bool
    expires_in_minutes: int
    detail: str = ""


class DeactivateWithCodeRequest(BaseModel):
    code: str = Field(min_length=4, max_length=12)


class UserDetailOut(BaseModel):
    """Everything the admin's user popup shows: the account, its reachability,
    and — for technicians only — their work statistics."""

    user: UserOut
    interventions_total: int = 0
    interventions_finished: int = 0
    interventions_in_progress: int = 0
    mttr_seconds: float | None = None
    total_downtime_seconds: float = 0.0
    machines_worked: int = 0
    last_intervention_at: datetime | None = None
    recent: list["InterventionOut"] = Field(default_factory=list)
    # False for admins: they record no repairs, so there is nothing to analyse.
    has_analysis: bool = True


class UserUpdate(BaseModel):
    full_name: str | None = Field(default=None, min_length=1, max_length=120)
    matricule: str | None = Field(default=None, max_length=30)
    phone: str | None = Field(default=None, max_length=40)
    password: str | None = Field(default=None, min_length=6)
    role: UserRole | None = None
    is_active: bool | None = None


# ---------- Catalogue ----------
class ProjectCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)


class ProjectOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str


class LineCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    project_id: int


class LineUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    project_id: int | None = None


class LineOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    project_id: int


class EquipmentCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    line_id: int
    n_shift: int = Field(ge=1, le=10)
    h_shift: float = Field(gt=0, le=24)
    serial_no: str | None = Field(default=None, max_length=120)
    manufacturer: str | None = Field(default=None, max_length=120)
    model: str | None = Field(default=None, max_length=120)
    notes: str | None = None


class EquipmentUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    line_id: int | None = None
    n_shift: int | None = Field(default=None, ge=1, le=10)
    h_shift: float | None = Field(default=None, gt=0, le=24)
    is_active: bool | None = None
    serial_no: str | None = Field(default=None, max_length=120)
    manufacturer: str | None = Field(default=None, max_length=120)
    model: str | None = Field(default=None, max_length=120)
    notes: str | None = None


class EquipmentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    line_id: int
    n_shift: int
    h_shift: float
    is_active: bool
    serial_no: str | None = None
    manufacturer: str | None = None
    model: str | None = None
    notes: str | None = None


# ---------- Failure types ----------
class FailureTypeCreate(BaseModel):
    name: str = Field(min_length=1, max_length=60)


class FailureTypeUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=60)
    is_active: bool | None = None


class FailureTypeOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    is_active: bool


# ---------- Interventions ----------
class PartInput(BaseModel):
    """One spare part consumed (free text + quantity — not stock management)."""

    part_name: str = Field(min_length=1, max_length=160)
    quantity: float = Field(default=1, gt=0, le=100000)


class PartOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    part_name: str
    quantity: float


class SegmentOut(BaseModel):
    """One technician's hands-on stretch within an intervention."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    technician_id: int
    technician_name: str = ""
    started_at: datetime
    ended_at: datetime | None
    seconds: float | None


class InterventionStart(BaseModel):
    """Payload for 'Start Repair': creates the intervention; the server sets
    start_time = now and status = in_progress. Date/cw derive from stop_time."""

    equipment_id: int
    stop_time: datetime
    problem_description: str = ""
    failure_type: str = "Other"
    kind: InterventionKind = InterventionKind.corrective


class ManualSegmentInput(BaseModel):
    """One technician's work window in a manually-entered (past) intervention."""

    technician_id: int
    started_at: datetime
    ended_at: datetime


class ManualInterventionCreate(BaseModel):
    """Bulk / manual entry of a completed intervention (no live chronometer):
    the operator types everything, including who worked and when. Each technician
    becomes a work segment, so per-technician time, repair time (Σ segments) and
    pause time are all derived exactly as for a live hand-over."""

    equipment_id: int
    stop_time: datetime
    technicians: list[ManualSegmentInput] = Field(min_length=1)
    problem_description: str = ""
    action_taken: str = ""
    failure_type: str = "Other"
    kind: InterventionKind = InterventionKind.corrective
    parts: list[PartInput] = []


class TechnicianOption(BaseModel):
    """Lightweight technician identity for the 'who worked' picker (no email/role
    leaked to non-admins)."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    full_name: str
    matricule: str | None = None


class InterventionFinish(BaseModel):
    problem_description: str | None = None
    action_taken: str | None = None
    failure_type: str | None = None
    kind: InterventionKind | None = None
    parts: list[PartInput] | None = None  # if provided, replaces the parts list


class InterventionUpdate(BaseModel):
    """Correction of an existing entry (audited). Timestamps editable to fix mistakes."""

    equipment_id: int | None = None
    stop_time: datetime | None = None
    start_time: datetime | None = None
    end_time: datetime | None = None
    problem_description: str | None = None
    action_taken: str | None = None
    failure_type: str | None = None
    kind: InterventionKind | None = None
    parts: list[PartInput] | None = None  # if provided, replaces the parts list


class InterventionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    equipment_id: int
    technician_id: int
    active_technician_id: int | None = None
    cw: int
    date: date
    stop_time: datetime
    start_time: datetime | None
    end_time: datetime | None
    status: InterventionStatus
    problem_description: str
    action_taken: str
    failure_type: str
    kind: InterventionKind
    # Computed on the model, never stored in the DB.
    downtime_seconds: float | None
    repair_time_seconds: float | None
    pause_seconds: float = 0.0
    # Denormalized labels for convenient display.
    equipment_name: str = ""
    line_name: str = ""
    project_name: str = ""
    technician_name: str = ""
    active_technician_name: str | None = None
    # True when in_progress but nobody is actively working it (waiting for takeover).
    waiting_takeover: bool = False
    segments: list[SegmentOut] = []
    parts: list[PartOut] = []


class AuditOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    intervention_id: int
    changed_by: int
    changed_at: datetime
    field_changed: str
    old_value: str | None
    new_value: str | None


class ProfileStats(BaseModel):
    full_name: str
    role: UserRole
    total_interventions: int
    mttr_seconds: float | None  # personal average repair time
    total_downtime_seconds: float
    recent: list[InterventionOut]


class ProfileUpdate(BaseModel):
    """Self-service update of one's own account (any role)."""
    full_name: str | None = Field(default=None, min_length=1, max_length=120)
    phone: str | None = Field(default=None, max_length=40)
    password: str | None = Field(default=None, min_length=6)


# ---------- Data operations (import/export trace) ----------
class DataOperationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    action: str
    category: str
    filename: str
    summary: str
    user_name: str | None = None
    created_at: datetime


class EmailStatusOut(BaseModel):
    """Mail transport diagnostics for the admin Data page."""

    provider: str
    configured: bool
    sent: bool | None = None  # None = nothing was attempted, only inspected
    detail: str = ""


class EmailTestRequest(BaseModel):
    # Defaults to the acting admin's own address.
    to: str | None = Field(default=None, max_length=255)


class BackupFileOut(BaseModel):
    filename: str
    size_bytes: int
    created_at: datetime
    # False for a dump that is effectively empty — a failed pg_dump run. Listing
    # those as ordinary backups is worse than showing nothing, because it looks
    # like the data is covered when it is not.
    is_valid: bool = True


class BackupStorageOut(BaseModel):
    """Whether this deployment has anywhere durable to KEEP a backup.

    `mounted=False` is the normal, expected state on a platform like Render:
    "Back up now" still works there (it streams straight to the browser), but
    there is no nightly history to list, and that has to be explained rather
    than shown as a silently empty table.
    """

    mounted: bool
    path: str
    detail: str


# ---------- KPI ----------
class KpiTargetIn(BaseModel):
    scope_type: TargetScope
    scope_id: int | None = None
    availability_target: float | None = Field(default=None, ge=0, le=100)
    mttr_target_minutes: float | None = Field(default=None, ge=0)
    mtbf_target_hours: float | None = Field(default=None, ge=0)
    downtime_rate_target: float | None = Field(default=None, ge=0, le=100)


class KpiTargetOut(KpiTargetIn):
    model_config = ConfigDict(from_attributes=True)

    id: int


class KpiRow(BaseModel):
    """One KPI result row for an equipment/line/project in the selected period."""

    scope_type: str
    scope_id: int
    scope_name: str
    interventions: int
    operating_hours: float
    mttr_minutes: float | None
    mtbf_hours: float | None
    availability_pct: float | None
    downtime_hours: float
    downtime_rate_pct: float | None
    # Targets (resolved, most specific scope wins) for green/red display.
    availability_target: float | None = None
    mttr_target_minutes: float | None = None
    mtbf_target_hours: float | None = None
    downtime_rate_target: float | None = None


class ParetoRow(BaseModel):
    equipment_id: int
    equipment_name: str
    line_name: str
    downtime_hours: float


class TrendRow(BaseModel):
    year: int
    cw: int
    interventions: int
    mttr_minutes: float | None
    mtbf_hours: float | None
    availability_pct: float | None
    downtime_hours: float


class FailureTypeRow(BaseModel):
    failure_type: str
    count: int
    downtime_hours: float


class PartUsageRow(BaseModel):
    """Spare-parts usage analytics: how often a part was used and total quantity."""

    part_name: str
    total_quantity: float
    interventions: int  # number of distinct interventions that used this part


class PartsByEquipmentRow(BaseModel):
    """Spare-parts consumption aggregated to the equipment level (scale-safe:
    ~100 machines instead of ~10,000 individual parts). Drill into one machine
    with the /parts endpoint filtered by equipment_id."""

    equipment_id: int
    equipment_name: str
    line_name: str
    total_quantity: float
    distinct_parts: int
    interventions: int


# ---------- Predictive Maintenance Module ----------
class RiskFactor(BaseModel):
    """One explainability contributor shown next to a risk score (FR-07)."""

    factor: str
    value: str
    contribution: float


class PredictionOut(BaseModel):
    """One machine's latest risk score in the ranked list (GET /api/predictions)."""

    equipment_id: int
    equipment_name: str
    line_name: str
    project_name: str
    score: float  # P(fail within horizon), [0,1]
    risk_level: str  # red | orange | green
    horizon_days: int
    model_version: str
    run_date: datetime
    mtbf_days: float | None = None
    days_since_last_failure: float | None = None
    n_failures: int = 0
    last_failure_type: str | None = None
    top_factors: list[RiskFactor] = []


class PredictionListOut(BaseModel):
    """The ranked list plus headline counts for the risk card stat tiles."""

    run_date: datetime | None
    model_version: str | None
    horizon_days: int
    red: int
    orange: int
    green: int
    total: int
    predictions: list[PredictionOut]


class FailureHistoryRow(BaseModel):
    date: date
    stop_time: datetime
    failure_type: str
    downtime_hours: float | None
    repair_hours: float | None


class ScoreHistoryRow(BaseModel):
    run_date: datetime
    score: float
    risk_level: str
    model_version: str


class MachineRiskDetailOut(BaseModel):
    """Machine detail view (FR-04): current score + factors, failure history,
    reliability figures and the score trend over recent runs."""

    equipment_id: int
    equipment_name: str
    line_name: str
    project_name: str
    score: float
    risk_level: str
    horizon_days: int
    model_version: str
    run_date: datetime | None
    mtbf_days: float | None
    days_since_last_failure: float | None
    n_failures: int
    last_failure_type: str | None
    top_factors: list[RiskFactor]
    failure_history: list[FailureHistoryRow]
    score_history: list[ScoreHistoryRow]


class RecomputeResult(BaseModel):
    run_date: datetime
    model_version: str
    horizon_days: int
    machines_scored: int
    red: int
    orange: int
    green: int


class PredictionConfigOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    red_threshold: float
    orange_threshold: float
    horizon_days: int
    champion_model_version_id: int | None = None
    champion_name: str | None = None
    # False when the registry names an ML champion but its .joblib file is not
    # on disk — the normal state after a redeploy on a host with no persistent
    # storage for /models (Render and similar). Scoring itself already falls
    # back to Level 1 safely in that case (load_champion_model); this field is
    # what stops the config screen from claiming ML is active when it is not.
    champion_available: bool = True


class PredictionConfigIn(BaseModel):
    red_threshold: float = Field(gt=0, lt=1)
    orange_threshold: float = Field(gt=0, lt=1)
    horizon_days: int = Field(ge=1, le=90)


class ModelVersionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    level: int
    algorithm: str
    is_champion: bool
    metrics: str | None = None
    notes: str = ""
    created_at: datetime


class GenerateSyntheticIn(BaseModel):
    months: int = Field(default=24, ge=1, le=48)
    seed: int = 42
    force: bool = False  # allow generating even if the DB already holds data
    # Optional plant shape. Left unset, the generator builds its reference plant
    # (40-60 machines); set them to pin an exact demo layout and volume.
    n_projects: int | None = Field(default=None, ge=1, le=20)
    lines_per_project: int | None = Field(default=None, ge=1, le=50)
    equipment_per_line: int | None = Field(default=None, ge=1, le=200)
    n_technicians: int = Field(default=6, ge=1, le=50)
    target_interventions: int | None = Field(default=None, ge=1, le=200_000)


class GenerateSyntheticOut(BaseModel):
    machines: int
    interventions: int
    corrective: int
    preventive: int
    problem_machines: int
    degrading_machines: int
    pareto_top20_share: float
    months: int
    seed: int
    span_start: str
    span_end: str
    warnings: list[str] = []


class BacktestFoldOut(BaseModel):
    as_of: str
    n_machines: int
    n_failed: int
    base_rate: float
    top_k: int
    precision_at_k: float
    recall: float
    lift: float


class BacktestReportOut(BaseModel):
    model_version: str
    horizon_days: int
    top_k: int
    base_rate: float
    precision_at_k: float
    recall: float
    lift: float
    meets_target: bool
    n_cases: int
    n_failures: int
    folds: list[BacktestFoldOut]


class TrainResultOut(BaseModel):
    trained: bool
    message: str
    promoted: bool = False
    algorithm: str | None = None
    version: str | None = None
    cv_roc_auc: float | None = None
    n_rows: int | None = None
    n_positive: int | None = None
    l1_lift: float | None = None
    l2_lift: float | None = None
    feature_importances: dict[str, float] | None = None


# UserDetailOut refers to InterventionOut, which is defined further down this
# file. Pydantic resolves the forward reference lazily; rebuilding here makes
# that explicit and fails loudly at import time rather than on the first request.
UserDetailOut.model_rebuild()
