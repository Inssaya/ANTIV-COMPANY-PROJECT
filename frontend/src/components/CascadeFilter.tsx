import { useEffect, useState } from "react";
import { api } from "../api";
import type { Equipment, Line, Project } from "../types";
import { isoWeek, isoWeekMonday } from "../util";

export interface Scope {
  projectId: string;
  lineId: string;
  equipmentId: string;
}

export const EMPTY_SCOPE: Scope = { projectId: "", lineId: "", equipmentId: "" };

/**
 * Shared cascading Project → Line → Equipment filter.
 * Renders three labeled selects meant to sit inside a `.filter-row` grid.
 * Changing project clears line+equipment; changing line clears equipment.
 */
export default function CascadeFilter({
  value,
  onChange,
  includeInactiveEquipment = false,
}: {
  value: Scope;
  onChange: (v: Scope) => void;
  includeInactiveEquipment?: boolean;
}) {
  const [projects, setProjects] = useState<Project[]>([]);
  const [lines, setLines] = useState<Line[]>([]);
  const [equipment, setEquipment] = useState<Equipment[]>([]);

  useEffect(() => {
    api.get<Project[]>("/api/catalogue/projects").then(setProjects);
    api.get<Line[]>("/api/catalogue/lines").then(setLines);
    api
      .get<Equipment[]>(`/api/catalogue/equipment${includeInactiveEquipment ? "?include_inactive=true" : ""}`)
      .then(setEquipment);
  }, [includeInactiveEquipment]);

  const filteredLines = value.projectId ? lines.filter((l) => l.project_id === Number(value.projectId)) : lines;
  const filteredEquipment = value.lineId ? equipment.filter((e) => e.line_id === Number(value.lineId)) : equipment;

  return (
    <>
      <div>
        <label>Project</label>
        <select
          value={value.projectId}
          onChange={(e) => onChange({ projectId: e.target.value, lineId: "", equipmentId: "" })}
        >
          <option value="">All</option>
          {projects.map((p) => (
            <option key={p.id} value={p.id}>{p.name}</option>
          ))}
        </select>
      </div>
      <div>
        <label>Line</label>
        <select
          value={value.lineId}
          onChange={(e) => onChange({ ...value, lineId: e.target.value, equipmentId: "" })}
        >
          <option value="">All</option>
          {filteredLines.map((l) => (
            <option key={l.id} value={l.id}>{l.name}</option>
          ))}
        </select>
      </div>
      <div>
        <label>Equipment</label>
        <select value={value.equipmentId} onChange={(e) => onChange({ ...value, equipmentId: e.target.value })}>
          <option value="">All</option>
          {filteredEquipment.map((eq) => (
            <option key={eq.id} value={eq.id}>{eq.name}</option>
          ))}
        </select>
      </div>
    </>
  );
}

/** Touch-friendly ISO-week stepper: ◀ CW n · year ▶ (replaces raw year+week inputs). */
export function WeekPicker({
  year,
  cw,
  onChange,
}: {
  year: number;
  cw: number;
  onChange: (v: { year: number; cw: number }) => void;
}) {
  const step = (deltaDays: number) => {
    const monday = isoWeekMonday(year, cw);
    monday.setUTCDate(monday.getUTCDate() + deltaDays);
    onChange(isoWeek(monday));
  };
  return (
    <div style={{ minWidth: 0 }}>
      <label>Week</label>
      <div style={{ display: "flex", alignItems: "center", gap: 4 }}>
        <button
          className="secondary"
          style={{ width: 38, minWidth: 38, padding: "9px 0", flexShrink: 0 }}
          aria-label="Previous week"
          onClick={() => step(-7)}
        >
          ◀
        </button>
        <span style={{ flex: 1, textAlign: "center", fontWeight: 600, whiteSpace: "nowrap", fontSize: 14, minWidth: 0 }}>
          CW {cw} · {year}
        </span>
        <button
          className="secondary"
          style={{ width: 38, minWidth: 38, padding: "9px 0", flexShrink: 0 }}
          aria-label="Next week"
          onClick={() => step(7)}
        >
          ▶
        </button>
      </div>
    </div>
  );
}
