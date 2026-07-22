import { useEffect, useMemo, useState } from "react";
import { api } from "../../api";
import type { Equipment, Line, Project } from "../../types";
import { Button, Card, Pill, TextInput, Textarea } from "../../ui";

/** Admin catalogue: projects → lines → equipment (rename, shifts, identity, soft-delete). */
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
  const [newEq, setNewEq] = useState({ name: "", n_shift: "3", h_shift: "7.67", serial_no: "" });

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
    <>
      {error && <div className="error">{error}</div>}
      <p className="note">
        Select a project, then a line, to see and edit its equipment. Renames propagate to all history.
      </p>
      <div className="grid grid-auto">
        {/* Projects */}
        <Card title={<>Projects <span className="muted">({projects.length})</span></>}>
          <div className="list-scroll">
            {projects.map((p) => (
              <RenamableRow
                key={p.id}
                name={p.name}
                selected={selectedProject === p.id}
                onSelect={() => { setSelectedProject(p.id); setSelectedLine(null); setLineQuery(""); }}
                onRename={(name) => run(() => api.patch(`/api/catalogue/projects/${p.id}`, { name }))}
                onDelete={() => {
                  if (window.confirm(`Delete project "${p.name}" and everything under it?`))
                    run(() => api.delete(`/api/catalogue/projects/${p.id}`));
                }}
              />
            ))}
          </div>
          <div className="add-row">
            <input
              placeholder="New project name"
              aria-label="New project name"
              value={newProject}
              onChange={(e) => setNewProject(e.target.value)}
            />
            <Button
              icon="plus"
              disabled={!newProject.trim()}
              onClick={() => run(async () => { await api.post("/api/catalogue/projects", { name: newProject.trim() }); setNewProject(""); })}
            >
              Add
            </Button>
          </div>
        </Card>

        {/* Lines */}
        <Card
          title={
            <>
              Lines {selectedProjectName ? `— ${selectedProjectName}` : ""}{" "}
              {selectedProject && <span className="muted">({projectLines.length})</span>}
            </>
          }
        >
          {!selectedProject && <p className="muted">Select a project.</p>}
          {selectedProject && (
            <div style={{ marginBottom: "var(--space-2)" }}>
              <input
                placeholder="Filter lines…"
                aria-label="Filter lines"
                value={lineQuery}
                onChange={(e) => setLineQuery(e.target.value)}
              />
            </div>
          )}
          <div className="list-scroll">
            {projectLines.map((l) => (
              <RenamableRow
                key={l.id}
                name={l.name}
                selected={selectedLine === l.id}
                onSelect={() => setSelectedLine(l.id)}
                onRename={(name) => run(() => api.patch(`/api/catalogue/lines/${l.id}`, { name }))}
                onDelete={() => {
                  if (window.confirm(`Delete line "${l.name}" and its equipment?`))
                    run(() => api.delete(`/api/catalogue/lines/${l.id}`));
                }}
              />
            ))}
          </div>
          {selectedProject && (
            <div className="add-row">
              <input
                placeholder="New line name"
                aria-label="New line name"
                value={newLine}
                onChange={(e) => setNewLine(e.target.value)}
              />
              <Button
                icon="plus"
                disabled={!newLine.trim()}
                onClick={() =>
                  run(async () => {
                    await api.post("/api/catalogue/lines", { name: newLine.trim(), project_id: selectedProject });
                    setNewLine("");
                  })
                }
              >
                Add
              </Button>
            </div>
          )}
        </Card>

        {/* Equipment */}
        <Card title={<>Equipment {selectedLine ? `— ${lines.find((l) => l.id === selectedLine)?.name}` : ""}</>}>
          {!selectedLine && <p className="muted">Select a line.</p>}
          <div className="list-scroll">
            {lineEquipment.map((eq) => (
              <EquipmentRow key={eq.id} eq={eq} onChanged={load} onError={setError} />
            ))}
          </div>
          {selectedLine && (
            <div className="stack-sm" style={{ marginTop: "var(--space-2)" }}>
              <TextInput
                label="New equipment name"
                value={newEq.name}
                onChange={(e) => setNewEq({ ...newEq, name: e.target.value })}
              />
              <TextInput
                label="Serial number (optional, unique)"
                value={newEq.serial_no}
                onChange={(e) => setNewEq({ ...newEq, serial_no: e.target.value })}
              />
              <div className="form-grid form-row-2">
                <TextInput
                  type="number"
                  label="Shifts/day"
                  value={newEq.n_shift}
                  onChange={(e) => setNewEq({ ...newEq, n_shift: e.target.value })}
                />
                <TextInput
                  type="number"
                  step="0.01"
                  label="Hours/shift"
                  value={newEq.h_shift}
                  onChange={(e) => setNewEq({ ...newEq, h_shift: e.target.value })}
                />
              </div>
              <div className="row">
                <Button
                  icon="plus"
                  disabled={!newEq.name.trim()}
                  onClick={() =>
                    run(async () => {
                      await api.post("/api/catalogue/equipment", {
                        name: newEq.name.trim(),
                        line_id: selectedLine,
                        n_shift: Number(newEq.n_shift),
                        h_shift: Number(newEq.h_shift),
                        serial_no: newEq.serial_no.trim() || null,
                      });
                      setNewEq({ ...newEq, name: "", serial_no: "" });
                    })
                  }
                >
                  Add
                </Button>
              </div>
              <p className="muted">n_shift = shifts/day · h_shift = hours/shift (e.g. 7.67)</p>
            </div>
          )}
        </Card>
      </div>
    </>
  );
}

