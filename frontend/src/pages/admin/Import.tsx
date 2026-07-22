import { useState } from "react";
import { api, getToken } from "../../api";
import { Button, Card, Modal, Pill } from "../../ui";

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
    <div className="narrow-column">
      <Card
        title="Import your Excel file"
        subtitle="Upload your maintenance workbook (.xlsx) — just as you keep it"
        actions={<Button icon="help" onClick={() => setShowHelp(true)}>How to use</Button>}
      >
        <ul className="bullet-list" style={{ marginBottom: "var(--space-4)" }}>
          <li>Reads two sheets automatically: <strong className="strong">EQUIPEMENTS</strong> (machines) and <strong className="strong">GLOBAL</strong> (history).</li>
          <li>Duplicates are skipped — importing the same file twice is safe.</li>
          <li>Technicians are created automatically from their matricule.</li>
        </ul>
        <input
          type="file"
          aria-label="Workbook file"
          accept=".csv,.xlsx,text/csv,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
          onChange={(e) => setFile(e.target.files?.[0] ?? null)}
        />
        {error && <div className="error" style={{ marginTop: "var(--space-4)" }}>{error}</div>}
        <div className="row" style={{ marginTop: "var(--space-4)" }}>
          <Button variant="primary" icon="download" onClick={upload} disabled={!file || busy}>
            {busy ? "Importing…" : "Import"}
          </Button>
        </div>
      </Card>

      {report && (
        <Card title="Import report">
          <div className="stack">
            <ReportSection title="Equipment (EQUIPEMENTS sheet)" r={report.equipment} />
            <ReportSection title="Interventions (GLOBAL sheet)" r={report.interventions} />
          </div>
        </Card>
      )}

      {showHelp && <HowToUse onClose={() => setShowHelp(false)} />}

      <Card
        title={<span style={{ color: "var(--danger-600)" }}>Danger zone</span>}
        subtitle="Full reset — cannot be undone"
      >
        <p className="note" style={{ marginBottom: "var(--space-4)" }}>
          Deletes <strong>everything</strong>: interventions, equipment, lines, projects, KPI targets,{" "}
          <strong>all failure types</strong>, and <strong>every user account except your own</strong> (you
          can't delete the account you're signed in with).
        </p>
        {wipeError && <div className="error">{wipeError}</div>}
        {wipeReport && (
          <p style={{ marginBottom: "var(--space-4)" }}>
            <Pill tone="success">
              Deleted: {wipeReport.interventions} interventions, {wipeReport.equipment} equipment,{" "}
              {wipeReport.projects} projects, {wipeReport.targets} targets, {wipeReport.users} users,{" "}
              {wipeReport.failure_types} failure types
            </Pill>
          </p>
        )}
        <Button variant="danger" icon="trash" onClick={() => setConfirmWipe(true)}>
          Delete all data
        </Button>
      </Card>

      {confirmWipe && (
        <Modal maxWidth={400} title="Delete ALL data?" onClose={() => setConfirmWipe(false)}>
          <p className="muted">
            Every intervention, equipment, line, project, KPI target, failure type and user account (except
            yours) will be permanently deleted. This cannot be undone.
          </p>
          <div className="modal-actions">
            <Button variant="danger" block onClick={wipe} disabled={wiping}>
              {wiping ? "Deleting…" : "Yes, delete everything"}
            </Button>
            <Button block onClick={() => setConfirmWipe(false)}>
              Cancel
            </Button>
          </div>
        </Modal>
      )}
    </div>
  );
}

function HowToUse({ onClose }: { onClose: () => void }) {
  return (
    <Modal maxWidth={560} title="How to import your Excel" onClose={onClose}>
      <ol className="bullet-list">
        <li><strong className="strong">Pick your file.</strong> Your normal maintenance Excel workbook (.xlsx). No need to clean, rename or split it.</li>
        <li><strong className="strong">Press Import.</strong> That's it — the app reads what it needs and tells you what it loaded.</li>
      </ol>

      <div className="stack-sm">
        <h3>What the app reads</h3>
        <p className="muted">Only two sheets, found by their column titles. Everything else in the file is left alone.</p>
        <ul className="bullet-list">
          <li>📋 <strong className="strong">EQUIPEMENTS</strong> → your machines (and their shift hours).</li>
          <li>🛠 <strong className="strong">GLOBAL</strong> → the full list of interventions (the history behind every KPI).</li>
        </ul>
      </div>

      <div className="stack-sm">
        <h3>What happens for you, automatically</h3>
        <ul className="bullet-list">
          <li>✅ <strong className="strong">No double entries.</strong> The same intervention is never imported twice — re-uploading the same file is safe.</li>
          <li>✅ <strong className="strong">Technicians recognized by matricule.</strong> New ones get an account created automatically (you can rename them and set a password later in Users).</li>
          <li>✅ <strong className="strong">Messy rows are handled.</strong> A row missing a date or an end time is skipped and listed for you — it never blocks the rest.</li>
          <li>✅ <strong className="strong">Extra columns are ignored.</strong> Columns the app doesn't use (spare parts, quantity, ID…) are simply skipped.</li>
        </ul>
      </div>

      <div className="stack-sm">
        <h3>You don't import KPIs</h3>
        <p className="muted">
          The "KPI" and "DT per project" summary sheets don't need importing — the app calculates all KPIs,
          charts and trends itself from the history. Import the raw data once, and the Dashboard does the math.
        </p>
      </div>

      <div className="row-end">
        <Button variant="primary" onClick={onClose}>Got it</Button>
      </div>
    </Modal>
  );
}

function ReportSection({ title, r }: { title: string; r: Report }) {
  return (
    <div className="stack-sm">
      <h3>{title}</h3>
      <div className="row">
        <Pill tone="success">{r.created} created</Pill>
        <Pill tone="warning">{r.skipped_duplicates} duplicates skipped</Pill>
        <Pill tone="danger">{r.errors.length} notes</Pill>
      </div>
      {r.errors.length > 0 && (
        <ul className="bullet-list" style={{ maxHeight: 180, overflowY: "auto" }}>
          {r.errors.map((e, i) => (
            <li key={i} className={e.startsWith("ℹ") ? "muted" : undefined} style={e.startsWith("ℹ") ? undefined : { color: "var(--danger-600)" }}>
              {e}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
