import { useEffect, useState } from "react";
import { api } from "../../api";
import type { Equipment, KpiTarget, Line, Project } from "../../types";
import { Button, Card, DataTable, EmptyState, Select, TextInput, type Column } from "../../ui";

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

  const columns: Column<KpiTarget>[] = [
    { key: "scope", header: "Scope", render: (t) => scopeName(t) },
    {
      key: "availability",
      header: "Availability ≥",
      align: "right",
      render: (t) => (t.availability_target != null ? `${t.availability_target}%` : "—"),
    },
    { key: "mttr", header: "MTTR ≤ (min)", align: "right", render: (t) => t.mttr_target_minutes ?? "—" },
    { key: "mtbf", header: "MTBF ≥ (h)", align: "right", render: (t) => t.mtbf_target_hours ?? "—" },
    {
      key: "downtime_rate",
      header: "Downtime rate ≤",
      align: "right",
      render: (t) => (t.downtime_rate_target != null ? `${t.downtime_rate_target}%` : "—"),
    },
    {
      key: "actions",
      header: "",
      align: "right",
      render: (t) => (
        <div className="row-actions">
          <Button size="sm" variant="danger-outline" onClick={() => remove(t.id)}>Delete</Button>
        </div>
      ),
    },
  ];

  return (
    <>
      <Card title="Set a KPI target" subtitle="The most specific scope wins: equipment > line > project > global">
        <div className="grid grid-tiles">
          <Select
            label="Scope"
            value={scopeType}
            onChange={(e) => { setScopeType(e.target.value as KpiTarget["scope_type"]); setScopeId(""); }}
          >
            <option value="global">Global</option>
            <option value="project">Project</option>
            <option value="line">Line</option>
            <option value="equipment">Equipment</option>
          </Select>
          {scopeType !== "global" && (
            <Select label={`Which ${scopeType}`} value={scopeId} onChange={(e) => setScopeId(e.target.value)}>
              <option value="">Select…</option>
              {scopeOptions.map((o) => (
                <option key={o.id} value={o.id}>{o.name}</option>
              ))}
            </Select>
          )}
          <TextInput
            type="number"
            step="0.1"
            label="Availability ≥ (%)"
            value={availability}
            onChange={(e) => setAvailability(e.target.value)}
          />
          <TextInput
            type="number"
            step="0.1"
            label="MTTR ≤ (min)"
            value={mttr}
            onChange={(e) => setMttr(e.target.value)}
          />
          <TextInput
            type="number"
            step="0.1"
            label="MTBF ≥ (h)"
            value={mtbf}
            onChange={(e) => setMtbf(e.target.value)}
          />
          <TextInput
            type="number"
            step="0.1"
            label="Downtime rate ≤ (%)"
            value={downtimeRate}
            onChange={(e) => setDowntimeRate(e.target.value)}
          />
        </div>
        {error && <div className="error" style={{ marginTop: "var(--space-4)" }}>{error}</div>}
        <div className="row" style={{ marginTop: "var(--space-4)" }}>
          <Button variant="primary" onClick={save} disabled={scopeType !== "global" && !scopeId}>
            Save target
          </Button>
        </div>
      </Card>

      <Card title="Existing targets">
        <DataTable
          columns={columns}
          rows={targets}
          rowKey={(t) => t.id}
          empty={
            <EmptyState
              icon="🎯"
              title="No targets defined yet"
              hint="Set one above and the dashboard will start comparing against it."
            />
          }
        />
      </Card>
    </>
  );
}
