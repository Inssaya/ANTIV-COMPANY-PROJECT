// Built by Yassine Sinif - AI & Data Engineer Intern - Aptiv, Tangier
// Development period: 1 July 2026 - 21 August 2026

import { useEffect, useMemo, useRef, useState } from "react";
import { api } from "../api";
import { readDraft, useCached, useDraftAutosave } from "../cache";
import PartsEditor, { type PartDraft } from "../components/PartsEditor";
import type { Equipment, InterventionKind, Line, Project, TechnicianOption } from "../types";
import {
  Button,
  Card,
  Field,
  FormStep,
  PageHeader,
  Pill,
  Segmented,
  Select,
  TextInput,
  Textarea,
} from "../ui";
import { formatDuration } from "../util";

/**
 * Manual / bulk entry of a COMPLETED intervention — no live chronometer.
 * The operator types everything: machine, date, times, the technician(s) who
 * worked and their windows, the cause and the parts. Each technician becomes a
 * work segment on the server, so repair time (Σ segments), pause time (gaps)
 * and per-technician time are derived just like a live hand-over.
 *
 * The form keeps the machine + date after saving, so several interventions for
 * the same machine/day can be entered back-to-back.
 */

interface SegmentDraft {
  technician_id: number | "";
  date: string; // yyyy-mm-dd; "" = same day as the breakdown
  start: string; // HH:MM
  end: string; // HH:MM
}

const KIND_OPTIONS = [
  { value: "corrective" as const, label: "Corrective (breakdown)" },
  { value: "preventive" as const, label: "Preventive (planned)" },
];

