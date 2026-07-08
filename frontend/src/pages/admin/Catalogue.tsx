import { useEffect, useMemo, useState } from "react";
import { api } from "../../api";
import type { Equipment, Line, Project } from "../../types";

/** Admin catalogue: projects → lines → equipment (with shifts, soft-delete). */
export default function Catalogue() {
  const [projects, setProjects] = useState<Project[]>([]);
  const [lines, setLines] = useState<Line[]>([]);
  const [equipment, setEquipment] = useState<Equipment[]>([]);
  const [error, setError] = useState("");

  const [selectedProject, setSelectedProject] = useState<number | null>(null);
  const [selectedLine, setSelectedLine] = useState<number | null>(null);
  const [lineQuery, setLineQuery] = useState("");

  const [newProject, setNewProject] = useState("");
  const [newLine, setNewLine] = useState("");
  const [newEq, setNewEq] = useState({ name: "", n_shift: "3", h_shift: "7.67" });

  const load = () => {
    api.get<Project[]>("/api/catalogue/projects").then(setProjects).catch((e) => setError(e.message));
    api.get<Line[]>("/api/catalogue/lines").then(setLines);
    api.get<Equipment[]>("/api/catalogue/equipment?include_inactive=true").then(setEquipment);
  };
  useEffect(load, []);

  const run = async (fn: () => Promise<unknown>) => {
    setError("");
    try {
      await fn();
      load();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Operation failed");
    }
  };

  const projectLines = useMemo(() => {
    const list = lines.filter((l) => l.project_id === selectedProject);
    const q = lineQuery.trim().toLowerCase();
    return q ? list.filter((l) => l.name.toLowerCase().includes(q)) : list;
  }, [lines, selectedProject, lineQuery]);
  const lineEquipment = equipment.filter((e) => e.line_id === selectedLine);
  const selectedProjectName = projects.find((p) => p.id === selectedProject)?.name;

  return (
    <div>
      {error && <div className="error">{error}</div>}
      <p className="muted" style={{ marginTop: 0 }}>
        Select a project, then a line, to see and edit its equipment.
      </p>
      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(280px, 1fr))", gap: 16 }}>
        {/* Projects */}
        <div className="card">
          <h3>Projects <span className="muted">({projects.length})</span></h3>
          <div className="list-scroll">
            {projects.map((p) => (
              <div
                key={p.id}
                className={"row-item" + (selectedProject === p.id ? " selected" : "")}
                onClick={() => { setSelectedProject(p.id); setSelectedLine(null); setLineQuery(""); }}
              >
                <span>{p.name}</span>
                <button
                  className="icon-btn"
                  title={`Delete project ${p.name}`}
                  onClick={(e) => {
                    e.stopPropagation();
                    if (window.confirm(`Delete project "${p.name}" and everything under it?`))
                      run(() => api.delete(`/api/catalogue/projects/${p.id}`));
                  }}
                >
                  ✕
                </button>
              </div>
            ))}
          </div>
          <div style={{ display: "flex", gap: 8, marginTop: 8 }}>
            <input placeholder="New project name" value={newProject} onChange={(e) => setNewProject(e.target.value)} />
            <button
              disabled={!newProject.trim()}
              onClick={() => run(async () => { await api.post("/api/catalogue/projects", { name: newProject.trim() }); setNewProject(""); })}
            >
              Add
            </button>
          </div>
        </div>

        {/* Lines */}
        <div className="card">
          <h3>
            Lines {selectedProjectName ? `— ${selectedProjectName}` : ""}{" "}
            {selectedProject && <span className="muted">({projectLines.length})</span>}
          </h3>
          {!selectedProject && <p className="muted">Select a project.</p>}
          {selectedProject && (
            <input
              placeholder="Filter lines…"
              value={lineQuery}
              onChange={(e) => setLineQuery(e.target.value)}
              style={{ marginBottom: 8 }}
            />
          )}
          <div className="list-scroll">
            {projectLines.map((l) => (
              <div
                key={l.id}
                className={"row-item" + (selectedLine === l.id ? " selected" : "")}
                onClick={() => setSelectedLine(l.id)}
              >
                <span>{l.name}</span>
                <button
                  className="icon-btn"
                  title={`Delete line ${l.name}`}
                  onClick={(e) => {
                    e.stopPropagation();
                    if (window.confirm(`Delete line "${l.name}" and its equipment?`))
                      run(() => api.delete(`/api/catalogue/lines/${l.id}`));
                  }}
                >
                  ✕
                </button>
              </div>
            ))}
          </div>
          {selectedProject && (
            <div style={{ display: "flex", gap: 8, marginTop: 8 }}>
              <input placeholder="New line name" value={newLine} onChange={(e) => setNewLine(e.target.value)} />
              <button
                disabled={!newLine.trim()}
                onClick={() =>
                  run(async () => {
                    await api.post("/api/catalogue/lines", { name: newLine.trim(), project_id: selectedProject });
                    setNewLine("");
                  })
                }
              >
                Add
              </button>
            </div>
          )}
        </div>

        {/* Equipment */}
        <div className="card">
          <h3>Equipment {selectedLine ? `— ${lines.find((l) => l.id === selectedLine)?.name}` : ""}</h3>
          {!selectedLine && <p className="muted">Select a line.</p>}
          <div className="list-scroll">
            {lineEquipment.map((eq) => (
              <EquipmentRow key={eq.id} eq={eq} onChanged={load} onError={setError} />
            ))}
          </div>
          {selectedLine && (
            <div style={{ marginTop: 8 }}>
              <input
                placeholder="New equipment name"
                value={newEq.name}
                onChange={(e) => setNewEq({ ...newEq, name: e.target.value })}
              />
              <div style={{ display: "flex", gap: 8, marginTop: 6 }}>
                <input
                  type="number"
                  title="Shifts per day"
                  placeholder="n_shift"
                  value={newEq.n_shift}
                  onChange={(e) => setNewEq({ ...newEq, n_shift: e.target.value })}
                />
                <input
                  type="number"
                  step="0.01"
                  title="Hours per shift"
                  placeholder="h_shift"
                  value={newEq.h_shift}
                  onChange={(e) => setNewEq({ ...newEq, h_shift: e.target.value })}
                />
                <button
                  disabled={!newEq.name.trim()}
                  onClick={() =>
                    run(async () => {
                      await api.post("/api/catalogue/equipment", {
                        name: newEq.name.trim(),
                        line_id: selectedLine,
                        n_shift: Number(newEq.n_shift),
                        h_shift: Number(newEq.h_shift),
                      });
                      setNewEq({ ...newEq, name: "" });
                    })
                  }
                >
                  Add
                </button>
              </div>
              <p className="muted">n_shift = shifts/day · h_shift = hours/shift (e.g. 7.67)</p>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

function EquipmentRow({ eq, onChanged, onError }: { eq: Equipment; onChanged: () => void; onError: (m: string) => void }) {
  const [editing, setEditing] = useState(false);
  const [nShift, setNShift] = useState(String(eq.n_shift));
  const [hShift, setHShift] = useState(String(eq.h_shift));

  const save = async () => {
    try {
      await api.patch(`/api/catalogue/equipment/${eq.id}`, { n_shift: Number(nShift), h_shift: Number(hShift) });
      setEditing(false);
      onChanged();
    } catch (e) {
      onError(e instanceof Error ? e.message : "Update failed");
    }
  };

  const toggleActive = async () => {
    try {
      if (eq.is_active) await api.delete(`/api/catalogue/equipment/${eq.id}`); // soft-delete if it has history
      else await api.patch(`/api/catalogue/equipment/${eq.id}`, { is_active: true });
      onChanged();
    } catch (e) {
      onError(e instanceof Error ? e.message : "Update failed");
    }
  };

  return (
    <div style={{ padding: "6px 10px", borderBottom: "1px solid var(--border)", opacity: eq.is_active ? 1 : 0.5, fontSize: 14 }}>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8 }}>
        <span>
          {eq.name} {!eq.is_active && <span className="badge bad">inactive</span>}
          <span className="muted"> · {eq.n_shift}×{eq.h_shift}h</span>
        </span>
        <span style={{ display: "flex", gap: 6, flexShrink: 0 }}>
          <button className="icon-btn" style={{ color: "var(--primary)" }} onClick={() => setEditing(!editing)}>
            Edit
          </button>
          <button className="icon-btn" onClick={toggleActive}>
            {eq.is_active ? "Deactivate" : "Reactivate"}
          </button>
        </span>
      </div>
      {editing && (
        <div style={{ display: "flex", gap: 8, marginTop: 6 }}>
          <input type="number" value={nShift} onChange={(e) => setNShift(e.target.value)} title="Shifts per day" />
          <input type="number" step="0.01" value={hShift} onChange={(e) => setHShift(e.target.value)} title="Hours per shift" />
          <button onClick={save}>Save</button>
        </div>
      )}
    </div>
  );
}
