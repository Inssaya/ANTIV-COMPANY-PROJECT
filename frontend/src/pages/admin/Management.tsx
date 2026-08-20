// Built by Yassine Sinif - AI & Data Engineer Intern - Aptiv, Tangier
// Development period: 1 July 2026 - 21 August 2026

import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../../api";
import type { BackupFile, DataOperation, Equipment, FailureTypeItem, KpiTarget, Line, Project } from "../../types";
import { Button, Card, Icon, Modal, Pill, TextInput, Textarea, type IconName } from "../../ui";
import { useI18n, type MessageId } from "../../i18n";
import { formatLocal } from "../../util";
import Files from "./Files";
import Import, { DangerZone } from "./Import";
import Reports from "./Reports";
import Users from "./Users";

/**
 * MANAGEMENT — everything administrative lives inside it, one section at a
 * time below a slim nav: PLANT | USERS | DATA | REPORTS.
 *
 * PLANT is a tree (projects ▸ lines ▸ machines) kept narrow on the LEFT, so
 * the INSPECTOR on the RIGHT gets the room: identity, machine details and the
 * KPI targets of exactly the selected scope (the tree IS the scope picker).
 * Failure types are a popup, not a place.
 */

export type MgmtSection = "plant" | "users" | "data" | "reports";

const SECTIONS: { key: MgmtSection; to: string; labelId: MessageId; icon: IconName }[] = [
  { key: "plant", to: "/management", labelId: "mgmt.plant", icon: "wrench" },
  { key: "users", to: "/management/users", labelId: "mgmt.users", icon: "users" },
  { key: "data", to: "/management/data", labelId: "mgmt.data", icon: "database" },
  { key: "reports", to: "/management/reports", labelId: "mgmt.reports", icon: "doc" },
];

export default function Management({ section = "plant" }: { section?: MgmtSection }) {
  const { t } = useI18n();
  const [plantQuery, setPlantQuery] = useState("");
  const [plantGlobalOpen, setPlantGlobalOpen] = useState(false);
  const [plantVocabOpen, setPlantVocabOpen] = useState(false);
  const [usersCreateOpen, setUsersCreateOpen] = useState(false);

  return (
    <>
      {/* Section nav sits on the LEFT — it is where you are, so it reads first.
          Section-specific actions sit on the right, in the same row. */}
      <div className="mgmt-header-row">
        <nav className="mgmt-nav" aria-label="Management sections">
          {SECTIONS.map((s) => (
            <Link
              key={s.key}
              to={s.to}
              className={"mgmt-nav-item" + (section === s.key ? " active" : "")}
              aria-current={section === s.key ? "page" : undefined}
            >
              <Icon name={s.icon} size={15} />
              {t(s.labelId)}
            </Link>
          ))}
        </nav>

        {section === "plant" ? (
          <div className="mgmt-topbar">
            <div className="room-search mgmt-topbar-search">
              <Icon name="search" size={18} />
              <input
                placeholder={t("mgmt.filterColumns")}
                aria-label="Search the plant"
                value={plantQuery}
                onChange={(e) => setPlantQuery(e.target.value)}
              />
            </div>
            <div className="row mgmt-topbar-actions">
              <Button size="sm" icon="target" onClick={() => setPlantGlobalOpen((o) => !o)}>{t("mgmt.globalTargets")}</Button>
              <Button size="sm" icon="settings" onClick={() => setPlantVocabOpen(true)}>{t("mgmt.failureTypes")}</Button>
            </div>
          </div>
        ) : section === "users" ? (
          <div className="mgmt-topbar">
            <div className="mgmt-topbar-spacer" />
            <div className="row mgmt-topbar-actions">
              <Button variant="primary" size="sm" icon="plus" onClick={() => setUsersCreateOpen(true)}>
                Create user
              </Button>
            </div>
          </div>
        ) : <div className="mgmt-topbar-spacer" />}
      </div>

      {section === "plant" && (
        <Plant
          q={plantQuery}
          globalOpen={plantGlobalOpen}
          vocabOpen={plantVocabOpen}
          onCloseVocab={() => setPlantVocabOpen(false)}
        />
      )}
      {section === "users" && (
        <Users createOpen={usersCreateOpen} onCloseCreate={() => setUsersCreateOpen(false)} />
      )}
      {section === "data" && <DataSection />}
      {section === "reports" && <Reports />}
    </>
  );
}

