import { useState } from "react";
import { api, getToken } from "../../api";
import Modal from "../../components/Modal";

interface Report {
  created: number;
  skipped_duplicates: number;
  errors: string[];
}

interface WorkbookReport {
  equipment: Report;
  interventions: Report;
}

interface WipeReport {
  interventions: number;
  equipment: number;
  lines: number;
  projects: number;
  targets: number;
  users: number;
  failure_types: number;
}

/** Bulk-import (Excel workbook or CSV) + test-data reset, with a clear reference
 *  of exactly which sheets/columns the importer reads. */
export default function Import() {
  const [file, setFile] = useState<File | null>(null);
  const [report, setReport] = useState<WorkbookReport | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const [showHelp, setShowHelp] = useState(false);
  const [confirmWipe, setConfirmWipe] = useState(false);
  const [wipeReport, setWipeReport] = useState<WipeReport | null>(null);
  const [wipeError, setWipeError] = useState("");
  const [wiping, setWiping] = useState(false);

  const upload = async () => {
    if (!file) return;
    setBusy(true);
    setError("");
    setReport(null);
    try {
      const isXlsx = file.name.toLowerCase().endsWith(".xlsx");
      const body = new FormData();
      body.append("file", file);
      const res = await fetch(isXlsx ? "/api/import/workbook" : "/api/import/equipment", {
        method: "POST",
        headers: { Authorization: `Bearer ${getToken() ?? ""}` },
        body,
      });
      const data = await res.json();
      if (!res.ok) throw new Error(typeof data.detail === "string" ? data.detail : "Import failed");
      setReport(isXlsx ? data : { equipment: data, interventions: { created: 0, skipped_duplicates: 0, errors: [] } });
    } catch (e) {
      setError(e instanceof Error ? e.message : "Import failed");
    } finally {
      setBusy(false);
    }
  };

  const wipe = async () => {
    setWiping(true);
    setWipeError("");
    try {
      const r = await api.post<WipeReport>("/api/import/wipe-data", {});
      setWipeReport(r);
      setConfirmWipe(false);
      setReport(null);
    } catch (e) {
      setWipeError(e instanceof Error ? e.message : "Delete failed");
    } finally {
      setWiping(false);
    }
  };

  return (
    <div style={{ maxWidth: 760, margin: "0 auto" }}>
      <div className="card">
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
          <h3 style={{ margin: 0 }}>Import your Excel file</h3>
          <button className="secondary" onClick={() => setShowHelp(true)}>❔ How to use</button>
        </div>
        <p className="muted">
          Upload your maintenance Excel workbook (.xlsx) — just as you keep it. Press Import and you're done.
        </p>
        <ul style={{ margin: "0 0 12px", paddingLeft: 20, lineHeight: 1.8 }}>
          <li>Reads two sheets automatically: <strong>EQUIPEMENTS</strong> (machines) and <strong>GLOBAL</strong> (history).</li>
          <li>Duplicates are skipped — importing the same file twice is safe.</li>
          <li>Technicians are created automatically from their matricule.</li>
        </ul>
        <input
          type="file"
          accept=".csv,.xlsx,text/csv,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
          onChange={(e) => setFile(e.target.files?.[0] ?? null)}
        />
        {error && <div className="error">{error}</div>}
        <button style={{ marginTop: 12 }} onClick={upload} disabled={!file || busy}>
          {busy ? "Importing…" : "Import"}
        </button>
      </div>

      {report && (
        <div className="card">
          <h3>Import report</h3>
          <ReportSection title="Equipment (EQUIPEMENTS sheet)" r={report.equipment} />
          <ReportSection title="Interventions (GLOBAL sheet)" r={report.interventions} />
        </div>
      )}

      {showHelp && <HowToUse onClose={() => setShowHelp(false)} />}

      <div className="card" style={{ borderColor: "var(--danger)" }}>
        <h3 style={{ color: "var(--danger)" }}>Danger zone</h3>
        <p className="muted">
          Full reset — deletes <strong>everything</strong>: interventions, equipment, lines, projects, KPI
          targets, <strong>all failure types</strong>, and <strong>every user account except your own</strong>{" "}
          (you can't delete the account you're signed in with). Cannot be undone.
        </p>
        {wipeError && <div className="error">{wipeError}</div>}
        {wipeReport && (
          <p>
            <span className="badge ok">
              Deleted: {wipeReport.interventions} interventions, {wipeReport.equipment} equipment,{" "}
              {wipeReport.projects} projects, {wipeReport.targets} targets, {wipeReport.users} users,{" "}
              {wipeReport.failure_types} failure types
            </span>
          </p>
        )}
        <button className="danger" onClick={() => setConfirmWipe(true)}>🗑 Delete all data</button>
      </div>

      {confirmWipe && (
        <Modal maxWidth={360}>
          <h3>Delete ALL data?</h3>
          <p className="muted">
            Every intervention, equipment, line, project, KPI target, failure type and user account (except
            yours) will be permanently deleted. This cannot be undone.
          </p>
          <div style={{ display: "flex", gap: 8 }}>
            <button className="danger" onClick={wipe} disabled={wiping} style={{ flex: 1 }}>
              {wiping ? "Deleting…" : "Yes, delete everything"}
            </button>
            <button className="secondary" onClick={() => setConfirmWipe(false)} style={{ flex: 1 }}>
              Cancel
            </button>
          </div>
        </Modal>
      )}
    </div>
  );
}