function todayStr(): string {
  const d = new Date();
  const p = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}`;
}

function nowTime(): string {
  const d = new Date();
  const p = (n: number) => String(n).padStart(2, "0");
  return `${p(d.getHours())}:${p(d.getMinutes())}`;
}

/** Combine a yyyy-mm-dd date and an HH:MM time into a Date (local). */
function combine(date: string, time: string): Date {
  const [y, m, d] = date.split("-").map(Number);
  const [hh, mm] = time.split(":").map(Number);
  return new Date(y, m - 1, d, hh, mm, 0, 0);
}

/** The whole form, mirrored so leaving the page doesn't discard it. */
interface ManualDraft {
  projectId: number | "";
  lineId: number | "";
  equipmentId: number | "";
  date: string;
  stopTime: string;
  segments: SegmentDraft[];
  kind: InterventionKind;
  failureType: string;
  problem: string;
  action: string;
  parts: PartDraft[];
}

export default function ManualEntry({
  embedded = false,
  onSaved,
}: {
  /** Rendered inside the Interventions drawer: no PageHeader, single column. */
  embedded?: boolean;
  /** Called after a successful save so the host (the history list) can refresh. */
  onSaved?: () => void;
} = {}) {
  // The drawer copy and the standalone page are two different half-finished
  // entries, so they keep two different drafts.
  const draftKey = embedded ? "manual-entry:drawer" : "manual-entry";
  const [restored] = useState(() => readDraft<ManualDraft>(draftKey));

  // Reference lists, cached across page changes — no more empty dropdowns while
  // the server re-answers questions whose answers barely ever change.
  const [projects] = useCached<Project[]>("/api/catalogue/projects", []);
  const [lines] = useCached<Line[]>("/api/catalogue/lines", []);
  const [technicians] = useCached<TechnicianOption[]>("/api/interventions/technicians", []);
  const [failureTypes] = useCached<string[]>("/api/interventions/failure-types", []);

  const [projectId, setProjectId] = useState<number | "">(restored?.projectId ?? "");
  const [lineId, setLineId] = useState<number | "">(restored?.lineId ?? "");
  const [equipmentId, setEquipmentId] = useState<number | "">(restored?.equipmentId ?? "");

  const [date, setDate] = useState(restored?.date ?? todayStr());
  const [stopTime, setStopTime] = useState(restored?.stopTime ?? nowTime());
  const [segments, setSegments] = useState<SegmentDraft[]>(
    restored?.segments ?? [{ technician_id: "", date: "", start: nowTime(), end: nowTime() }],
  );
  const [kind, setKind] = useState<InterventionKind>(restored?.kind ?? "corrective");
  const [failureType, setFailureType] = useState(restored?.failureType ?? "Other");
  const [problem, setProblem] = useState(restored?.problem ?? "");
  const [action, setAction] = useState(restored?.action ?? "");
  const [parts, setParts] = useState<PartDraft[]>(restored?.parts ?? []);

  const [error, setError] = useState("");
  const [ok, setOk] = useState("");
  const [busy, setBusy] = useState(false);

  const [equipment] = useCached<Equipment[]>(
    lineId ? `/api/catalogue/equipment?line_id=${lineId}` : null,
    [],
  );

  // Keep the category on a real option without overwriting a restored one — see
  // the same guard on the live-repair page.
  useEffect(() => {
    if (!failureTypes.length) return;
    setFailureType((cur) =>
      failureTypes.includes(cur) ? cur : failureTypes.includes("Other") ? "Other" : failureTypes[0],
    );
  }, [failureTypes]);

  // Only a real line change clears the machine; on mount the line may have come
  // from the draft, together with the machine that belongs to it.
  const knownLine = useRef(lineId);
  useEffect(() => {
    if (knownLine.current === lineId) return;
    knownLine.current = lineId;
    setEquipmentId("");
  }, [lineId]);

  useDraftAutosave(
    draftKey,
    { projectId, lineId, equipmentId, date, stopTime, segments, kind, failureType, problem, action, parts },
    Boolean(equipmentId || problem.trim() || action.trim() || parts.length || segments.some((s) => s.technician_id)),
  );

  const projectLines = useMemo(
    () => (projectId ? lines.filter((l) => l.project_id === projectId) : []),
    [lines, projectId],
  );

  const setSeg = (i: number, patch: Partial<SegmentDraft>) =>
    setSegments((segs) => segs.map((s, idx) => (idx === i ? { ...s, ...patch } : s)));
  const addSeg = () => setSegments((segs) => [...segs, { technician_id: "", date: "", start: segs[segs.length - 1]?.end || stopTime, end: nowTime() }]);
  const removeSeg = (i: number) => setSegments((segs) => (segs.length > 1 ? segs.filter((_, idx) => idx !== i) : segs));

  /** A technician window as concrete Dates. Each row can carry its own DATE
   * (multi-day repairs, next-shift takeovers); rows without one follow the
   * breakdown date, where a start before the stop time means it crossed
   * midnight. An end before its start always rolls to the next day. */
  const resolveSpan = (s: SegmentDraft, stopDt: Date) => {
    const segDate = s.date || date;
    let st = combine(segDate, s.start);
    if (!s.date && st < stopDt) st = new Date(st.getTime() + 86400000);
    let en = combine(segDate, s.end);
    if (en < st) en = new Date(en.getTime() + 86400000);
    return { st, en };
  };

  // Live preview: downtime = last end − stop, repair = Σ segments, pause = gaps.
  const preview = useMemo(() => {
    const valid = segments.filter((s) => s.technician_id && s.start && s.end);
    if (!valid.length) return null;
    const stopDt = combine(date, stopTime);
    const spans = valid.map((s) => resolveSpan(s, stopDt)).sort((a, b) => a.st.getTime() - b.st.getTime());
    const firstStart = spans[0].st;
    const lastEnd = spans[spans.length - 1].en;
    const repair = spans.reduce((sum, s) => sum + (s.en.getTime() - s.st.getTime()), 0) / 1000;
    let pause = 0;
    for (let i = 1; i < spans.length; i++) {
      const gap = (spans[i].st.getTime() - spans[i - 1].en.getTime()) / 1000;
      if (gap > 0) pause += gap;
    }
    const downtime = (lastEnd.getTime() - stopDt.getTime()) / 1000;
    return { downtime, repair, pause, firstStart, lastEnd };
  }, [segments, date, stopTime]);

  const reset = (keepMachine: boolean) => {
    setStopTime(nowTime());
    setSegments([{ technician_id: "", date: "", start: nowTime(), end: nowTime() }]);
    setProblem(""); setAction(""); setParts([]);
    if (!keepMachine) { setProjectId(""); setLineId(""); setEquipmentId(""); }
  };

  const submit = async () => {
    setError(""); setOk("");
    if (!equipmentId) { setError("Select a machine (project → line → equipment)"); return; }
    const filled = segments.filter((s) => s.technician_id && s.start && s.end);
    if (!filled.length) { setError("Add at least one technician with a start and end time"); return; }

    const stopDt = combine(date, stopTime);
    const techPayload = filled.map((s) => {
      const { st, en } = resolveSpan(s, stopDt);
      return { technician_id: Number(s.technician_id), started_at: st.toISOString(), ended_at: en.toISOString() };
    });

    setBusy(true);
    try {
      const iv = await api.post<{ id: number }>("/api/interventions/manual", {
        equipment_id: equipmentId,
        stop_time: stopDt.toISOString(),
        technicians: techPayload,
        problem_description: problem,
        action_taken: action,
        failure_type: failureType,
        kind,
        parts,
      });
      setOk(`Saved intervention #${iv.id}. Add another for the same machine, or change the machine.`);
      reset(true);
      onSaved?.();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to save");
    } finally {
      setBusy(false);
    }
  };

  const techLabel = (t: TechnicianOption) => `${t.full_name}${t.matricule ? ` (${t.matricule})` : ""}`;

  return (
    <div className={embedded ? "entry-layout is-embedded" : "entry-layout"}>
      <div className="entry-form">
        {!embedded && (
          <PageHeader subtitle="Record a completed intervention by hand — the machine, date, times, who worked and the parts used." />
        )}

        <Card>
          <div className="form-steps">
            <FormStep index={1} title="Which machine">
              <div className="form-grid">
                <Select
                  label="Project"
                  value={projectId}
                  onChange={(e) => { setProjectId(e.target.value ? Number(e.target.value) : ""); setLineId(""); setEquipmentId(""); }}
                >
                  <option value="">Select a project…</option>
                  {projects.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
                </Select>

                <Select
                  label="Line"
                  value={lineId}
                  disabled={!projectId}
                  onChange={(e) => setLineId(e.target.value ? Number(e.target.value) : "")}
                >
                  <option value="">{projectId ? "Select a line…" : "Select a project first"}</option>
                  {projectLines.map((l) => <option key={l.id} value={l.id}>{l.name}</option>)}
                </Select>

                <Select
                  label="Equipment"
                  value={equipmentId}
                  disabled={!lineId}
                  onChange={(e) => setEquipmentId(e.target.value ? Number(e.target.value) : "")}
                >
                  <option value="">{lineId ? "Select equipment…" : "Select a line first"}</option>
                  {equipment.map((eq) => <option key={eq.id} value={eq.id}>{eq.name}</option>)}
                </Select>
              </div>
            </FormStep>

            <FormStep index={2} title="When it broke down">
              <div className="form-grid form-row-2">
                <TextInput type="date" label="Date" value={date} onChange={(e) => setDate(e.target.value)} />
                <TextInput type="time" label="Machine stopped at" value={stopTime} onChange={(e) => setStopTime(e.target.value)} />
              </div>
            </FormStep>

            <FormStep
              index={3}
              title="Who worked on it (and when)"
              hint={
                <>
                  Add a second technician when a repair was handed over across a shift change — the gap between them
                  is counted as <strong>pause</strong>, never as repair time. Each technician has their own day, so a
                  repair can span several days (e.g. stopped Friday, finished Monday).
                </>
              }
            >
              <div className="stack-sm">
                {segments.map((s, i) => (
                  <div className="segment-row" key={i}>
                    <Select
                      label="Technician"
                      value={s.technician_id}
                      onChange={(e) => setSeg(i, { technician_id: e.target.value ? Number(e.target.value) : "" })}
                    >
                      <option value="">Technician…</option>
                      {technicians.map((t) => <option key={t.id} value={t.id}>{techLabel(t)}</option>)}
                    </Select>
                    <TextInput
                      type="date"
                      label="Date"
                      title="Day this technician worked (defaults to the breakdown day)"
                      value={s.date || date}
                      onChange={(e) => setSeg(i, { date: e.target.value === date ? "" : e.target.value })}
                    />
                    <TextInput
                      type="time"
                      label="From"
                      title="Started repair"
                      value={s.start}
                      onChange={(e) => setSeg(i, { start: e.target.value })}
                    />
                    <span className="segment-arrow" aria-hidden>→</span>
                    <TextInput
                      type="time"
                      label="To"
                      title="Finished repair"
                      value={s.end}
                      onChange={(e) => setSeg(i, { end: e.target.value })}
                    />
                    {segments.length > 1 ? (
                      <Button
                        variant="ghost"
                        icon="close"
                        iconOnly
                        aria-label={`Remove technician ${i + 1}`}
                        title="Remove"
                        onClick={() => removeSeg(i)}
                      />
                    ) : (
                      <span />
                    )}
                  </div>
                ))}
                <div>
                  <Button icon="plus" onClick={addSeg}>Add another technician</Button>
                </div>
              </div>
            </FormStep>

            <FormStep
              index={4}
              title="Type of intervention"
              hint={
                kind === "corrective"
                  ? "An unplanned breakdown — counts as a failure and feeds the risk prediction."
                  : "Scheduled maintenance — not a failure, excluded from the risk prediction."
              }
            >
              <div>
                <Segmented
                  size="lg"
                  value={kind}
                  options={KIND_OPTIONS}
                  onChange={setKind}
                  ariaLabel="Type of intervention"
                />
              </div>
            </FormStep>

            <FormStep index={5} title="What happened">
              <div className="form-grid">
                <Select label="Failure category — for KPI grouping" value={failureType} onChange={(e) => setFailureType(e.target.value)}>
                  {failureTypes.map((ft) => <option key={ft}>{ft}</option>)}
                </Select>
                <Textarea label="Problem description — cause" value={problem} onChange={(e) => setProblem(e.target.value)} />
                <Textarea label="Action taken" value={action} onChange={(e) => setAction(e.target.value)} />
                <Field label="Spare parts used" hint="Not stock — just what was consumed.">
                  <PartsEditor parts={parts} onChange={setParts} />
                </Field>
              </div>
            </FormStep>
          </div>

          {error && <div className="error" style={{ marginTop: "var(--space-6)" }}>{error}</div>}
          {ok && (
            <p className="note" style={{ marginTop: "var(--space-6)" }}>
              <Pill tone="success">Saved</Pill> {ok}
            </p>
          )}

          <div className="row" style={{ marginTop: "var(--space-6)" }}>
            <Button variant="primary" onClick={submit} disabled={busy || !equipmentId}>
              Save intervention
            </Button>
            <Button onClick={() => { reset(false); setOk(""); setError(""); }} disabled={busy}>
              Clear
            </Button>
          </div>
        </Card>
      </div>

      {/* Right rail: the live derivation of what will be recorded, so the
          numbers the server computes are never a surprise. */}
      <aside className="entry-rail">
        <Card title="This will record" padding="sm">
          {preview ? (
            <div className="detail-list">
              <div className="detail-row">
                <span className="detail-key">Downtime</span>
                <span className="detail-val">{formatDuration(preview.downtime)}</span>
              </div>
              <div className="detail-row">
                <span className="detail-key">Repair</span>
                <span className="detail-val">{formatDuration(preview.repair)}</span>
              </div>
              {preview.pause > 0 && (
                <div className="detail-row">
                  <span className="detail-key">Pause</span>
                  <span className="detail-val">{formatDuration(preview.pause)}</span>
                </div>
              )}
              <div className="detail-row">
                <span className="detail-key">Counts as</span>
                <span className="detail-val">
                  <Pill tone={kind === "corrective" ? "brand" : "info"}>
                    {kind === "corrective" ? "1 failure" : "0 failures"}
                  </Pill>
                </span>
              </div>
            </div>
          ) : (
            <p className="muted">Pick a technician and their start/end times to see the derived durations.</p>
          )}
        </Card>
      </aside>
    </div>
  );
}
