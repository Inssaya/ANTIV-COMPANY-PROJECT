// Built by Yassine Sinif - AI & Data Engineer Intern - Aptiv, Tangier
// Development period: 1 July 2026 - 21 August 2026

// Shared API types (mirror backend Pydantic schemas).

export type Role = "technician" | "admin";
export type InterventionStatus = "in_progress" | "finished";
export type InterventionKind = "corrective" | "preventive";

export interface User {
  id: number;
  full_name: string;
  matricule: string | null;
  email: string;
  phone: string | null;
  role: Role;
  is_active: boolean;
  created_at: string;
  has_photo: boolean;
  /** Email ownership confirmed by a code. Not a login gate — it tells the admin
   *  whether password recovery can actually reach this person. */
  is_verified: boolean;
  last_login_at: string | null;
}

/** The admin's user popup: the account plus, for technicians, their work. */
export interface UserDetail {
  user: User;
  interventions_total: number;
  interventions_finished: number;
  interventions_in_progress: number;
  mttr_seconds: number | null;
  total_downtime_seconds: number;
  machines_worked: number;
  last_intervention_at: string | null;
  recent: Intervention[];
  /** False for admins — they record no repairs, so the panel is faded. */
  has_analysis: boolean;
}

export interface DataOperation {
  id: number;
  action: "import" | "export" | "ml";
  category: string;
  filename: string;
  summary: string;
  user_name: string | null;
  created_at: string;
}

/** Mail transport diagnostics. `sent` is undefined when the configuration was
 *  only inspected rather than exercised. */
export interface EmailStatus {
  provider: string;
  configured: boolean;
  sent?: boolean;
  detail: string;
}

/** Whether this host has anywhere durable to KEEP a backup between deploys.
 *  `mounted: false` is the expected state on a platform like Render — on-demand
 *  backup still works there, it just streams to the browser instead. */
export interface BackupStorage {
  mounted: boolean;
  path: string;
  detail: string;
}

export interface BackupFile {
  filename: string;
  size_bytes: number;
  created_at: string;
  /** False when the dump is effectively empty — a pg_dump run that failed.
   *  Shown as "failed" and not downloadable, because a broken backup that looks
   *  fine is worse than no backup. */
  is_valid: boolean;
}

export interface Project {
  id: number;
  name: string;
}

export interface Line {
  id: number;
  name: string;
  project_id: number;
}

export interface Equipment {
  id: number;
  name: string;
  line_id: number;
  n_shift: number;
  h_shift: number;
  is_active: boolean;
  serial_no: string | null;
  manufacturer: string | null;
  model: string | null;
  notes: string | null;
}

export interface InterventionPart {
  id: number;
  part_name: string;
  quantity: number;
}

export interface InterventionSegment {
  id: number;
  technician_id: number;
  technician_name: string;
  started_at: string;
  ended_at: string | null;
  seconds: number | null;
}

export interface Intervention {
  id: number;
  equipment_id: number;
  technician_id: number;
  active_technician_id: number | null;
  cw: number;
  date: string;
  stop_time: string;
  start_time: string | null;
  end_time: string | null;
  status: InterventionStatus;
  problem_description: string;
  action_taken: string;
  failure_type: string;
  kind: InterventionKind;
  downtime_seconds: number | null;
  repair_time_seconds: number | null;
  pause_seconds: number;
  equipment_name: string;
  line_name: string;
  project_name: string;
  technician_name: string;
  active_technician_name: string | null;
  waiting_takeover: boolean;
  segments: InterventionSegment[];
  parts: InterventionPart[];
}

export interface ProfileStats {
  full_name: string;
  role: Role;
  total_interventions: number;
  mttr_seconds: number | null;
  total_downtime_seconds: number;
  recent: Intervention[];
}

export interface AuditEntry {
  id: number;
  intervention_id: number;
  changed_by: number;
  changed_at: string;
  field_changed: string;
  old_value: string | null;
  new_value: string | null;
}

export interface KpiRow {
  scope_type: string;
  scope_id: number;
  scope_name: string;
  interventions: number;
  operating_hours: number;
  mttr_minutes: number | null;
  mtbf_hours: number | null;
  availability_pct: number | null;
  downtime_hours: number;
  downtime_rate_pct: number | null;
  availability_target: number | null;
  mttr_target_minutes: number | null;
  mtbf_target_hours: number | null;
  downtime_rate_target: number | null;
}

export interface ParetoRow {
  equipment_id: number;
  equipment_name: string;
  line_name: string;
  downtime_hours: number;
}

export interface TrendRow {
  year: number;
  cw: number;
  interventions: number;
  mttr_minutes: number | null;
  mtbf_hours: number | null;
  availability_pct: number | null;
  downtime_hours: number;
}

export interface FailureTypeRow {
  failure_type: string;
  count: number;
  downtime_hours: number;
}

export interface PartUsageRow {
  part_name: string;
  total_quantity: number;
  interventions: number;
}

export interface PartsByEquipmentRow {
  equipment_id: number;
  equipment_name: string;
  line_name: string;
  total_quantity: number;
  distinct_parts: number;
  interventions: number;
}

export interface TechnicianOption {
  id: number;
  full_name: string;
  matricule: string | null;
}

export interface FailureTypeItem {
  id: number;
  name: string;
  is_active: boolean;
}

