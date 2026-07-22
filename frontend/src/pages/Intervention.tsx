import { useEffect, useMemo, useState } from "react";
import { api } from "../api";
import Chronometer from "../components/Chronometer";
import PartsEditor, { type PartDraft, toDrafts } from "../components/PartsEditor";
import { useAuth } from "../auth";
import type { Equipment, Intervention, InterventionKind, Line, Project } from "../types";
import {
  Button,
  Card,
  Field,
  FormStep,
  Modal,
  PageHeader,
  Pill,
  Segmented,
  Select,
  TextInput,
  Textarea,
} from "../ui";
import { formatDuration, formatLocalTime } from "../util";

/**
 * "Record an intervention" flow, in the specified order:
 *   1. Line (type-to-filter)  2. Equipment (filtered dropdown)
 *   3. Stop time (AM/PM picker, date = today automatically)
 *   4. Start Repair (server persists a work segment, chronometer starts)
 *   5. Hand over (pause for the next technician) OR Finish (confirmation dialog)
 * On mount we ask the server for MY active segment and resume it — the
 * chronometer survives logout, closed browser, or a dead phone.
 */

const KIND_OPTIONS = [
  { value: "corrective" as const, label: "🔧 Corrective (breakdown)" },
  { value: "preventive" as const, label: "🗓️ Preventive (planned)" },
];