/* ================================================================
   PLANT — the miller columns: Projects | Lines | Machines, side by
   side, each its own scrollable panel. Scales to hundreds of
   projects and thousands of lines because each column scrolls
   independently — the page itself never grows. Per-row actions
   (targets / rename / delete) stay inline; a click expands a small
   panel directly under that row inside its column.
   ================================================================ */

type PlantEditItem =
  | { kind: "project"; project: Project }
  | { kind: "line"; line: Line }
  | { kind: "equipment"; eq: Equipment };

function Plant({
  q,
  globalOpen,
  vocabOpen,
  onCloseVocab,
}: {
  q: string;
  globalOpen: boolean;
  vocabOpen: boolean;
  onCloseVocab: () => void;
}) {
  const { t } = useI18n();
  const [projects, setProjects] = useState<Project[]>([]);
  const [lines, setLines] = useState<Line[]>([]);
  const [equipment, setEquipment] = useState<Equipment[]>([]);
  const [targets, setTargets] = useState<KpiTarget[]>([]);
  const [error, setError] = useState("");

  const [projId, setProjId] = useState<number | null>(null);
  const [lineId, setLineId] = useState<number | null>(null);
  const [editingItem, setEditingItem] = useState<PlantEditItem | null>(null);

  const load = useCallback(() => {
    api.get<Project[]>("/api/catalogue/projects").then(setProjects).catch((e) => setError(e.message));
    api.get<Line[]>("/api/catalogue/lines").then(setLines).catch(() => {});
    api.get<Equipment[]>("/api/catalogue/equipment?include_inactive=true").then(setEquipment).catch(() => {});
    api.get<KpiTarget[]>("/api/kpi/targets").then(setTargets).catch(() => {});
  }, []);
  useEffect(load, [load]);

  const run = async (fn: () => Promise<unknown>) => {
    setError("");
    try {
      await fn();
      load();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Operation failed");
    }
  };

  const ql = q.trim().toLowerCase();
  const hit = (s: string) => !ql || s.toLowerCase().includes(ql);

  const visProjects = projects.filter((p) => hit(p.name));
  const visLines = lines.filter((l) => (projId ? l.project_id === projId : false) && hit(l.name));
  const visMachines = equipment.filter((m) => (lineId ? m.line_id === lineId : false) && hit(m.name));

  const lineCount = (p: Project) => lines.filter((l) => l.project_id === p.id).length;
  const machineCount = (l: Line) => equipment.filter((m) => m.line_id === l.id).length;

  const linesWithTarget = new Set(
    targets.filter((t) => t.scope_type === "line" && t.scope_id != null).map((t) => t.scope_id as number),
  );

  return (
    <div className="stack cat-fill" style={{ gap: "var(--space-3)" }}>
      {error && <div className="error">{error}</div>}

      {globalOpen && (
        <Card padding="sm">
          <TargetEditor scopeType="global" scopeId={null} targets={targets} onRun={run} />
        </Card>
      )}

      {editingItem && (
        <EditPlantItemModal
          item={editingItem}
          targets={targets}
          onClose={() => setEditingItem(null)}
          onRun={run}
        />
      )}

      <div className="cat-cols">
        {/* ---- Projects ---- */}
        <section className="reg-col">
          <div className="reg-head">
            <span className="reg-title">{t("mgmt.projects")}</span>
            <span className="reg-count">{visProjects.length}</span>
          </div>
          <div className="reg-list">
            {visProjects.map((p) => (
              <ColItem
                key={p.id}
                name={p.name}
                count={`${lineCount(p)} ${t("mgmt.lines").toLowerCase()}`}
                selected={projId === p.id}
                onSelect={() => { setProjId(p.id); setLineId(null); }}
                onEdit={() => setEditingItem({ kind: "project", project: p })}
                onDelete={() => {
                  if (window.confirm(`Delete project "${p.name}" and everything under it?`)) {
                    run(() => api.delete(`/api/catalogue/projects/${p.id}`));
                    if (projId === p.id) { setProjId(null); setLineId(null); }
                  }
                }}
              />
            ))}
            {visProjects.length === 0 && <div className="reg-empty">No project matches.</div>}
            <InlineAdd labelId="mgmt.addProject" onAdd={(name) => run(() => api.post("/api/catalogue/projects", { name }))} />
          </div>
        </section>

        {/* ---- Lines ---- */}
        <section className="reg-col">
          <div className="reg-head">
            <span className="reg-title">{t("mgmt.lines")}</span>
            <span className="reg-count">{projId ? visLines.length : "—"}</span>
          </div>
          <div className="reg-list">
            {!projId && <div className="reg-empty">{t("mgmt.selectProject")}</div>}
            {projId && visLines.map((l) => (
              <ColItem
                key={l.id}
                name={l.name}
                count={`${machineCount(l)} ${t("mgmt.machines").toLowerCase()}`}
                selected={lineId === l.id}
                gapDot={!linesWithTarget.has(l.id)}
                onSelect={() => setLineId(l.id)}
                onEdit={() => setEditingItem({ kind: "line", line: l })}
                onDelete={() => {
                  if (window.confirm(`Delete line "${l.name}" and its machines?`)) {
                    run(() => api.delete(`/api/catalogue/lines/${l.id}`));
                    if (lineId === l.id) setLineId(null);
                  }
                }}
              />
            ))}
            {projId && visLines.length === 0 && <div className="reg-empty">{t("mgmt.noLines")}</div>}
            {projId && (
              <InlineAdd
                labelId="mgmt.addLine"
                onAdd={(name) => run(() => api.post("/api/catalogue/lines", { name, project_id: projId }))}
              />
            )}
          </div>
        </section>

        {/* ---- Machines ---- */}
        <section className="reg-col">
          <div className="reg-head">
            <span className="reg-title">{t("mgmt.machines")}</span>
            <span className="reg-count">{lineId ? visMachines.length : "—"}</span>
          </div>
          <div className="reg-list">
            {!lineId && <div className="reg-empty">{t("mgmt.selectLine")}</div>}
            {lineId && visMachines.map((m) => (
              <MachineColItem key={m.id} eq={m} onEdit={() => setEditingItem({ kind: "equipment", eq: m })} onRun={run} />
            ))}
            {lineId && visMachines.length === 0 && <div className="reg-empty">{t("mgmt.noMachines")}</div>}
            {lineId && (
              <InlineAdd
                labelId="mgmt.addMachine"
                onAdd={(name) =>
                  run(() => api.post("/api/catalogue/equipment", { name, line_id: lineId, n_shift: 3, h_shift: 7.67 }))
                }
              />
            )}
          </div>
        </section>
      </div>

      {vocabOpen && <FailureTypesModal onClose={onCloseVocab} />}
    </div>
  );
}