function HowToUse({ onClose }: { onClose: () => void }) {
  return (
    <Modal maxWidth={560}>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
        <h3 style={{ margin: 0 }}>How to import your Excel</h3>
        <button className="icon-btn" style={{ fontSize: 18 }} onClick={onClose} aria-label="Close">✕</button>
      </div>

      <ol style={{ paddingLeft: 20, lineHeight: 1.7, marginTop: 12 }}>
        <li><strong>Pick your file.</strong> Your normal maintenance Excel workbook (.xlsx). No need to clean, rename or split it.</li>
        <li><strong>Press Import.</strong> That's it — the app reads what it needs and tells you what it loaded.</li>
      </ol>

      <h4 style={{ marginTop: 8 }}>What the app reads</h4>
      <p className="muted" style={{ marginTop: 0 }}>
        Only two sheets, found by their column titles. Everything else in the file is left alone.
      </p>
      <ul style={{ paddingLeft: 20, lineHeight: 1.7, marginTop: 0 }}>
        <li>📋 <strong>EQUIPEMENTS</strong> → your machines (and their shift hours).</li>
        <li>🛠 <strong>GLOBAL</strong> → the full list of interventions (the history behind every KPI).</li>
      </ul>

      <h4>What happens for you, automatically</h4>
      <ul style={{ paddingLeft: 20, lineHeight: 1.7, marginTop: 0 }}>
        <li>✅ <strong>No double entries.</strong> The same intervention is never imported twice — re-uploading the same file is safe.</li>
        <li>✅ <strong>Technicians recognized by matricule.</strong> New ones get an account created automatically (you can rename them and set a password later in Users).</li>
        <li>✅ <strong>Messy rows are handled.</strong> A row missing a date or an end time is skipped and listed for you — it never blocks the rest.</li>
        <li>✅ <strong>Extra columns are ignored.</strong> Columns the app doesn't use (spare parts, quantity, ID…) are simply skipped.</li>
      </ul>

      <h4>You don't import KPIs</h4>
      <p className="muted" style={{ marginTop: 0 }}>
        The "KPI" and "DT per project" summary sheets don't need importing — the app calculates all KPIs,
        charts and trends itself from the history. Import the raw data once, and the Dashboard does the math.
      </p>

      <div style={{ display: "flex", justifyContent: "flex-end", marginTop: 8 }}>
        <button onClick={onClose}>Got it</button>
      </div>
    </Modal>
  );
}

function ReportSection({ title, r }: { title: string; r: Report }) {
  return (
    <div style={{ marginBottom: 12 }}>
      <h4 style={{ margin: "0 0 6px" }}>{title}</h4>
      <p style={{ margin: 0 }}>
        <span className="badge ok">{r.created} created</span>{" "}
        <span className="badge progress">{r.skipped_duplicates} duplicates skipped</span>{" "}
        <span className="badge bad">{r.errors.length} notes</span>
      </p>
      {r.errors.length > 0 && (
        <ul style={{ margin: "6px 0 0", maxHeight: 180, overflowY: "auto" }}>
          {r.errors.map((e, i) => (
            <li key={i} className={e.startsWith("ℹ") ? "muted" : "error"}>{e}</li>
          ))}
        </ul>
      )}
    </div>
  );
}