/** Today as yyyy-mm-dd in LOCAL time (toISOString would shift the day in +TZ). */
function localDateStr(d = new Date()): string {
  const p = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}`;
}

export default function InterventionPage() {
  const { user } = useAuth();
  const [inProgress, setInProgress] = useState<Intervention | null>(null);
  const [loaded, setLoaded] = useState(false);

  // Catalogue data
  const [lines, setLines] = useState<Line[]>([]);
  const [projects, setProjects] = useState<Project[]>([]);
  const [equipment, setEquipment] = useState<Equipment[]>([]);
  const [failureTypes, setFailureTypes] = useState<string[]>([]);

  // Form state — cascade: project → line → equipment
  const [projectId, setProjectId] = useState<number | "">("");
  const [lineId, setLineId] = useState<number | "">("");
  const [equipmentId, setEquipmentId] = useState<number | "">("");
  const [stopDate, setStopDate] = useState(localDateStr());
  const [stopHour, setStopHour] = useState(12);
  const [stopMinute, setStopMinute] = useState(0);
  const [stopAmPm, setStopAmPm] = useState<"AM" | "PM">("AM");
  const [problem, setProblem] = useState("");
  const [action, setAction] = useState("");
  const [failureType, setFailureType] = useState("Other");
  const [kind, setKind] = useState<InterventionKind>("corrective");
  const [parts, setParts] = useState<PartDraft[]>([]);

  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [confirmFinish, setConfirmFinish] = useState(false);

  const hydrateFrom = (iv: Intervention) => {
    setProblem(iv.problem_description);
    setAction(iv.action_taken);
    setFailureType(iv.failure_type);
    setKind(iv.kind);
    setParts(toDrafts(iv.parts));
  };

  useEffect(() => {
    // Resume-on-load: server state drives the chronometer.
    api.get<Intervention | null>("/api/interventions/me/active").then((iv) => {
      setInProgress(iv);
      if (iv) hydrateFrom(iv);
      setLoaded(true);
    });
    api.get<Line[]>("/api/catalogue/lines").then(setLines);
    api.get<Project[]>("/api/catalogue/projects").then(setProjects);
    api.get<string[]>("/api/interventions/failure-types").then((ft) => {
      setFailureTypes(ft);
      if (ft.length) setFailureType(ft.includes("Other") ? "Other" : ft[0]);
    });
    // Default the stop-time picker to the current local time.
    const now = new Date();
    const h24 = now.getHours();
    setStopAmPm(h24 >= 12 ? "PM" : "AM");
    setStopHour(h24 % 12 === 0 ? 12 : h24 % 12);
    setStopMinute(now.getMinutes());
  }, []);

  // Load equipment whenever the chosen line changes.
  useEffect(() => {
    if (!lineId) {
      setEquipment([]);
      setEquipmentId("");
      return;
    }
    api.get<Equipment[]>(`/api/catalogue/equipment?line_id=${lineId}`).then((eq) => {
      setEquipment(eq);
      setEquipmentId("");
    });
  }, [lineId]);

  // Lines available for the chosen project.
  const projectLines = useMemo(
    () => (projectId ? lines.filter((l) => l.project_id === projectId) : []),
    [lines, projectId],
  );

  /** The stop moment as a Date, from the picked day + time.
   *
   * The day defaults to today so the common case stays one-tap, but it is a
   * real date picker: a breakdown from Friday night can be started on Monday
   * (we never assume entry day = breakdown day). When the picked day IS today
   * and the time lands in the future, it must have been last night — the
   * night-shift case (it's 00:30 now, machine stopped at 23:30) — so we roll
   * back one day instead of letting the server reject a future stop time. */
  const stopMoment = (): Date => {
    const [y, mo, da] = stopDate.split("-").map(Number);
    const d = new Date(y, mo - 1, da);
    let h = stopHour % 12;
    if (stopAmPm === "PM") h += 12;
    d.setHours(h, stopMinute, 0, 0);
    const pickedToday = new Date().toDateString() === d.toDateString();
    if (pickedToday && d.getTime() > Date.now()) d.setDate(d.getDate() - 1); // crossed midnight
    return d;
  };

  const stopTimeIso = (): string => stopMoment().toISOString();

  const resetForm = () => {
    setInProgress(null);
    setConfirmFinish(false);
    setProblem("");
    setAction("");
    setKind("corrective");
    setParts([]);
    setStopDate(localDateStr());
    setProjectId("");
    setLineId("");
    setEquipmentId("");
  };

  const startRepair = async () => {
    if (!equipmentId) {
      setError("Select a line and an equipment first");
      return;
    }
    setBusy(true);
    setError("");
    try {
      const iv = await api.post<Intervention>("/api/interventions/start", {
        equipment_id: equipmentId,
        stop_time: stopTimeIso(),
        problem_description: problem,
        failure_type: failureType,
        kind,
      });
      setInProgress(iv);
      hydrateFrom(iv);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to start");
    } finally {
      setBusy(false);
    }
  };

  const handOver = async () => {
    if (!inProgress) return;
    setBusy(true);
    setError("");
    try {
      // Save any edits first (problem/parts) so the next technician sees them.
      await api.patch(`/api/interventions/${inProgress.id}`, {
        problem_description: problem,
        action_taken: action,
        failure_type: failureType,
        kind,
        parts,
      });
      await api.post(`/api/interventions/${inProgress.id}/handover`, {});
      resetForm();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to hand over");
    } finally {
      setBusy(false);
    }
  };

  const finishRepair = async () => {
    if (!inProgress) return;
    setBusy(true);
    setError("");
    try {
      await api.post<Intervention>(`/api/interventions/${inProgress.id}/finish`, {
        problem_description: problem,
        action_taken: action,
        failure_type: failureType,
        kind,
        parts,
      });
      resetForm();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to finish");
    } finally {
      setBusy(false);
    }
  };

  /** Shared "what happened" fields — identical in the live and new flows. */
  const detailFields = (
    <div className="form-grid">
      <Field label="Type of intervention">
        <div>
          <Segmented size="lg" value={kind} options={KIND_OPTIONS} onChange={setKind} ariaLabel="Type of intervention" />
        </div>
      </Field>
      <Select
        label="Failure category — for KPI grouping"
        value={failureType}
        onChange={(e) => setFailureType(e.target.value)}
      >
        {failureTypes.map((ft) => (
          <option key={ft}>{ft}</option>
        ))}
      </Select>
      <Textarea label="Problem description — cause" value={problem} onChange={(e) => setProblem(e.target.value)} />
      <Textarea label="Action taken" value={action} onChange={(e) => setAction(e.target.value)} />
      <Field label="Spare parts used">
        <PartsEditor parts={parts} onChange={setParts} />
      </Field>
    </div>
  );

  if (!loaded) return <p className="muted">Loading…</p>;

  // ---------- In-progress view: chronometer + hand over / finish ----------
  if (inProgress) {
    // Chronometer tracks MY current open segment (the one I'm working now),
    // not the whole intervention — so a takeover starts a fresh visible timer.
    const mySegment = inProgress.segments.find((s) => s.ended_at === null && s.technician_id === user?.id);
    const timerStart = mySegment?.started_at ?? inProgress.start_time!;
    const isTakeover = inProgress.technician_id !== user?.id;
    const priorSegments = inProgress.segments.filter((s) => s.ended_at !== null);

    return (
      <div className="entry-layout">
        <div className="entry-form">
          <PageHeader
            title={`Repair in progress${isTakeover ? " (taken over)" : ""}`}
            subtitle={`${inProgress.equipment_name} — ${inProgress.line_name} (${inProgress.project_name})`}
            badge={<Pill tone="warning">running</Pill>}
          />

          <Card>
            <div className="stack">
              <p className="muted" style={{ textAlign: "center" }}>
                Machine stopped at {formatLocalTime(inProgress.stop_time)} · Opened by {inProgress.technician_name}
              </p>
              <Chronometer startTime={timerStart} />

              {priorSegments.length > 0 && (
                <div className="stack-sm">
                  <h2>Work already done on this intervention</h2>
                  <div className="card flush pad-sm">
                    <div className="detail-list">
                      {priorSegments.map((s) => (
                        <div className="detail-row" key={s.id}>
                          <span className="detail-key">{s.technician_name}</span>
                          <span className="detail-val">
                            {formatDuration(s.seconds)}{" "}
                            <span className="muted">
                              ({formatLocalTime(s.started_at)} → {formatLocalTime(s.ended_at)})
                            </span>
                          </span>
                        </div>
                      ))}
                      {inProgress.pause_seconds > 0 && (
                        <div className="detail-row">
                          <span className="detail-key">Pause between technicians</span>
                          <span className="detail-val">{formatDuration(inProgress.pause_seconds)}</span>
                        </div>
                      )}
                    </div>
                  </div>
                </div>
              )}

              {detailFields}

              {error && <div className="error">{error}</div>}

              <div className="row">
                <Button icon="pause" onClick={handOver} disabled={busy} block>
                  Hand over
                </Button>
                <Button variant="primary" onClick={() => setConfirmFinish(true)} disabled={busy} block>
                  Finish
                </Button>
              </div>
              <p className="note">
                Hand over pauses the repair so another technician can take it over when your shift ends.
              </p>
            </div>
          </Card>
        </div>

        {confirmFinish && (
          <Modal
            maxWidth={380}
            title="Are you sure you want to finish?"
            subtitle="End time will be recorded now and the intervention closed."
            onClose={() => setConfirmFinish(false)}
          >
            <div className="modal-actions">
              <Button variant="primary" block onClick={finishRepair} disabled={busy}>
                Confirm
              </Button>
              <Button block onClick={() => setConfirmFinish(false)}>
                Cancel
              </Button>
            </div>
          </Modal>
        )}
      </div>
    );
  }

  // ---------- New-intervention form ----------
  const resolvedStopLabel = (() => {
    const m = stopMoment();
    const isToday = m.toDateString() === new Date().toDateString();
    if (isToday) return `Today at ${formatLocalTime(m.toISOString())} — change the date if the breakdown was on another day.`;
    const wasRolledBack = stopDate === localDateStr();
    return wasRolledBack
      ? `⏱ Yesterday at ${formatLocalTime(m.toISOString())} (${m.toLocaleDateString()}) — that time hasn't happened yet today, so it's taken as last night.`
      : `${m.toLocaleDateString()} at ${formatLocalTime(m.toISOString())}`;
  })();

  return (
    <div className="entry-layout">
      <div className="entry-form">
        <PageHeader
          title="New intervention"
          subtitle="Pick the machine and when it stopped, then start the chronometer."
        />

        <Card>
          <div className="form-steps">
            <FormStep index={1} title="Which machine">
              <div className="form-grid">
                <Select
                  label="Project"
                  value={projectId}
                  onChange={(e) => {
                    setProjectId(e.target.value ? Number(e.target.value) : "");
                    setLineId("");
                    setEquipmentId("");
                  }}
                >
                  <option value="">Select a project…</option>
                  {projects.map((p) => (
                    <option key={p.id} value={p.id}>{p.name}</option>
                  ))}
                </Select>

                <Select
                  label="Line"
                  value={lineId}
                  disabled={!projectId}
                  onChange={(e) => setLineId(e.target.value ? Number(e.target.value) : "")}
                >
                  <option value="">{projectId ? "Select a line…" : "Select a project first"}</option>
                  {projectLines.map((l) => (
                    <option key={l.id} value={l.id}>{l.name}</option>
                  ))}
                </Select>

                <Select
                  label="Equipment"
                  value={equipmentId}
                  disabled={!lineId}
                  onChange={(e) => setEquipmentId(e.target.value ? Number(e.target.value) : "")}
                >
                  <option value="">{lineId ? "Select equipment…" : "Select a line first"}</option>
                  {equipment.map((eq) => (
                    <option key={eq.id} value={eq.id}>{eq.name}</option>
                  ))}
                </Select>
              </div>
            </FormStep>

            <FormStep index={2} title="When the machine broke down" hint={resolvedStopLabel}>
              <div className="stop-time-row">
                <TextInput
                  type="date"
                  label="Day"
                  value={stopDate}
                  max={localDateStr()}
                  onChange={(e) => setStopDate(e.target.value || localDateStr())}
                />
                <Select label="Hour" value={stopHour} onChange={(e) => setStopHour(Number(e.target.value))}>
                  {Array.from({ length: 12 }, (_, i) => i + 1).map((h) => (
                    <option key={h} value={h}>{h}</option>
                  ))}
                </Select>
                <Select label="Minute" value={stopMinute} onChange={(e) => setStopMinute(Number(e.target.value))}>
                  {Array.from({ length: 60 }, (_, i) => i).map((m) => (
                    <option key={m} value={m}>{String(m).padStart(2, "0")}</option>
                  ))}
                </Select>
                <Select label="AM/PM" value={stopAmPm} onChange={(e) => setStopAmPm(e.target.value as "AM" | "PM")}>
                  <option>AM</option>
                  <option>PM</option>
                </Select>
              </div>
            </FormStep>

            <FormStep index={3} title="What happened" hint="The cause can be completed during the repair.">
              <div className="form-grid">
                <Field label="Type of intervention">
                  <div>
                    <Segmented
                      size="lg"
                      value={kind}
                      options={KIND_OPTIONS}
                      onChange={setKind}
                      ariaLabel="Type of intervention"
                    />
                  </div>
                </Field>
                <Select
                  label="Failure category — for KPI grouping"
                  value={failureType}
                  onChange={(e) => setFailureType(e.target.value)}
                >
                  {failureTypes.map((ft) => (
                    <option key={ft}>{ft}</option>
                  ))}
                </Select>
                <Textarea
                  label="Problem description — cause"
                  value={problem}
                  onChange={(e) => setProblem(e.target.value)}
                />
              </div>
            </FormStep>
          </div>

          {error && <div className="error" style={{ marginTop: "var(--space-6)" }}>{error}</div>}

          <div className="stack-sm" style={{ marginTop: "var(--space-6)" }}>
            <Button variant="primary" icon="play" block onClick={startRepair} disabled={busy || !equipmentId}>
              Start Repair
            </Button>
            <p className="muted" style={{ textAlign: "center" }}>
              Pressing Start Repair saves the start time on the server and starts the chronometer.
            </p>
          </div>
        </Card>
      </div>
    </div>
  );
}
