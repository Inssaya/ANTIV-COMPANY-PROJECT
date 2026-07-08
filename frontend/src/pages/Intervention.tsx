import { useEffect, useMemo, useState } from "react";
import { api } from "../api";
import Chronometer from "../components/Chronometer";
import Modal from "../components/Modal";
import type { Equipment, Intervention, Line, Project } from "../types";
import { formatLocalTime } from "../util";

/**
 * "Record an intervention" flow, in the specified order:
 *   1. Line (type-to-filter)  2. Equipment (filtered dropdown)
 *   3. Stop time (AM/PM picker, date = today automatically)
 *   4. Start Repair (server persists start_time, chronometer starts)
 *   5. Finish (confirmation dialog)
 * On mount we ask the server for an in_progress intervention and resume it —
 * the chronometer survives logout, closed browser, or a dead phone.
 */
export default function InterventionPage() {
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
  const [stopHour, setStopHour] = useState(12);
  const [stopMinute, setStopMinute] = useState(0);
  const [stopAmPm, setStopAmPm] = useState<"AM" | "PM">("AM");
  const [problem, setProblem] = useState("");
  const [action, setAction] = useState("");
  const [failureType, setFailureType] = useState("Other");

  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [confirmFinish, setConfirmFinish] = useState(false);

  useEffect(() => {
    // Resume-on-load: server state drives the chronometer.
    api.get<Intervention | null>("/api/interventions/me/in-progress").then((iv) => {
      setInProgress(iv);
      if (iv) {
        setProblem(iv.problem_description);
        setAction(iv.action_taken);
        setFailureType(iv.failure_type);
      }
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

  const stopTimeIso = (): string => {
    // Date is always today — the technician never types a date.
    const d = new Date();
    let h = stopHour % 12;
    if (stopAmPm === "PM") h += 12;
    d.setHours(h, stopMinute, 0, 0);
    return d.toISOString();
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
      });
      setInProgress(iv);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to start");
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
      });
      // Reset the form for the next intervention.
      setInProgress(null);
      setConfirmFinish(false);
      setProblem("");
      setAction("");
      setProjectId("");
      setLineId("");
      setEquipmentId("");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to finish");
    } finally {
      setBusy(false);
    }
  };

  if (!loaded) return <p className="muted">Loading…</p>;

  // ---------- In-progress view: chronometer + finish ----------
  if (inProgress) {
    return (
      <div style={{ maxWidth: 560, margin: "0 auto" }}>
        <div className="card">
          <h2>Repair in progress</h2>
          <p>
            <strong>{inProgress.equipment_name}</strong> — {inProgress.line_name} ({inProgress.project_name})
            <br />
            <span className="muted">
              Machine stopped at {formatLocalTime(inProgress.stop_time)} · Repair started at{" "}
              {formatLocalTime(inProgress.start_time)}
            </span>
          </p>
          <Chronometer startTime={inProgress.start_time!} />

          <label>Type (failure category — for KPI grouping)</label>
          <select value={failureType} onChange={(e) => setFailureType(e.target.value)}>
            {failureTypes.map((ft) => (
              <option key={ft}>{ft}</option>
            ))}
          </select>
          <label>Problem description — cause (free text)</label>
          <textarea rows={2} value={problem} onChange={(e) => setProblem(e.target.value)} />
          <label>Action taken (free text)</label>
          <textarea rows={2} value={action} onChange={(e) => setAction(e.target.value)} />

          {error && <div className="error">{error}</div>}
          <button className="danger" style={{ marginTop: 14, width: "100%" }} onClick={() => setConfirmFinish(true)}>
            Finish
          </button>
        </div>

        {confirmFinish && (
          <Modal maxWidth={340}>
            <h3>Are you sure you want to finish?</h3>
            <p className="muted">End time will be recorded now and the intervention closed.</p>
            <div style={{ display: "flex", gap: 8 }}>
              <button onClick={finishRepair} disabled={busy} style={{ flex: 1 }}>
                Confirm
              </button>
              <button className="secondary" onClick={() => setConfirmFinish(false)} style={{ flex: 1 }}>
                Cancel
              </button>
            </div>
          </Modal>
        )}
      </div>
    );
  }

  // ---------- New-intervention form ----------
  return (
    <div style={{ maxWidth: 560, margin: "0 auto" }}>
      <div className="card">
        <h2>New intervention</h2>

        <label><span className="step">1</span>Project</label>
        <select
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
        </select>

        <label><span className="step">2</span>Line</label>
        <select
          value={lineId}
          disabled={!projectId}
          onChange={(e) => setLineId(e.target.value ? Number(e.target.value) : "")}
        >
          <option value="">{projectId ? "Select a line…" : "Select a project first"}</option>
          {projectLines.map((l) => (
            <option key={l.id} value={l.id}>{l.name}</option>
          ))}
        </select>

        <label><span className="step">3</span>Equipment</label>
        <select
          value={equipmentId}
          disabled={!lineId}
          onChange={(e) => setEquipmentId(e.target.value ? Number(e.target.value) : "")}
        >
          <option value="">{lineId ? "Select equipment…" : "Select a line first"}</option>
          {equipment.map((eq) => (
            <option key={eq.id} value={eq.id}>
              {eq.name}
            </option>
          ))}
        </select>

        <label><span className="step">4</span>Stop time (when the machine broke down — date is today automatically)</label>
        <div style={{ display: "flex", gap: 8 }}>
          <select value={stopHour} onChange={(e) => setStopHour(Number(e.target.value))}>
            {Array.from({ length: 12 }, (_, i) => i + 1).map((h) => (
              <option key={h} value={h}>
                {h}
              </option>
            ))}
          </select>
          <select value={stopMinute} onChange={(e) => setStopMinute(Number(e.target.value))}>
            {Array.from({ length: 60 }, (_, i) => i).map((m) => (
              <option key={m} value={m}>
                {String(m).padStart(2, "0")}
              </option>
            ))}
          </select>
          <select value={stopAmPm} onChange={(e) => setStopAmPm(e.target.value as "AM" | "PM")}>
            <option>AM</option>
            <option>PM</option>
          </select>
        </div>

        <label>Type (failure category — for KPI grouping)</label>
        <select value={failureType} onChange={(e) => setFailureType(e.target.value)}>
          {failureTypes.map((ft) => (
            <option key={ft}>{ft}</option>
          ))}
        </select>

        <label>Problem description — cause (free text, can be completed during the repair)</label>
        <textarea rows={2} value={problem} onChange={(e) => setProblem(e.target.value)} />

        {error && <div className="error">{error}</div>}
        <button style={{ marginTop: 14, width: "100%" }} onClick={startRepair} disabled={busy || !equipmentId}>
          Start Repair ▶
        </button>
        <p className="muted" style={{ textAlign: "center" }}>
          Pressing Start Repair saves the start time on the server and starts the chronometer.
        </p>
      </div>
    </div>
  );
}
