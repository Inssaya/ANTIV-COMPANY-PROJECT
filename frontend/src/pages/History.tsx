// Built by Yassine Sinif - AI & Data Engineer Intern - Aptiv, Tangier
// Development period: 1 July 2026 - 21 August 2026

import { useEffect, useMemo, useState, type ReactNode } from "react";
import { api } from "../api";
import { useAuth } from "../auth";
import { readDraft, useDraftAutosave } from "../cache";
import CascadeFilter, { EMPTY_SCOPE, type Scope } from "../components/CascadeFilter";
import PartsEditor, { type PartDraft, toDrafts } from "../components/PartsEditor";
import ManualEntry from "./ManualEntry";
import type { AuditEntry, Intervention, InterventionKind, User } from "../types";
import {
  Button,
  Card,
  DataTable,
  Drawer,
  EmptyState,
  FilterBar,
  Icon,
  Modal,
  Pill,
  Segmented,
  Select,
  TextInput,
  Textarea,
  type Column,
} from "../ui";
import { useI18n } from "../i18n";
import { formatDuration, formatLocal } from "../util";

type SortKey = "date" | "repair" | "downtime";

const KIND_OPTIONS = [
  { value: "corrective" as const, label: "Corrective" },
  { value: "preventive" as const, label: "Preventive" },
];

/** The filter set, kept across page changes so a narrowed log stays narrowed. */
interface FilterDraft {
  scope: Scope;
  technicianId: string;
  dateFrom: string;
  dateTo: string;
}
const FILTERS_DRAFT = "log:filters";

/**
 * Intervention list. Technicians see their own history; admins see all
 * technicians' interventions with a technician filter/column. Both can
 * correct entries (audited).
 */
