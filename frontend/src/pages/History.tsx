import { useEffect, useMemo, useState } from "react";
import { api } from "../api";
import { useAuth } from "../auth";
import CascadeFilter, { EMPTY_SCOPE, type Scope } from "../components/CascadeFilter";
import Modal from "../components/Modal";
import type { AuditEntry, Intervention, User } from "../types";
import { formatDuration, formatLocal } from "../util";

type SortKey = "date" | "repair" | "downtime";

/**
 * Intervention list. Technicians see their own history; admins see all
 * technicians' interventions with a technician filter/column. Both can
 * correct entries (audited).
 */
export default function History() {
  const { user } = useAuth();
  const isAdmin = user?.role === "admin";

  const [items, setItems] = useState<Intervention[]>([]);
  const [technicians, setTechnicians] = useState<User[]>([]);
  const [error, setError] = useState("");

  // Filters
  const [scope, setScope] = useState<Scope>(EMPTY_SCOPE);
  const [technicianId, setTechnicianId] = useState("");
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");

  const [sortKey, setSortKey] = useState<SortKey>("date");
  const [sortAsc, setSortAsc] = useState(false);

  const [editing, setEditing] = useState<Intervention | null>(null);

  const load = () => {
    const params = new URLSearchParams();
    if (scope.projectId) params.set("project_id", scope.projectId);
    if (scope.lineId) params.set("line_id", scope.lineId);
    if (scope.equipmentId) params.set("equipment_id", scope.equipmentId);
    if (technicianId) params.set("technician_id", technicianId);
    if (dateFrom) params.set("date_from", dateFrom);
    if (dateTo) params.set("date_to", dateTo);
    api
      .get<Intervention[]>(`/api/interventions?${params}`)
      .then(setItems)
      .catch((e) => setError(e.message));
  };

  useEffect(load, [scope, technicianId, dateFrom, dateTo]);
  useEffect(() => {
    if (isAdmin) api.get<User[]>("/api/users").then(setTechnicians);
  }, [isAdmin]);

  const sorted = useMemo(() => {
    const arr = [...items];
    const val = (iv: Intervention) =>
      sortKey === "date"
        ? new Date(iv.stop_time).getTime()
        : sortKey === "repair"
          ? (iv.repair_time_seconds ?? -1)
          : (iv.downtime_seconds ?? -1);
    arr.sort((a, b) => (sortAsc ? val(a) - val(b) : val(b) - val(a)));
    return arr;
  }, [items, sortKey, sortAsc]);

  const header = (label: string, key: SortKey) => (
    <th
      onClick={() => {
        if (sortKey === key) setSortAsc(!sortAsc);
        else {
          setSortKey(key);
          setSortAsc(false);
        }
      }}
    >
      {label} {sortKey === key ? (sortAsc ? "▲" : "▼") : ""}
    </th>
  );

  return (
    <div>
      <div className="page-head">
        <div>
          <h2>{isAdmin ? "Interventions" : "My history"}</h2>
          <p className="page-sub">
            {isAdmin ? "All technicians' interventions — click Correct to fix an entry (audited)" : "Your recorded interventions"}
            {" · "}{sorted.length} shown
          </p>
        </div>
      </div>
      <div className="card toolbar">
        <div className="filter-row">
          <CascadeFilter value={scope} onChange={setScope} includeInactiveEquipment />
          {isAdmin && (
            <div>
              <label>Technician</label>
              <select value={technicianId} onChange={(e) => setTechnicianId(e.target.value)}>
                <option value="">All</option>
                {technicians.map((t) => (
                  <option key={t.id} value={t.id}>
                    {t.full_name}{t.matricule ? ` (${t.matricule})` : ""}
                  </option>
                ))}
              </select>
            </div>
          )}
          <div>
            <label>From</label>
            <input type="date" value={dateFrom} onChange={(e) => setDateFrom(e.target.value)} />
          </div>
          <div>
            <label>To</label>
            <input type="date" value={dateTo} onChange={(e) => setDateTo(e.target.value)} />
          </div>
        </div>
      </div>

      {error && <div className="error">{error}</div>}

      <div className="card">
        {sorted.length === 0 ? (
          <div className="empty">
            <div className="icon">🗂</div>
            <h4>No interventions match the filters</h4>
            <p style={{ margin: 0 }}>Try widening the date range or clearing a filter.</p>
          </div>
        ) : (
        <div className="table-wrap">
        <table>
          <thead>
            <tr>
              {header("Stop time", "date")}
              {isAdmin && <th>Technician</th>}
              <th>CW</th>
              <th>Project</th>
              <th>Line</th>
              <th>Equipment</th>
              <th>Failure</th>
              {header("Repair time", "repair")}
              {header("Downtime", "downtime")}
              <th>Status</th>
              <th></th>
            </tr>
          </thead>
          <tbody>
            {sorted.map((iv) => (
              <tr key={iv.id}>
                <td className="num">{formatLocal(iv.stop_time)}</td>
                {isAdmin && <td>{iv.technician_name}</td>}
                <td className="num">{iv.cw}</td>
                <td>{iv.project_name}</td>
                <td>{iv.line_name}</td>
                <td>{iv.equipment_name}</td>
                <td>{iv.failure_type}</td>
                <td className="num">{formatDuration(iv.repair_time_seconds)}</td>
                <td className="num">{formatDuration(iv.downtime_seconds)}</td>
                <td>
                  <span className={`badge ${iv.status === "finished" ? "ok" : "progress"}`}>{iv.status}</span>
                </td>
                <td>
                  <button className="secondary" style={{ minHeight: 34, padding: "4px 12px" }} onClick={() => setEditing(iv)}>
                    Correct
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        </div>
        )}
      </div>

      {editing && (
        <EditModal
          intervention={editing}
          failureTypesUrl="/api/interventions/failure-types"
          onClose={() => setEditing(null)}
          onSaved={() => {
            setEditing(null);
            load();
          }}
        />
      )}
    </div>
  );
}

function toLocalInputValue(iso: string | null): string {
  if (!iso) return "";
  const d = new Date(iso);
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

function EditModal({
  intervention,
  failureTypesUrl,
  onClose,
  onSaved,
}: {
  intervention: Intervention;
  failureTypesUrl: string;
  onClose: () => void;
  onSaved: () => void;
}) {
  const [failureTypes, setFailureTypes] = useState<string[]>([]);
  const [audit, setAudit] = useState<AuditEntry[]>([]);
  const [problem, setProblem] = useState(intervention.problem_description);
  const [action, setAction] = useState(intervention.action_taken);
  const [failureType, setFailureType] = useState(intervention.failure_type);
  const [stop, setStop] = useState(toLocalInputValue(intervention.stop_time));
  const [start, setStart] = useState(toLocalInputValue(intervention.start_time));
  const [end, setEnd] = useState(toLocalInputValue(intervention.end_time));
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    api.get<string[]>(failureTypesUrl).then(setFailureTypes);
    api.get<AuditEntry[]>(`/api/interventions/${intervention.id}/audit`).then(setAudit);
  }, [failureTypesUrl, intervention.id]);

  const save = async () => {
    setBusy(true);
    setError("");
    try {
      // datetime-local values are local time; convert to ISO with timezone.
      const body: Record<string, unknown> = {
        problem_description: problem,
        action_taken: action,
        failure_type: failureType,
      };
      if (stop) body.stop_time = new Date(stop).toISOString();
      if (start) body.start_time = new Date(start).toISOString();
      if (end) body.end_time = new Date(end).toISOString();
      await api.patch(`/api/interventions/${intervention.id}`, body);
      onSaved();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Save failed");
    } finally {
      setBusy(false);
    }
  };

  return (
    <Modal maxWidth={440}>
      <h3>Correct intervention #{intervention.id}</h3>
        <p className="muted">Every change is recorded in the audit trail.</p>

        <label>Stop time</label>
        <input type="datetime-local" value={stop} onChange={(e) => setStop(e.target.value)} />
        <label>Start repair</label>
        <input type="datetime-local" value={start} onChange={(e) => setStart(e.target.value)} />
        <label>End repair</label>
        <input type="datetime-local" value={end} onChange={(e) => setEnd(e.target.value)} />

        <label>Type (failure category — for KPI grouping)</label>
        <select value={failureType} onChange={(e) => setFailureType(e.target.value)}>
          {failureTypes.map((ft) => (
            <option key={ft}>{ft}</option>
          ))}
        </select>
        <label>Problem description — cause (free text)</label>
        <textarea rows={2} value={problem} onChange={(e) => setProblem(e.target.value)} />
        <label>Action taken (free text)</label>
        <textarea rows={2} value={action} onChange={(e) => setAction(e.target.value)} />

        {error && <div className="error">{error}</div>}
        <div style={{ display: "flex", gap: 8, marginTop: 14 }}>
          <button onClick={save} disabled={busy} style={{ flex: 1 }}>Save</button>
          <button className="secondary" onClick={onClose} style={{ flex: 1 }}>Cancel</button>
        </div>

      {audit.length > 0 && (
        <div style={{ marginTop: 14 }}>
          <h4 style={{ margin: "0 0 6px" }}>Previous corrections</h4>
          <div style={{ maxHeight: 140, overflowY: "auto" }}>
            {audit.map((a) => (
              <div key={a.id} className="muted" style={{ padding: "4px 0", borderBottom: "1px solid var(--border)" }}>
                {formatLocal(a.changed_at)} — <strong>{a.field_changed}</strong>: “{a.old_value ?? "—"}” → “
                {a.new_value ?? "—"}”
              </div>
            ))}
          </div>
        </div>
      )}
    </Modal>
  );
}