/** One row in the Projects/Lines columns: select on click, with inline
 *  targets / rename / delete that expand right under the row. */
function ColItem({
  name,
  count,
  selected,
  gapDot = false,
  onSelect,
  onEdit,
  onDelete,
}: {
  name: string;
  count: string;
  selected: boolean;
  gapDot?: boolean;
  onSelect: () => void;
  onEdit: () => void;
  onDelete: () => void;
}) {
  return (
    <div>
      <div className={"outline-row col-row" + (selected ? " selected" : "")} onClick={onSelect} role="button" tabIndex={0}
        onKeyDown={(e) => { if (e.key === "Enter") onSelect(); }}>
        <span className="outline-name">{name}</span>
        {gapDot && <span className="gap-dot" title="No KPI target set for this line" />}
        <span className="outline-count">{count}</span>
        <span className="outline-actions" onClick={(e) => e.stopPropagation()}>
          <Button size="sm" variant="ghost" icon="edit" iconOnly aria-label="Edit" title="Edit"
            onClick={onEdit} />
          <Button size="sm" variant="ghost" icon="trash" iconOnly aria-label="Delete" title="Delete"
            onClick={onDelete} />
        </span>
      </div>
    </div>
  );
}

/** One row in the Machines column: LED + shifts, edit expands the full
 *  machine form under the row; retire/reactivate inline. */