export default function History() {
  const { user } = useAuth();
  const { t } = useI18n();
  const isAdmin = user?.role === "admin";

  const [items, setItems] = useState<Intervention[]>([]);
  const [technicians, setTechnicians] = useState<User[]>([]);
  const [error, setError] = useState("");

  // Filters. Narrowing the log, opening an intervention, then coming back used
  // to dump you at "all interventions, no dates" — so the filter set is kept
  // alongside the rows it selects.
  const [restoredFilters] = useState(() => readDraft<FilterDraft>(FILTERS_DRAFT));
  const [scope, setScope] = useState<Scope>(restoredFilters?.scope ?? EMPTY_SCOPE);
  const [technicianId, setTechnicianId] = useState(restoredFilters?.technicianId ?? "");
  const [dateFrom, setDateFrom] = useState(restoredFilters?.dateFrom ?? "");
  const [dateTo, setDateTo] = useState(restoredFilters?.dateTo ?? "");

  useDraftAutosave(
    FILTERS_DRAFT,
    { scope, technicianId, dateFrom, dateTo },
    Boolean(scope.projectId || scope.lineId || scope.equipmentId || technicianId || dateFrom || dateTo),
  );

  const [sortKey, setSortKey] = useState<SortKey>("date");
  const [sortAsc, setSortAsc] = useState(false);

  const [manualOpen, setManualOpen] = useState(false);
  const [editing, setEditing] = useState<Intervention | null>(null);
  const [viewing, setViewing] = useState<Intervention | null>(null);
  const [deleting, setDeleting] = useState<Intervention | null>(null);

  // Pagination: fetch PAGE_SIZE rows at a time and append with "Load more", so a
  // month with thousands of rows never blocks the first paint. Loaded rows stay
  // in state (in-session cache) and are also mirrored to sessionStorage, so
  // returning to this page — or a reload — shows instantly without refetching.
  const PAGE_SIZE = 30;
  const [offset, setOffset] = useState(0);
  const [hasMore, setHasMore] = useState(false);
  const [loading, setLoading] = useState(false);

  const filterParams = () => {
    const params = new URLSearchParams();
    if (scope.projectId) params.set("project_id", scope.projectId);
    if (scope.lineId) params.set("line_id", scope.lineId);
    if (scope.equipmentId) params.set("equipment_id", scope.equipmentId);
    if (technicianId) params.set("technician_id", technicianId);
    if (dateFrom) params.set("date_from", dateFrom);
    if (dateTo) params.set("date_to", dateTo);
    return params;
  };
  const cacheKey = () => `history:${filterParams().toString()}`;

  const fetchPage = (nextOffset: number, replace: boolean) => {
    const params = filterParams();
    params.set("limit", String(PAGE_SIZE));
    params.set("offset", String(nextOffset));
    setLoading(true);
    api
      .get<Intervention[]>(`/api/interventions?${params}`)
      .then((rows) => {
        setItems((prev) => (replace ? rows : [...prev, ...rows]));
        // Cache the first page only (keeps sessionStorage small but gives an
        // instant paint on return; deeper pages refetch on demand).
        if (replace) {
          try {
            sessionStorage.setItem(cacheKey(), JSON.stringify(rows));
          } catch { /* quota / private mode — caching is best-effort */ }
        }
        setHasMore(rows.length === PAGE_SIZE);
        setOffset(nextOffset + rows.length);
        setError("");
      })
      .catch((e) => setError(e.message))
      .finally(() => setLoading(false));
  };

  const load = () => {
    // Instant paint from cache (if any), then refresh the first page in the
    // background so the list is both fast and up to date.
    try {
      const cached = sessionStorage.getItem(cacheKey());
      if (cached) {
        const rows = JSON.parse(cached) as Intervention[];
        setItems(rows);
        setHasMore(rows.length === PAGE_SIZE);
        setOffset(rows.length);
      } else {
        setItems([]);
      }
    } catch { setItems([]); }
    fetchPage(0, true);
  };

  const deleteIntervention = async (iv: Intervention) => {
    try {
      await api.delete(`/api/interventions/${iv.id}`);
      setDeleting(null);
      // Drop it locally and invalidate the cache so it doesn't reappear.
      setItems((prev) => prev.filter((x) => x.id !== iv.id));
      try { sessionStorage.removeItem(cacheKey()); } catch { /* best-effort */ }
    } catch (e) {
      setError(e instanceof Error ? e.message : "Delete failed");
    }
  };

  // eslint-disable-next-line react-hooks/exhaustive-deps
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

  const onSort = (key: string) => {
    if (sortKey === key) setSortAsc(!sortAsc);
    else {
      setSortKey(key as SortKey);
      setSortAsc(false);
    }
  };

  const columns: Column<Intervention>[] = [
    {
      key: "date",
      header: t("log.stopTime"),
      align: "right",
      sortable: true,
      render: (iv) => formatLocal(iv.stop_time),
    },
    ...(isAdmin
      ? [{ key: "technician", header: t("common.technician"), render: (iv: Intervention) => iv.technician_name }]
      : []),
    { key: "cw", header: "CW", align: "right", render: (iv) => iv.cw },
    { key: "project", header: t("common.project"), render: (iv) => iv.project_name },
    { key: "line", header: t("common.line"), render: (iv) => iv.line_name },
    {
      key: "equipment",
      header: t("common.equipment"),
      render: (iv) => (
        <span className="badge-cluster">
          {iv.equipment_name}
          {iv.parts.length > 0 && (
            <Pill tone="neutral" title={iv.parts.map((p) => `${p.part_name} ×${p.quantity}`).join(", ")}>
              {iv.parts.length} part{iv.parts.length > 1 ? "s" : ""}
            </Pill>
          )}
        </span>
      ),
    },
    {
      key: "kind",
      header: t("common.type"),
      render: (iv) => (
        <Pill
          tone={iv.kind === "corrective" ? "brand" : "info"}
          title={iv.kind === "corrective" ? "Breakdown — counts as a failure" : "Planned maintenance — not a failure"}
        >
          {iv.kind === "corrective" ? t("log.corrective") : t("log.preventive")}
        </Pill>
      ),
    },
    { key: "failure", header: t("common.failure"), render: (iv) => iv.failure_type },
    {
      key: "repair",
      header: t("log.repairTime"),
      align: "right",
      sortable: true,
      render: (iv) => (
        <>
          <span className="badge-cluster">
            {formatDuration(iv.repair_time_seconds)}
            {iv.segments.length > 1 && (
              <Pill
                tone="neutral"
                title={iv.segments.map((s) => `${s.technician_name}: ${formatDuration(s.seconds)}`).join("\n")}
              >
                ×{iv.segments.length} tech
              </Pill>
            )}
          </span>
          {iv.pause_seconds > 0 && <div className="cell-sub">pause {formatDuration(iv.pause_seconds)}</div>}
        </>
      ),
    },
    {
      key: "downtime",
      header: t("board.downtime"),
      align: "right",
      sortable: true,
      render: (iv) => formatDuration(iv.downtime_seconds),
    },
    {
      key: "status",
      header: t("common.status"),
      render: (iv) => (
        <Pill tone={iv.status === "finished" ? "success" : "warning"}>{iv.status === "finished" ? "finished" : "in progress"}</Pill>
      ),
    },
    {
      key: "actions",
      header: "",
      align: "right",
      render: (iv) => (
        <div className="row-actions">
          <Button size="sm" onClick={() => setViewing(iv)}>{t("log.open")}</Button>
          <Button size="sm" onClick={() => setEditing(iv)}>{t("log.correct")}</Button>
          {isAdmin && (
            <Button
              size="sm"
              variant="danger-outline"
              title="Delete this intervention permanently"
              onClick={() => setDeleting(iv)}
            >
              Delete
            </Button>
          )}
        </div>
      ),
    },
  ];

  return (
    <>
      {/* No toolbar — the count chip and the page action live inside the
          console strip, so the table starts as high as possible. */}
      <FilterBar
        trailing={
          isAdmin && (
            <Button variant="primary" icon="plus" onClick={() => setManualOpen(true)}>
              {t("log.manualEntry")}
            </Button>
          )
        }
        groups={[
          {
            controls: <CascadeFilter value={scope} onChange={setScope} includeInactiveEquipment />,
          },
          {
            controls: (
              <>
                {isAdmin && (
                  <Select label={t("common.technician")} value={technicianId} onChange={(e) => setTechnicianId(e.target.value)}>
                    <option value="">{t("common.all")}</option>
                    {technicians.map((t) => (
                      <option key={t.id} value={t.id}>
                        {t.full_name}{t.matricule ? ` (${t.matricule})` : ""}
                      </option>
                    ))}
                  </Select>
                )}
                <TextInput type="date" label={t("common.from")} value={dateFrom} onChange={(e) => setDateFrom(e.target.value)} />
                <TextInput type="date" label={t("common.to")} value={dateTo} onChange={(e) => setDateTo(e.target.value)} />
              </>
            ),
          },
        ]}
      />

      {error && <div className="error">{error}</div>}

      <Card>
        <DataTable
          columns={columns}
          rows={sorted}
          rowKey={(iv) => iv.id}
          sort={{ key: sortKey, asc: sortAsc }}
          onSort={onSort}
          stickyHeader
          empty={
            <EmptyState
              icon={<Icon name="list" size={30} />}
              title={t("log.noMatch")}
              hint={t("log.noMatchHint")}
            />
          }
        />

        {/* Incremental loading: never render thousands of rows at once. */}
        {hasMore && (
          <div className="row" style={{ justifyContent: "center", marginTop: "var(--space-4)" }}>
            <Button onClick={() => fetchPage(offset, false)} disabled={loading}>
              {loading ? t("common.loading") : t("log.loadMore", { n: PAGE_SIZE })}
            </Button>
          </div>
        )}
        {!hasMore && sorted.length > PAGE_SIZE && (
          <p className="muted" style={{ textAlign: "center", marginTop: "var(--space-4)" }}>
            {t("log.allLoaded", { n: sorted.length })}
          </p>
        )}
      </Card>

      {viewing && (
        <DetailModal
          intervention={viewing}
          isAdmin={isAdmin}
          onClose={() => setViewing(null)}
          onCorrect={() => { setEditing(viewing); setViewing(null); }}
          onDelete={() => { setDeleting(viewing); setViewing(null); }}
        />
      )}

      {deleting && (
        <Modal
          maxWidth={440}
          title={`Delete intervention #${deleting.id}?`}
          subtitle={`${deleting.equipment_name} · ${formatLocal(deleting.stop_time)}`}
          onClose={() => setDeleting(null)}
        >
          <p>
            This permanently removes the intervention, its work segments, parts and audit trail.
            KPIs and failure history will change. <strong className="strong">This cannot be undone.</strong>
          </p>
          {error && <div className="error">{error}</div>}
          <div className="modal-actions">
            <Button variant="danger" block onClick={() => deleteIntervention(deleting)}>
              Delete permanently
            </Button>
            <Button block onClick={() => setDeleting(null)}>Cancel</Button>
          </div>
        </Modal>
      )}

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

      {/* Manual entry lives here as a drawer, not a separate nav page: recording a
          past intervention and reviewing the list are one task. Saving refreshes
          the list behind it, so the new row appears without leaving the screen. */}
      <Drawer
        open={manualOpen}
        title="Manual entry"
        subtitle="Record a completed intervention by hand"
        onClose={() => setManualOpen(false)}
      >
        <ManualEntry embedded onSaved={load} />
      </Drawer>
    </>
  );
}

