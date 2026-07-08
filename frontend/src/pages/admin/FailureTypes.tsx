import { useEffect, useState } from "react";
import { api } from "../../api";
import type { FailureTypeItem } from "../../types";

/**
 * Admin management of failure-type categories (the technician "Type" dropdown).
 * Type is a short category used for KPI grouping only — the technician's
 * problem description (cause) and action remain free text. A type already used
 * by an intervention is deactivated (kept for history) rather than hard-deleted;
 * an unused type is removed outright. Renames cascade to existing interventions.
 */
export default function FailureTypes() {
  const [types, setTypes] = useState<FailureTypeItem[]>([]);
  const [newName, setNewName] = useState("");
  const [error, setError] = useState("");

  const load = () =>
    api.get<FailureTypeItem[]>("/api/failure-types?include_inactive=true").then(setTypes).catch((e) => setError(e.message));
  useEffect(() => {
    load();
  }, []);

  const run = async (fn: () => Promise<unknown>) => {
    setError("");
    try {
      await fn();
      load();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Operation failed");
    }
  };

  return (
    <div style={{ maxWidth: 680, margin: "0 auto" }}>
      <div className="card">
        <h3>Add a failure type</h3>
        <p className="muted" style={{ marginTop: 0 }}>
          Short categories shown in the technician's <strong>Type</strong> dropdown and used to group KPIs.
          Renaming updates all existing interventions. A type in use can only be deactivated (hidden from the
          dropdown, kept in history); an unused one is deleted.
        </p>
        <div style={{ display: "flex", gap: 8 }}>
          <input placeholder="New failure type (e.g. Hydraulic)" value={newName} onChange={(e) => setNewName(e.target.value)} />
          <button
            disabled={!newName.trim()}
            onClick={() => run(async () => { await api.post("/api/failure-types", { name: newName.trim() }); setNewName(""); })}
          >
            Add
          </button>
        </div>
        {error && <div className="error">{error}</div>}
      </div>

      <div className="card">
        <h3>Failure types <span className="muted">({types.length})</span></h3>
        {types.length === 0 && <p className="muted">No failure types yet — add one above.</p>}
        {types.map((t) => (
          <TypeRow key={t.id} type={t} onRun={run} />
        ))}
      </div>
    </div>
  );
}

function TypeRow({ type, onRun }: { type: FailureTypeItem; onRun: (fn: () => Promise<unknown>) => void }) {
  const [editing, setEditing] = useState(false);
  const [name, setName] = useState(type.name);

  return (
    <div
      style={{
        display: "flex",
        alignItems: "center",
        gap: 8,
        padding: "10px 4px",
        borderBottom: "1px solid var(--border)",
        opacity: type.is_active ? 1 : 0.55,
        flexWrap: "wrap",
      }}
    >
      {editing ? (
        <>
          <input value={name} onChange={(e) => setName(e.target.value)} style={{ flex: 1, minWidth: 140 }} />
          <button
            disabled={!name.trim()}
            onClick={() =>
              onRun(async () => {
                await api.patch(`/api/failure-types/${type.id}`, { name: name.trim() });
                setEditing(false);
              })
            }
          >
            Save
          </button>
          <button className="secondary" onClick={() => { setEditing(false); setName(type.name); }}>
            Cancel
          </button>
        </>
      ) : (
        <>
          <span style={{ flex: 1, minWidth: 140 }}>
            {type.name} {!type.is_active && <span className="badge bad">inactive</span>}
          </span>
          <button className="secondary" style={{ minHeight: 34, padding: "4px 12px" }} onClick={() => setEditing(true)}>
            Rename
          </button>
          {!type.is_active && (
            <button
              className="secondary"
              style={{ minHeight: 34, padding: "4px 12px" }}
              onClick={() => onRun(() => api.patch(`/api/failure-types/${type.id}`, { is_active: true }))}
            >
              Reactivate
            </button>
          )}
          <button
            className="danger"
            style={{ minHeight: 34, padding: "4px 12px" }}
            onClick={() => {
              if (window.confirm(`Delete failure type "${type.name}"? If it's used by interventions it will be deactivated instead.`))
                onRun(() => api.delete(`/api/failure-types/${type.id}`));
            }}
          >
            Delete
          </button>
        </>
      )}
    </div>
  );
}