function MachineColItem({
  eq,
  onEdit,
  onRun,
}: {
  eq: Equipment;
  onEdit: () => void;
  onRun: (fn: () => Promise<unknown>) => void;
}) {
  return (
    <div>
      <div className={"outline-row col-row" + (eq.is_active ? "" : " inactive")}>
        <span className="led" />
        <span className="outline-name">{eq.name}</span>
        <span className="outline-count">{eq.n_shift}×{eq.h_shift}h</span>
        {!eq.is_active && <Pill tone="danger">retired</Pill>}
        <span className="outline-actions">
          <Button size="sm" variant="ghost" icon="edit" iconOnly aria-label="Edit machine" title="Edit machine"
            onClick={onEdit} />
          <Button
            size="sm"
            variant="ghost"
            icon={eq.is_active ? "trash" : "refresh"}
            iconOnly
            aria-label={eq.is_active ? "Retire machine" : "Reactivate machine"}
            title={eq.is_active ? "Retire" : "Reactivate"}
            onClick={() =>
              onRun(() =>
                eq.is_active
                  ? api.delete(`/api/catalogue/equipment/${eq.id}`)
                  : api.patch(`/api/catalogue/equipment/${eq.id}`, { is_active: true }),
              )
            }
          />
        </span>
      </div>
    </div>
  );
}

function EditPlantItemModal({
  item,
  targets,
  onClose,
  onRun,
}: {
  item: PlantEditItem;
  targets: KpiTarget[];
  onClose: () => void;
  onRun: (fn: () => Promise<unknown>) => void;
}) {
  if (item.kind === "equipment") {
    return (
      <Modal maxWidth={720} title="Edit machine" subtitle="Update machine details and KPI targets in one place." onClose={onClose}>
        <MachineDetails eq={item.eq} targets={targets} onRun={onRun} onSaved={onClose} />
      </Modal>
    );
  }

  const scopeType = item.kind;
  const scopeId = item.kind === "project" ? item.project.id : item.line.id;
  const name = item.kind === "project" ? item.project.name : item.line.name;

  return (
    <Modal maxWidth={720} title={`Edit ${item.kind}`} subtitle="Rename the scope and adjust its KPI targets without editing the table." onClose={onClose}>
      <EditScopeForm
        scopeType={scopeType}
        scopeId={scopeId}
        initialName={name}
        targets={targets}
        onRun={onRun}
        onClose={onClose}
      />
    </Modal>
  );
}

function EditScopeForm({
  scopeType,
  scopeId,
  initialName,
  targets,
  onRun,
  onClose,
}: {
  scopeType: "project" | "line";
  scopeId: number;
  initialName: string;
  targets: KpiTarget[];
  onRun: (fn: () => Promise<unknown>) => void;
  onClose: () => void;
}) {
  const [name, setName] = useState(initialName);

  useEffect(() => {
    setName(initialName);
  }, [initialName, scopeId, scopeType]);

  const save = () =>
    onRun(async () => {
      const path = scopeType === "project" ? `/api/catalogue/projects/${scopeId}` : `/api/catalogue/lines/${scopeId}`;
      await api.patch(path, { name: name.trim() });
      onClose();
    });

  return (
    <div className="stack-sm">
      <TextInput label="Name" value={name} onChange={(e) => setName(e.target.value)} autoFocus />
      <TargetEditor scopeType={scopeType} scopeId={scopeId} targets={targets} onRun={onRun} />
      <div className="row-end">
        <Button variant="primary" disabled={!name.trim() || name.trim() === initialName} onClick={save}>
          Save changes
        </Button>
      </div>
    </div>
  );
}