/** One label/value line in the read-only detail view. */
function Row({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="detail-row">
      <span className="detail-key">{label}</span>
      <span className="detail-val">{children}</span>
    </div>
  );
}

/**
 * Read-only "Open" view of an intervention: everything recorded about it in one
 * place, with the audit trail. Correct / Delete are launched from here.
 */
function DetailModal({
  intervention: iv,
  isAdmin,
  onClose,
  onCorrect,
  onDelete,
}: {
  intervention: Intervention;
  isAdmin: boolean;
  onClose: () => void;
  onCorrect: () => void;
  onDelete: () => void;
}) {
  const [audit, setAudit] = useState<AuditEntry[]>([]);
  useEffect(() => {
    api.get<AuditEntry[]>(`/api/interventions/${iv.id}/audit`).then(setAudit).catch(() => setAudit([]));
  }, [iv.id]);

  return (
    <Modal
      maxWidth={560}
      title={`Intervention #${iv.id}`}
      subtitle={`${iv.project_name} · ${iv.line_name} · ${iv.equipment_name}`}
      onClose={onClose}
    >
      <div className="row">
        <Pill tone={iv.kind === "corrective" ? "brand" : "info"}>
          {iv.kind === "corrective" ? "Corrective" : "Preventive"}
        </Pill>
        <Pill tone={iv.status === "finished" ? "success" : "warning"}>{iv.status === "finished" ? "finished" : "in progress"}</Pill>
        <Pill tone="neutral">{iv.failure_type}</Pill>
        <Pill tone="neutral">CW {iv.cw}</Pill>
      </div>

      <div className="card flush pad-sm">
        <div className="detail-list">
          <Row label="Machine stopped">{formatLocal(iv.stop_time)}</Row>
          <Row label="Repair started">{formatLocal(iv.start_time)}</Row>
          <Row label="Repair ended">{formatLocal(iv.end_time)}</Row>
          <Row label="Downtime (stopped → running)">{formatDuration(iv.downtime_seconds)}</Row>
          <Row label="Repair time (hands-on)">{formatDuration(iv.repair_time_seconds)}</Row>
          {iv.pause_seconds > 0 && <Row label="Pause (hand-over gap)">{formatDuration(iv.pause_seconds)}</Row>}
          <Row label="Opened by">{iv.technician_name}</Row>
          <Row label="Counts as a failure?">
            {iv.kind === "corrective" ? "Yes — used for MTBF & risk" : "No — planned work"}
          </Row>
        </div>
      </div>

      {iv.segments.length > 0 && (
        <div className="stack-sm">
          <h3>Who worked on it</h3>
          <div className="card flush pad-sm">
            <div className="detail-list">
              {iv.segments.map((s) => (
                <Row key={s.id} label={s.technician_name}>
                  {formatLocal(s.started_at)} → {s.ended_at ? formatLocal(s.ended_at) : "still working"} ·{" "}
                  <strong className="strong">{formatDuration(s.seconds)}</strong>
                </Row>
              ))}
            </div>
          </div>
        </div>
      )}

      {iv.parts.length > 0 && (
        <div className="stack-sm">
          <h3>Spare parts used</h3>
          <div className="card flush pad-sm">
            <div className="detail-list">
              {iv.parts.map((p) => (
                <Row key={p.id} label={p.part_name}>×{p.quantity}</Row>
              ))}
            </div>
          </div>
        </div>
      )}

      <div className="stack-sm">
        <h3>Problem &amp; action</h3>
        <p className="note">
          <strong>Cause:</strong> {iv.problem_description || "—"}
          <br />
          <strong>Action taken:</strong> {iv.action_taken || "—"}
        </p>
      </div>

      {audit.length > 0 && (
        <div className="stack-sm">
          <h3>Corrections history</h3>
          <div style={{ maxHeight: 120, overflowY: "auto" }}>
            {audit.map((a) => (
              <p key={a.id} className="muted" style={{ padding: "var(--space-1) 0" }}>
                {formatLocal(a.changed_at)} — <strong>{a.field_changed}</strong>: “{a.old_value ?? "—"}” → “{a.new_value ?? "—"}”
              </p>
            ))}
          </div>
        </div>
      )}

      <div className="modal-actions">
        <Button variant="primary" block onClick={onCorrect}>Correct this entry</Button>
        {isAdmin && <Button variant="danger-outline" onClick={onDelete}>Delete</Button>}
      </div>
    </Modal>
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
  const [kind, setKind] = useState<InterventionKind>(intervention.kind);
  const [parts, setParts] = useState<PartDraft[]>(toDrafts(intervention.parts));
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
        kind,
        parts,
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
    <Modal
      maxWidth={480}
      title={`Correct intervention #${intervention.id}`}
      subtitle="Every change is recorded in the audit trail."
      onClose={onClose}
    >
      <div className="form-grid form-row-2">
        <TextInput type="datetime-local" label="Stop time" value={stop} onChange={(e) => setStop(e.target.value)} />
        <TextInput type="datetime-local" label="Start repair" value={start} onChange={(e) => setStart(e.target.value)} />
        <TextInput type="datetime-local" label="End repair" value={end} onChange={(e) => setEnd(e.target.value)} />
      </div>

      <div className="field">
        <span className="field-label">Type of intervention</span>
        <div>
          <Segmented value={kind} options={KIND_OPTIONS} onChange={setKind} ariaLabel="Type of intervention" />
        </div>
      </div>

      <Select label="Failure category — for KPI grouping" value={failureType} onChange={(e) => setFailureType(e.target.value)}>
        {failureTypes.map((ft) => (
          <option key={ft}>{ft}</option>
        ))}
      </Select>
      <Textarea label="Problem description — cause" value={problem} onChange={(e) => setProblem(e.target.value)} />
      <Textarea label="Action taken" value={action} onChange={(e) => setAction(e.target.value)} />

      <div className="field">
        <span className="field-label">Spare parts used</span>
        <PartsEditor parts={parts} onChange={setParts} />
      </div>

      {intervention.segments.length > 0 && (
        <div className="stack-sm">
          <h3>Technicians on this intervention</h3>
          <div className="note">
            {intervention.segments.map((s) => (
              <div key={s.id}>
                {s.technician_name}: {formatDuration(s.seconds)}
              </div>
            ))}
            {intervention.pause_seconds > 0 && <div>Pause (handover gap): {formatDuration(intervention.pause_seconds)}</div>}
          </div>
        </div>
      )}

      {error && <div className="error">{error}</div>}
      <div className="modal-actions">
        <Button variant="primary" block onClick={save} disabled={busy}>{busy ? "Saving…" : "Save"}</Button>
        <Button block onClick={onClose}>Cancel</Button>
      </div>

      {audit.length > 0 && (
        <div className="stack-sm">
          <h3>Previous corrections</h3>
          <div style={{ maxHeight: 140, overflowY: "auto" }}>
            {audit.map((a) => (
              <p key={a.id} className="muted" style={{ padding: "var(--space-1) 0" }}>
                {formatLocal(a.changed_at)} — <strong>{a.field_changed}</strong>: “{a.old_value ?? "—"}” → “{a.new_value ?? "—"}”
              </p>
            ))}
          </div>
        </div>
      )}
    </Modal>
  );
}
