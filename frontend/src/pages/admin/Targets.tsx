import { useEffect, useState } from "react";
import { api } from "../../api";
import type { Equipment, KpiTarget, Line, Project } from "../../types";

/** KPI target editor. Most specific scope wins: equipment > line > project > global. */
export default function Targets() {
  const [targets, setTargets] = useState<KpiTarget[]>([]);
  const [projects, setProjects] = useState<Project[]>([]);
  const [lines, setLines] = useState<Line[]>([]);
  const [equipment, setEquipment] = useState<Equipment[]>([]);
  const [error, setError] = useState("");

  // New-target form
  const [scopeType, setScopeType] = useState<KpiTarget["scope_type"]>("global");
  const [scopeId, setScopeId] = useState("");
  const [availability, setAvailability] = useState("");
  const [mttr, setMttr] = useState("");
  const [mtbf, setMtbf] = useState("");
  const [downtimeRate, setDowntimeRate] = useState("");

  const load = () => {
    api.get<KpiTarget[]>("/api/kpi/targets").then(setTargets).catch((e) => setError(e.message));
  };

  useEffect(() => {
    load();
    api.get<Project[]>("/api/catalogue/projects").then(setProjects);
    api.get<Line[]>("/api/catalogue/lines").then(setLines);
    api.get<Equipment[]>("/api/catalogue/equipment").then(setEquipment);
  }, []);

  const scopeName = (t: KpiTarget): string => {
    if (t.scope_type === "global") return "Global (all)";
    if (t.scope_type === "project") return `Project: ${projects.find((p) => p.id === t.scope_id)?.name ?? t.scope_id}`;
    if (t.scope_type === "line") return `Line: ${lines.find((l) => l.id === t.scope_id)?.name ?? t.scope_id}`;
    return `Equipment: ${equipment.find((e) => e.id === t.scope_id)?.name ?? t.scope_id}`;
  };

  const scopeOptions =
    scopeType === "project" ? projects : scopeType === "line" ? lines : scopeType === "equipment" ? equipment : [];

  const save = async () => {
    setError("");
    try {
      await api.put("/api/kpi/targets", {
        scope_type: scopeType,
        scope_id: scopeType === "global" ? null : Number(scopeId),
        availability_target: availability === "" ? null : Number(availability),
        mttr_target_minutes: mttr === "" ? null : Number(mttr),
        mtbf_target_hours: mtbf === "" ? null : Number(mtbf),
        downtime_rate_target: downtimeRate === "" ? null : Number(downtimeRate),
      });
      setAvailability("");
      setMttr("");
      setMtbf("");
      setDowntimeRate("");
      load();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Save failed");
    }
  };

  const remove = async (id: number) => {
    await api.delete(`/api/kpi/targets/${id}`);
    load();
  };

  return (
    <div>
      <div className="card">
        <h3>Set a KPI target</h3>
        <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(150px, 1fr))", gap: 8 }}>
          <div>
            <label>Scope</label>
            <select value={scopeType} onChange={(e) => { setScopeType(e.target.value as KpiTarget["scope_type"]); setScopeId(""); }}>
              <option value="global">Global</option>
              <option value="project">Project</option>
              <option value="line">Line</option>
              <option value="equipment">Equipment</option>
            </select>
          </div>
          {scopeType !== "global" && (
            <div>
              <label>Which {scopeType}</label>
              <select value={scopeId} onChange={(e) => setScopeId(e.target.value)}>
                <option value="">Select…</option>
                {scopeOptions.map((o) => (
                  <option key={o.id} value={o.id}>{o.name}</option>
                ))}
              </select>
            </div>
          )}
          <div>
            <label>Availability ≥ (%)</label>
            <input type="number" step="0.1" value={availability} onChange={(e) => setAvailability(e.target.value)} />
          </div>
          <div>
            <label>MTTR ≤ (min)</label>
            <input type="number" step="0.1" value={mttr} onChange={(e) => setMttr(e.target.value)} />
          </div>
          <div>
            <label>MTBF ≥ (h)</label>
            <input type="number" step="0.1" value={mtbf} onChange={(e) => setMtbf(e.target.value)} />
          </div>
          <div>
            <label>Downtime rate ≤ (%)</label>
            <input type="number" step="0.1" value={downtimeRate} onChange={(e) => setDowntimeRate(e.target.value)} />
          </div>
        </div>
        {error && <div className="error">{error}</div>}
        <button style={{ marginTop: 12 }} onClick={save} disabled={scopeType !== "global" && !scopeId}>
          Save target
        </button>
      </div>

      <div className="card" style={{ overflowX: "auto" }}>
        <h3>Existing targets</h3>
        <table>
          <thead>
            <tr>
              <th>Scope</th>
              <th>Availability ≥</th>
              <th>MTTR ≤ (min)</th>
              <th>MTBF ≥ (h)</th>
              <th>Downtime rate ≤</th>
              <th></th>
            </tr>
          </thead>
          <tbody>
            {targets.map((t) => (
              <tr key={t.id}>
                <td>{scopeName(t)}</td>
                <td>{t.availability_target ?? "—"}{t.availability_target != null ? "%" : ""}</td>
                <td>{t.mttr_target_minutes ?? "—"}</td>
                <td>{t.mtbf_target_hours ?? "—"}</td>
                <td>{t.downtime_rate_target ?? "—"}{t.downtime_rate_target != null ? "%" : ""}</td>
                <td>
                  <button className="danger" onClick={() => remove(t.id)}>Delete</button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        {targets.length === 0 && <p className="muted">No targets defined yet.</p>}
      </div>
    </div>
  );
}