/** Ghost row that turns into an input on click — adding stays inline. */
function InlineAdd({ labelId, onAdd }: { labelId: MessageId; onAdd: (name: string) => void }) {
  const { t } = useI18n();
  const [editing, setEditing] = useState(false);
  const [name, setName] = useState("");
  const placeholder = t(labelId);
  if (!editing)
    return (
      <button className="tree-add" onClick={() => setEditing(true)}>
        <Icon name="plus" size={13} /> {placeholder}
      </button>
    );
  return (
    <div className="tree-add" style={{ cursor: "default" }}>
      <input
        autoFocus
        placeholder={placeholder}
        aria-label={placeholder}
        value={name}
        onChange={(e) => setName(e.target.value)}
        onKeyDown={(e) => {
          if (e.key === "Enter" && name.trim()) {
            onAdd(name.trim());
            setName("");
            setEditing(false);
          }
          if (e.key === "Escape") setEditing(false);
        }}
        onBlur={() => { if (!name.trim()) setEditing(false); }}
      />
    </div>
  );
}

function MachineDetails({
  eq,
  targets,
  onRun,
  onSaved,
}: {
  eq: Equipment;
  targets: KpiTarget[];
  onRun: (fn: () => Promise<unknown>) => void;
  onSaved?: () => void;
}) {
  const { t } = useI18n();
  const [f, setF] = useState({
    n_shift: String(eq.n_shift),
    h_shift: String(eq.h_shift),
    serial_no: eq.serial_no ?? "",
    manufacturer: eq.manufacturer ?? "",
    model: eq.model ?? "",
    notes: eq.notes ?? "",
  });
  useEffect(() => {
    setF({
      n_shift: String(eq.n_shift),
      h_shift: String(eq.h_shift),
      serial_no: eq.serial_no ?? "",
      manufacturer: eq.manufacturer ?? "",
      model: eq.model ?? "",
      notes: eq.notes ?? "",
    });
  }, [eq]);

  return (
    <div>
      <div className="insp-section">Machine</div>
      <div className="stack-sm">
        <div className="insp-grid-2">
          <TextInput type="number" label={t("mgmt.shiftsDay")} value={f.n_shift} onChange={(e) => setF({ ...f, n_shift: e.target.value })} />
          <TextInput type="number" step="0.01" label={t("mgmt.hoursShift")} value={f.h_shift} onChange={(e) => setF({ ...f, h_shift: e.target.value })} />
        </div>
        <TextInput label={t("mgmt.serial")} value={f.serial_no} onChange={(e) => setF({ ...f, serial_no: e.target.value })} />
        <div className="insp-grid-2">
          <TextInput label={t("mgmt.manufacturer")} value={f.manufacturer} onChange={(e) => setF({ ...f, manufacturer: e.target.value })} />
          <TextInput label={t("mgmt.model")} value={f.model} onChange={(e) => setF({ ...f, model: e.target.value })} />
        </div>
        <Textarea label={t("mgmt.notes")} rows={2} value={f.notes} onChange={(e) => setF({ ...f, notes: e.target.value })} />
        <div className="row">
          <Button
            size="sm"
            variant="primary"
            onClick={() => {
              onRun(() =>
                api.patch(`/api/catalogue/equipment/${eq.id}`, {
                  n_shift: Number(f.n_shift),
                  h_shift: Number(f.h_shift),
                  serial_no: f.serial_no.trim() || null,
                  manufacturer: f.manufacturer.trim() || null,
                  model: f.model.trim() || null,
                  notes: f.notes.trim() || null,
                }),
              );
              onSaved?.();
            }}
          >
            {t("mgmt.saveMachine")}
          </Button>
        </div>
        <TargetEditor scopeType="equipment" scopeId={eq.id} targets={targets} onRun={onRun} />
      </div>
    </div>
  );
}

/** KPI targets for a scope — targets are edited in place, right under the
 *  row they belong to (the outline is the scope picker). */