export interface KpiTarget {
  id: number;
  scope_type: "global" | "project" | "line" | "equipment";
  scope_id: number | null;
  availability_target: number | null;
  mttr_target_minutes: number | null;
  mtbf_target_hours: number | null;
  downtime_rate_target: number | null;
}

// ---------- Predictive Maintenance Module ----------
export type RiskLevel = "red" | "orange" | "green";

export interface RiskFactor {
  factor: string;
  value: string;
  contribution: number;
}

export interface PredictionRow {
  equipment_id: number;
  equipment_name: string;
  line_name: string;
  project_name: string;
  score: number;
  risk_level: RiskLevel;
  horizon_days: number;
  model_version: string;
  run_date: string;
  mtbf_days: number | null;
  days_since_last_failure: number | null;
  n_failures: number;
  last_failure_type: string | null;
  top_factors: RiskFactor[];
}

export interface PredictionList {
  run_date: string | null;
  model_version: string | null;
  horizon_days: number;
  red: number;
  orange: number;
  green: number;
  total: number;
  predictions: PredictionRow[];
}

export interface FailureHistoryRow {
  date: string;
  stop_time: string;
  failure_type: string;
  downtime_hours: number | null;
  repair_hours: number | null;
}

export interface ScoreHistoryRow {
  run_date: string;
  score: number;
  risk_level: RiskLevel;
  model_version: string;
}

export interface MachineRiskDetail {
  equipment_id: number;
  equipment_name: string;
  line_name: string;
  project_name: string;
  score: number;
  risk_level: RiskLevel;
  horizon_days: number;
  model_version: string;
  run_date: string | null;
  mtbf_days: number | null;
  days_since_last_failure: number | null;
  n_failures: number;
  last_failure_type: string | null;
  top_factors: RiskFactor[];
  failure_history: FailureHistoryRow[];
  score_history: ScoreHistoryRow[];
}

export interface RecomputeResult {
  run_date: string;
  model_version: string;
  horizon_days: number;
  machines_scored: number;
  red: number;
  orange: number;
  green: number;
}

export interface PredictionConfig {
  red_threshold: number;
  orange_threshold: number;
  horizon_days: number;
  champion_model_version_id: number | null;
  champion_name: string | null;
  /** False when champion_name names a model whose .joblib file is missing on
   *  this host (e.g. after a redeploy with no persistent /models storage) —
   *  scoring has already fallen back to the statistical method regardless. */
  champion_available: boolean;
}

export interface GenerateSyntheticResult {
  machines: number;
  interventions: number;
  corrective: number;
  preventive: number;
  problem_machines: number;
  degrading_machines: number;
  pareto_top20_share: number;
  months: number;
  seed: number;
  span_start: string;
  span_end: string;
  warnings: string[];
}

export interface BacktestFold {
  as_of: string;
  n_machines: number;
  n_failed: number;
  base_rate: number;
  top_k: number;
  precision_at_k: number;
  recall: number;
  lift: number;
}

export interface BacktestReport {
  model_version: string;
  horizon_days: number;
  top_k: number;
  base_rate: number;
  precision_at_k: number;
  recall: number;
  lift: number;
  meets_target: boolean;
  n_cases: number;
  n_failures: number;
  folds: BacktestFold[];
}

export interface TrainResult {
  trained: boolean;
  message: string;
  promoted: boolean;
  algorithm: string | null;
  version: string | null;
  cv_roc_auc: number | null;
  n_rows: number | null;
  n_positive: number | null;
  l1_lift: number | null;
  l2_lift: number | null;
  feature_importances: Record<string, number> | null;
}

export interface ModelVersion {
  id: number;
  name: string;
  level: number;
  algorithm: string;
  is_champion: boolean;
  metrics: string | null;
  notes: string;
  created_at: string;
}

// ---- AI assistant & weekly reports ----

export interface AssistantStatus {
  configured: boolean;
  model: string;
}

export interface ToolTraceEntry {
  tool: string;
  arguments: Record<string, unknown>;
  duration_ms: number;
  ok: boolean;
}

export interface AssistantReply {
  reply: string;
  trace: ToolTraceEntry[];
  model: string;
}

export interface ReportChart {
  id: string;
  kind: "line" | "barh";
  title: string;
  x_key: string;
  value_key: string;
  unit: string;
  data: Record<string, unknown>[];
}

export interface AiReportSummary {
  id: number;
  year: number;
  cw: number;
  period_start: string;
  period_end: string;
  status: "complete" | "no_ai";
  model: string;
  created_at: string;
}

export interface AiReportNarrative {
  executive_summary?: string;
  highlights?: string[];
  concerns?: string[];
  recommendations?: string[];
}

export interface AiReportFull extends AiReportSummary {
  data: {
    period: { year: number; cw: number; from: string; to: string; label: string };
    overall: {
      interventions: number;
      downtime_hours: number;
      planned_hours: number;
      availability_pct: number | null;
      mttr_minutes: number | null;
    };
    previous_week: { interventions: number; downtime_hours: number };
    delta: { interventions: number; downtime_hours: number };
    per_project: KpiRow[];
    charts: ReportChart[];
    notable_interventions: Record<string, unknown>[];
    current_risks: {
      top_risks: { equipment_name: string; line_name: string; score: number; risk_level: string }[];
    };
  };
  narrative: AiReportNarrative;
}
