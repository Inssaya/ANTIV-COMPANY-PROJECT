import { useEffect, useState } from "react";
import { api } from "../../api";
import type { FailureTypeItem } from "../../types";
import { Button, Card, Pill } from "../../ui";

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
    <div className="narrow-column">
      <Card
        title="Add a failure type"
        subtitle="Short categories shown in the technician's Type dropdown and used to group KPIs"
      >
        <p className="note" style={{ marginBottom: "var(--space-4)" }}>
          Renaming updates all existing interventions. A type in use can only be deactivated (hidden from the
          dropdown, kept in history); an unused one is deleted.
        </p>
        <div className="add-row">
          <input
            placeholder="New failure type (e.g. Hydraulic)"
            aria-label="New failure type"
            value={newName}
            onChange={(e) => setNewName(e.target.value)}
          />
          <Button
            variant="primary"
            icon="plus"
            disabled={!newName.trim()}
            onClick={() => run(async () => { await api.post("/api/failure-types", { name: newName.trim() }); setNewName(""); })}
          >
            Add
          </Button>
        </div>
        {error && <div className="error" style={{ marginTop: "var(--space-4)" }}>{error}</div>}
      </Card>

      <Card title={<>Failure types <span className="muted">({types.length})</span></>}>
        {types.length === 0 && <p className="muted">No failure types yet — add one above.</p>}
        {types.map((t) => (
          <TypeRow key={t.id} type={t} onRun={run} />
        ))}
      </Card>
    </div>
  );
}

function TypeRow({ type, onRun }: { type: FailureTypeItem; onRun: (fn: () => Promise<unknown>) => void }) {
  const [editing, setEditing] = useState(false);
  const [name, setName] = useState(type.name);

  return (
    <div className="type-row" style={{ opacity: type.is_active ? 1 : 0.55 }}>
      {editing ? (
        <>
          <input
            aria-label={`Rename ${type.name}`}
            value={name}
            onChange={(e) => setName(e.target.value)}
            autoFocus
          />
          <span className="row-item-actions">
            <Button
              size="sm"
              variant="primary"
              disabled={!name.trim()}
              onClick={() =>
                onRun(async () => {
                  await api.patch(`/api/failure-types/${type.id}`, { name: name.trim() });
                  setEditing(false);
                })
              }
            >
              Save
            </Button>
            <Button size="sm" onClick={() => { setEditing(false); setName(type.name); }}>
              Cancel
            </Button>
          </span>
        </>
      ) : (
        <>
          <span className="badge-cluster">
            <span className="strong">{type.name}</span>
            {!type.is_active && <Pill tone="danger">inactive</Pill>}
          </span>
          <span className="row-item-actions">
            <Button size="sm" onClick={() => setEditing(true)}>Rename</Button>
            {!type.is_active && (
              <Button size="sm" onClick={() => onRun(() => api.patch(`/api/failure-types/${type.id}`, { is_active: true }))}>
                Reactivate
              </Button>
            )}
            <Button
              size="sm"
              variant="danger-outline"
              onClick={() => {
                if (window.confirm(`Delete failure type "${type.name}"? If it's used by interventions it will be deactivated instead.`))
                  onRun(() => api.delete(`/api/failure-types/${type.id}`));
              }}
            >
              Delete
            </Button>
          </span>
        </>
      )}
    </div>
  );
}