function TargetEditor({
  scopeType,
  scopeId,
  targets,
  onRun,
}: {
  scopeType: KpiTarget["scope_type"];
  scopeId: number | null;
  targets: KpiTarget[];
  onRun: (fn: () => Promise<unknown>) => void;
}) {
  const { t } = useI18n();
  const existing = targets.find(
    (t) => t.scope_type === scopeType && (scopeType === "global" ? true : t.scope_id === scopeId),
  );
  const [f, setF] = useState({ availability: "", mttr: "", mtbf: "", dtr: "" });
  useEffect(() => {
    setF({
      availability: existing?.availability_target?.toString() ?? "",
      mttr: existing?.mttr_target_minutes?.toString() ?? "",
      mtbf: existing?.mtbf_target_hours?.toString() ?? "",
      dtr: existing?.downtime_rate_target?.toString() ?? "",
    });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [existing?.id, scopeType, scopeId]);

  const save = () =>
    onRun(() =>
      api.put("/api/kpi/targets", {
        scope_type: scopeType,
        scope_id: scopeId,
        availability_target: f.availability === "" ? null : Number(f.availability),
        mttr_target_minutes: f.mttr === "" ? null : Number(f.mttr),
        mtbf_target_hours: f.mtbf === "" ? null : Number(f.mtbf),
        downtime_rate_target: f.dtr === "" ? null : Number(f.dtr),
      }),
    );

  return (
    <div>
      <div className="insp-section">{t("mgmt.kpiTargets")}</div>
      <div className="stack-sm">
        <div className="insp-grid-4">
          <TextInput type="number" step="0.1" label="Availability ≥ %" value={f.availability}
            onChange={(e) => setF({ ...f, availability: e.target.value })} />
          <TextInput type="number" step="0.1" label="MTTR ≤ min" value={f.mttr}
            onChange={(e) => setF({ ...f, mttr: e.target.value })} />
          <TextInput type="number" step="0.1" label="MTBF ≥ h" value={f.mtbf}
            onChange={(e) => setF({ ...f, mtbf: e.target.value })} />
          <TextInput type="number" step="0.1" label="DT rate ≤ %" value={f.dtr}
            onChange={(e) => setF({ ...f, dtr: e.target.value })} />
        </div>
        <div className="row">
          <Button size="sm" variant="primary" onClick={save}>
            {existing ? t("mgmt.updateTargets") : t("mgmt.setTargets")}
          </Button>
          {existing && (
            <Button size="sm" variant="danger-outline"
              onClick={() => onRun(() => api.delete(`/api/kpi/targets/${existing.id}`))}>
              {t("mgmt.clear")}
            </Button>
          )}
        </div>
        <p className="muted" style={{ fontSize: 11 }}>
          {t("mgmt.scopeRule")}
        </p>
      </div>
    </div>
  );
}

/* ================================================================
   Failure types — a function, not a place: a popup editor
   ================================================================ */

function FailureTypesModal({ onClose }: { onClose: () => void }) {
  const [types, setTypes] = useState<FailureTypeItem[]>([]);
  const [name, setName] = useState("");
  const [error, setError] = useState("");

  const load = () =>
    api.get<FailureTypeItem[]>("/api/failure-types?include_inactive=true").then(setTypes).catch((e) => setError(e.message));
  useEffect(() => { load(); }, []);

  const run = async (fn: () => Promise<unknown>) => {
    setError("");
    try {
      await fn();
      load();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Operation failed");
    }
  };

  const add = () => {
    if (!name.trim()) return;
    run(async () => { await api.post("/api/failure-types", { name: name.trim() }); setName(""); });
  };

  return (
    <Modal
      maxWidth={480}
      title="Failure types"
      subtitle="The technician's Type dropdown — renames cascade to history; a type in use is deactivated, never lost"
      onClose={onClose}
    >
      <div className="reg-add">
        <input
          placeholder="New failure type (e.g. Hydraulic)"
          aria-label="New failure type"
          value={name}
          onChange={(e) => setName(e.target.value)}
          onKeyDown={(e) => e.key === "Enter" && add()}
        />
        <Button size="sm" icon="plus" disabled={!name.trim()} onClick={add}>Add</Button>
      </div>

      {error && <div className="error">{error}</div>}

      <div className="detail-list">
        {types.map((t) => (
          <div className="detail-row" key={t.id}>
            <span className="badge-cluster">
              <span className={t.is_active ? "strong" : "muted"}>{t.name}</span>
              {!t.is_active && <Pill tone="danger">inactive</Pill>}
            </span>
            <span className="row-actions">
              <Button
                size="sm"
                variant="ghost"
                onClick={() => {
                  const v = window.prompt(`Rename "${t.name}" (updates all history):`, t.name);
                  if (v?.trim() && v.trim() !== t.name) run(() => api.patch(`/api/failure-types/${t.id}`, { name: v.trim() }));
                }}
              >
                Rename
              </Button>
              {!t.is_active && (
                <Button size="sm" variant="ghost"
                  onClick={() => run(() => api.patch(`/api/failure-types/${t.id}`, { is_active: true }))}>
                  Reactivate
                </Button>
              )}
              <Button
                size="sm"
                variant="danger-outline"
                onClick={() => {
                  if (window.confirm(`Delete "${t.name}"? If it's used it will be deactivated instead.`))
                    run(() => api.delete(`/api/failure-types/${t.id}`));
                }}
              >
                Delete
              </Button>
            </span>
          </div>
        ))}
        {types.length === 0 && <p className="muted">No failure types yet — add one above.</p>}
      </div>
    </Modal>
  );
}

/* ================================================================
   DATA — import + exports + danger, trace below
   ================================================================ */

function DataSection() {
  const today = new Date();
  const [month, setMonth] = useState(
    `${today.getFullYear()}-${String(today.getMonth() + 1).padStart(2, "0")}`,
  );

  const range = () => {
    const [y, m] = month.split("-").map(Number);
    const last = new Date(y, m, 0).getDate();
    return { from: `${month}-01`, to: `${month}-${String(last).padStart(2, "0")}` };
  };
  const exportKpi = () => {
    const { from, to } = range();
    const p = new URLSearchParams({ group_by: "project", date_from: from, date_to: to });
    api.download(`/api/export/kpi.xlsx?${p}`, `kpi-${month}.xlsx`);
  };
  const exportInterventions = () => {
    const { from, to } = range();
    const p = new URLSearchParams({ date_from: from, date_to: to });
    api.download(`/api/export/interventions.xlsx?${p}`, `interventions-${month}.xlsx`);
  };

  return (
    <>
      <DataStatus />

      <div className="data-layout">
        <Import />
        <div className="stack" style={{ gap: "var(--space-3)" }}>
          <Card padding="sm" title="Export" subtitle="Excel extracts for the month you pick">
            <div className="stack-sm">
              <TextInput type="month" label="Month" value={month} onChange={(e) => setMonth(e.target.value)} />
              <div className="row">
                <Button icon="download" onClick={exportKpi}>KPI report</Button>
                <Button icon="download" onClick={exportInterventions}>Interventions</Button>
              </div>
            </div>
          </Card>
          <DangerZone />
        </div>
      </div>

      <Files />
    </>
  );
}

/** One-glance answer to "is anything broken" — backup LED + last operation.
 *  No actions here; Import/Export/Trace are right below it. */
function DataStatus() {
  const [backup, setBackup] = useState<BackupFile | null>(null);
  const [lastOp, setLastOp] = useState<DataOperation | null>(null);

  useEffect(() => {
    api.get<BackupFile[]>("/api/data/backups").then((b) => setBackup(b[0] ?? null)).catch(() => {});
    api.get<DataOperation[]>("/api/data/operations?limit=1").then((o) => setLastOp(o[0] ?? null)).catch(() => {});
  }, []);

  const stale = !backup || Date.now() - new Date(backup.created_at).getTime() > 26 * 3600 * 1000;

  return (
    <div className="data-status">
      <span className={"led " + (stale ? "bad" : "ok")} />
      <span className="strong" style={{ fontSize: 12.5 }}>
        {stale ? "Backup overdue" : "Backup ok"}
      </span>
      {backup && <span className="muted">last {formatLocal(backup.created_at)}</span>}
      {lastOp && (
        <span className="muted">
          · last operation: {lastOp.action} · {lastOp.category} · {formatLocal(lastOp.created_at)}
        </span>
      )}
    </div>
  );
}