/** A list row whose name can be clicked to select and pencil-edited to rename. */
function RenamableRow({
  name,
  selected,
  onSelect,
  onRename,
  onDelete,
}: {
  name: string;
  selected: boolean;
  onSelect: () => void;
  onRename: (name: string) => void;
  onDelete: () => void;
}) {
  const [editing, setEditing] = useState(false);
  const [value, setValue] = useState(name);

  if (editing) {
    return (
      <div className="row-item">
        <input
          autoFocus
          aria-label={`Rename ${name}`}
          value={value}
          onChange={(e) => setValue(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" && value.trim()) { onRename(value.trim()); setEditing(false); }
            if (e.key === "Escape") { setValue(name); setEditing(false); }
          }}
        />
        <span className="row-item-actions">
          <Button
            size="sm"
            variant="primary"
            disabled={!value.trim()}
            onClick={() => { onRename(value.trim()); setEditing(false); }}
          >
            Save
          </Button>
          <Button
            size="sm"
            variant="ghost"
            icon="close"
            iconOnly
            aria-label="Cancel rename"
            onClick={() => { setValue(name); setEditing(false); }}
          />
        </span>
      </div>
    );
  }

  return (
    <div className={"row-item" + (selected ? " selected" : "")} onClick={onSelect}>
      <span>{name}</span>
      <span className="row-item-actions">
        <Button
          size="sm"
          variant="ghost"
          title={`Rename ${name}`}
          onClick={(e) => { e.stopPropagation(); setValue(name); setEditing(true); }}
        >
          Rename
        </Button>
        <Button
          size="sm"
          variant="ghost"
          icon="close"
          iconOnly
          title={`Delete ${name}`}
          aria-label={`Delete ${name}`}
          onClick={(e) => { e.stopPropagation(); onDelete(); }}
        />
      </span>
    </div>
  );
}

function EquipmentRow({ eq, onChanged, onError }: { eq: Equipment; onChanged: () => void; onError: (m: string) => void }) {
  const [editing, setEditing] = useState(false);
  const [form, setForm] = useState({
    name: eq.name,
    n_shift: String(eq.n_shift),
    h_shift: String(eq.h_shift),
    serial_no: eq.serial_no ?? "",
    manufacturer: eq.manufacturer ?? "",
    model: eq.model ?? "",
    notes: eq.notes ?? "",
  });

  const save = async () => {
    try {
      await api.patch(`/api/catalogue/equipment/${eq.id}`, {
        name: form.name.trim(),
        n_shift: Number(form.n_shift),
        h_shift: Number(form.h_shift),
        serial_no: form.serial_no.trim() || null,
        manufacturer: form.manufacturer.trim() || null,
        model: form.model.trim() || null,
        notes: form.notes.trim() || null,
      });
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

  const identity = [eq.manufacturer, eq.model].filter(Boolean).join(" ");

  return (
    <div className="equipment-row" style={{ opacity: eq.is_active ? 1 : 0.55 }}>
      <div className="row" style={{ justifyContent: "space-between", flexWrap: "nowrap" }}>
        <span className="badge-cluster" style={{ flexWrap: "wrap" }}>
          <span className="strong">{eq.name}</span>
          {!eq.is_active && <Pill tone="danger">inactive</Pill>}
          <span className="muted">· {eq.n_shift}×{eq.h_shift}h</span>
          {eq.serial_no && <span className="muted">· S/N {eq.serial_no}</span>}
          {identity && <span className="muted">· {identity}</span>}
        </span>
        <span className="row-item-actions">
          <Button size="sm" variant="ghost" onClick={() => setEditing(!editing)}>
            {editing ? "Close" : "Edit"}
          </Button>
          <Button size="sm" variant="ghost" onClick={toggleActive}>
            {eq.is_active ? "Deactivate" : "Reactivate"}
          </Button>
        </span>
      </div>
      {editing && (
        <div className="stack-sm" style={{ marginTop: "var(--space-3)" }}>
          <TextInput label="Name" value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} />
          <div className="form-grid form-row-2">
            <TextInput
              type="number"
              label="Shifts/day"
              value={form.n_shift}
              onChange={(e) => setForm({ ...form, n_shift: e.target.value })}
            />
            <TextInput
              type="number"
              step="0.01"
              label="Hours/shift"
              value={form.h_shift}
              onChange={(e) => setForm({ ...form, h_shift: e.target.value })}
            />
          </div>
          <TextInput
            label="Serial number (unique)"
            value={form.serial_no}
            onChange={(e) => setForm({ ...form, serial_no: e.target.value })}
          />
          <div className="form-grid form-row-2">
            <TextInput
              label="Manufacturer"
              value={form.manufacturer}
              onChange={(e) => setForm({ ...form, manufacturer: e.target.value })}
            />
            <TextInput label="Model" value={form.model} onChange={(e) => setForm({ ...form, model: e.target.value })} />
          </div>
          <Textarea label="Notes" value={form.notes} onChange={(e) => setForm({ ...form, notes: e.target.value })} />
          <div className="row">
            <Button variant="primary" disabled={!form.name.trim()} onClick={save}>Save</Button>
            <Button onClick={() => setEditing(false)}>Cancel</Button>
          </div>
        </div>
      )}
    </div>
  );
}
