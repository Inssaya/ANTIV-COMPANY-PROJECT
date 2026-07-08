"""Pydantic v2 request/response schemas for the whole API."""
from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field

from .models import InterventionStatus, TargetScope, UserRole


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


class UserCreate(BaseModel):
    full_name: str = Field(min_length=1, max_length=120)
    matricule: str | None = Field(default=None, max_length=30)
    email: str = Field(min_length=3, max_length=255)
    phone: str | None = Field(default=None, max_length=40)
    password: str = Field(min_length=6)
    role: UserRole = UserRole.technician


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


class EquipmentUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    line_id: int | None = None
    n_shift: int | None = Field(default=None, ge=1, le=10)
    h_shift: float | None = Field(default=None, gt=0, le=24)
    is_active: bool | None = None


class EquipmentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    line_id: int
    n_shift: int
    h_shift: float
    is_active: bool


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
class InterventionStart(BaseModel):
    """Payload for 'Start Repair': creates the intervention; the server sets
    start_time = now and status = in_progress. Date/cw derive from stop_time."""

    equipment_id: int
    stop_time: datetime
    problem_description: str = ""
    failure_type: str = "Other"


class InterventionFinish(BaseModel):
    problem_description: str | None = None
    action_taken: str | None = None
    failure_type: str | None = None


class InterventionUpdate(BaseModel):
    """Correction of an existing entry (audited). Timestamps editable to fix mistakes."""

    equipment_id: int | None = None
    stop_time: datetime | None = None
    start_time: datetime | None = None
    end_time: datetime | None = None
    problem_description: str | None = None
    action_taken: str | None = None
    failure_type: str | None = None


class InterventionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    equipment_id: int
    technician_id: int
    cw: int
    date: date
    stop_time: datetime
    start_time: datetime | None
    end_time: datetime | None
    status: InterventionStatus
    problem_description: str
    action_taken: str
    failure_type: str
    # Computed on the model, never stored in the DB.
    downtime_seconds: float | None
    repair_time_seconds: float | None
    # Denormalized labels for convenient display.
    equipment_name: str = ""
    line_name: str = ""
    project_name: str = ""
    technician_name: str = ""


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


class BackupFileOut(BaseModel):
    filename: str
    size_bytes: int
    created_at: datetime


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
