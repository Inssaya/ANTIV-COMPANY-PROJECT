// Shared API types (mirror backend Pydantic schemas).

export type Role = "technician" | "admin";
export type InterventionStatus = "in_progress" | "finished";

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
}

export interface DataOperation {
  id: number;
  action: "import" | "export";
  category: string;
  filename: string;
  summary: string;
  user_name: string | null;
  created_at: string;
}

export interface BackupFile {
  filename: string;
  size_bytes: number;
  created_at: string;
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
}

export interface Intervention {
  id: number;
  equipment_id: number;
  technician_id: number;
  cw: number;
  date: string;
  stop_time: string;
  start_time: string | null;
  end_time: string | null;
  status: InterventionStatus;
  problem_description: string;
  action_taken: string;
  failure_type: string;
  downtime_seconds: number | null;
  repair_time_seconds: number | null;
  equipment_name: string;
  line_name: string;
  project_name: string;
  technician_name: string;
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
