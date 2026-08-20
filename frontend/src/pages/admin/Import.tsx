// Built by Yassine Sinif - AI & Data Engineer Intern - Aptiv, Tangier
// Development period: 1 July 2026 - 21 August 2026

import { useState } from "react";
import { api, getToken } from "../../api";
import { useI18n } from "../../i18n";
import { Button, Card, Icon, Modal, Pill } from "../../ui";

interface RowProblem {
  sheet: string;
  row: number;
  column: string;
  value: string;
  reason: string;
  fatal: boolean;
}

interface Report {
  sheet: string;
  created: number;
  updated: number;
  skipped_duplicates: number;
  skipped_blank: number;
  rejected: number;
  repaired: number;
  rows_read: number;
  problems: RowProblem[];
  notes: string[];
  errors: string[];
}

interface SheetReport {
  name: string;
  role: "equipment" | "interventions" | "ignored";
  header_row: number;
  columns: Record<string, string>;
  missing: string[];
  ignored_columns: string[];
  data_rows: number;
  reason: string;
}

interface Diagnostics {
  filename: string;
  format: string;
  size_bytes: number;
  encoding: string;
  delimiter: string;
  sheets: SheetReport[];
}

interface WorkbookReport {
  equipment: Report;
  interventions: Report;
  diagnostics: Diagnostics;
  dry_run: boolean;
  ok: boolean;
  message: string;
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

/** The hero flow of Data: pick the file, Check it, Import it, read the report —
 *  all in one panel. The report is the point: when a row is refused the admin
 *  gets the sheet, the row number, the column and the offending value. */
export default function Import() {
  const { t } = useI18n();
  const [file, setFile] = useState<File | null>(null);
  const [report, setReport] = useState<WorkbookReport | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState<"" | "check" | "import">("");
  const [showHelp, setShowHelp] = useState(false);

  const send = async (mode: "check" | "import") => {
    if (!file) return;
    setBusy(mode);
    setError("");
    setReport(null);
    try {
      const body = new FormData();
      body.append("file", file);
      const res = await fetch(mode === "check" ? "/api/import/check" : "/api/import/file", {
        method: "POST",
        headers: { Authorization: `Bearer ${getToken() ?? ""}` },
        body,
      });
      const data = await res.json();
      if (!res.ok) throw new Error(typeof data.detail === "string" ? data.detail : "Import failed");
      setReport(data as WorkbookReport);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Import failed");
    } finally {
      setBusy("");
    }
  };

  return (
    <Card
      title={t("data.importTitle")}
      subtitle={t("data.importSubAny")}
      actions={
        <Button size="sm" icon="help" iconOnly aria-label="How to use" title="How to use" onClick={() => setShowHelp(true)} />
      }
    >
      <label className="drop-zone" htmlFor="workbook-file">
        <Icon name="upload" size={26} />
        <span className="strong">{file ? file.name : t("data.dropzone")}</span>
        <span className="muted" style={{ fontSize: 12 }}>
          {t("data.dropzoneHint")}
        </span>
        <input
          id="workbook-file"
          type="file"
          aria-label="Workbook file"
          accept=".csv,.xlsx,text/csv,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
          onChange={(e) => {
            setFile(e.target.files?.[0] ?? null);
            setReport(null);
            setError("");
          }}
        />
      </label>

      {error && <div className="error">{error}</div>}

      <div className="row">
        <Button variant="primary" icon="download" onClick={() => send("import")} disabled={!file || busy !== ""}>
          {busy === "import" ? t("data.importing") : t("data.import")}
        </Button>
        <Button icon="search" onClick={() => send("check")} disabled={!file || busy !== ""}>
          {busy === "check" ? t("data.checking") : t("data.check")}
        </Button>
        {file && (
          <Button variant="ghost" icon="close" onClick={() => { setFile(null); setReport(null); setError(""); }}>
            {t("data.clear")}
          </Button>
        )}
      </div>

      {report && <ReportPanel report={report} />}

      {showHelp && <HowToUse onClose={() => setShowHelp(false)} />}
    </Card>
  );
}

function ReportPanel({ report }: { report: WorkbookReport }) {
  const { t } = useI18n();
  const d = report.diagnostics;
  const problems = [...report.equipment.problems, ...report.interventions.problems];
  const notes = [...report.equipment.notes, ...report.interventions.notes];

  return (
    <div className="stack" style={{ borderTop: "1px solid var(--line)", paddingTop: "var(--space-4)" }}>
      {report.ok ? (
        <div className="note brand">{report.message}</div>
      ) : (
        <div className="error">{report.message}</div>
      )}
      {report.dry_run && <div className="note">{t("data.dryRunBanner")}</div>}

      <div className="row">
        <Counts label={t("data.machines")} r={report.equipment} />
        <Counts label={t("data.interventions")} r={report.interventions} />
      </div>

      {notes.length > 0 && (
        <ul className="bullet-list">
          {notes.map((n, i) => (
            <li key={i} className="muted">{n}</li>
          ))}
        </ul>
      )}

      <div className="stack-sm">
        <h3>{t("data.whatWasRead")}</h3>
        <p className="muted" style={{ fontSize: 12 }}>
          {d.filename} · {d.format.toUpperCase()}
          {d.encoding && ` · ${d.encoding}`}
          {d.delimiter && ` · “${d.delimiter}”`}
        </p>
        <div className="table-scroll">
          <table className="data-table">
            <thead>
              <tr>
                <th>{t("data.sheet")}</th>
                <th>{t("data.role")}</th>
                <th className="align-right">{t("data.headerRow")}</th>
                <th className="align-right">{t("data.rows")}</th>
                <th>{t("data.columnsFound")}</th>
              </tr>
            </thead>
            <tbody>
              {d.sheets.map((s) => (
                <tr key={s.name}>
                  <td>{s.name}</td>
                  <td>
                    <Pill tone={s.role === "ignored" ? "neutral" : "success"}>
                      {s.role === "equipment"
                        ? t("data.roleEquipment")
                        : s.role === "interventions"
                          ? t("data.roleInterventions")
                          : t("data.roleIgnored")}
                    </Pill>
                  </td>
                  <td className="align-right">{s.header_row || "—"}</td>
                  <td className="align-right">{s.data_rows || "—"}</td>
                  <td className="wrap">
                    {Object.entries(s.columns).map(([logical, found]) => (
                      <span key={logical} className="cell-sub" style={{ marginRight: 10 }}>
                        {logical} ← {found}
                      </span>
                    ))}
                    {s.reason && <div className="cell-sub">{s.reason}</div>}
                    {s.ignored_columns.length > 0 && (
                      <div className="cell-sub">
                        {t("data.ignoredColumns")}: {s.ignored_columns.join(", ")}
                      </div>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      <div className="stack-sm">
        <h3>{t("data.problemReason")}</h3>
        {problems.length === 0 ? (
          <p className="muted">{t("data.noProblems")}</p>
        ) : (
          <div className="table-scroll" style={{ maxHeight: 320, overflowY: "auto" }}>
            <table className="data-table">
              <thead>
                <tr>
                  <th>{t("data.sheet")}</th>
                  <th className="align-right">{t("data.problemRow")}</th>
                  <th>{t("data.problemColumn")}</th>
                  <th>{t("data.problemValue")}</th>
                  <th>{t("data.problemReason")}</th>
                </tr>
              </thead>
              <tbody>
                {problems.map((p, i) => (
                  <tr key={i}>
                    <td>{p.sheet}</td>
                    <td className="align-right">{p.row}</td>
                    <td>{p.column || "—"}</td>
                    <td>{p.value || "—"}</td>
                    <td className="wrap" style={{ color: p.fatal ? "var(--danger)" : undefined }}>
                      {p.reason}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}

function Counts({ label, r }: { label: string; r: Report }) {
  const { t } = useI18n();
  return (
    <span className="badge-cluster">
      <span className="strong">{label}</span>
      <Pill tone="success">{r.created} {t("data.created")}</Pill>
      {r.updated > 0 && <Pill tone="info">{r.updated} {t("data.updated")}</Pill>}
      {r.skipped_duplicates > 0 && <Pill tone="warning">{r.skipped_duplicates} {t("data.duplicates")}</Pill>}
      {r.repaired > 0 && <Pill tone="warning">{r.repaired} {t("data.repaired")}</Pill>}
      {r.rejected > 0 && <Pill tone="danger">{r.rejected} {t("data.rejected")}</Pill>}
    </span>
  );
}

/** A slim red disclosure — reachable, never dominant. Collapsed by default;
 *  the confirmation is a full modal so a mis-click never wipes anything. */
export function DangerZone() {
  const [open, setOpen] = useState(false);
  const [confirmWipe, setConfirmWipe] = useState(false);
  const [wipeReport, setWipeReport] = useState<WipeReport | null>(null);
  const [wipeError, setWipeError] = useState("");
  const [wiping, setWiping] = useState(false);

  const wipe = async () => {
    setWiping(true);
    setWipeError("");
    try {
      const r = await api.post<WipeReport>("/api/import/wipe-data", {});
      setWipeReport(r);
      setConfirmWipe(false);
    } catch (e) {
      setWipeError(e instanceof Error ? e.message : "Delete failed");
    } finally {
      setWiping(false);
    }
  };

  return (
    <div className="danger-collapse">
      <button className="danger-collapse-head" aria-expanded={open} onClick={() => setOpen((o) => !o)}>
        <span className="badge-cluster">
          <Icon name="alert" size={14} /> Danger zone
        </span>
        <Icon name={open ? "chevronUp" : "chevronDown"} size={14} />
      </button>
      {open && (
        <div className="danger-collapse-body stack-sm">
          <p className="muted" style={{ fontSize: 12 }}>
            Full reset — deletes <strong>everything</strong>: interventions, equipment, lines, projects, KPI
            targets, all failure types, and every user account except your own. Cannot be undone.
          </p>
          {wipeError && <div className="error">{wipeError}</div>}
          {wipeReport && (
            <p>
              <Pill tone="success">
                Deleted: {wipeReport.interventions} interventions, {wipeReport.equipment} equipment,{" "}
                {wipeReport.projects} projects, {wipeReport.targets} targets, {wipeReport.users} users,{" "}
                {wipeReport.failure_types} failure types
              </Pill>
            </p>
          )}
          <Button variant="danger-outline" size="sm" icon="trash" onClick={() => setConfirmWipe(true)}>
            Delete all data
          </Button>
        </div>
      )}

      {confirmWipe && (
        <Modal maxWidth={400} title="Delete ALL data?" onClose={wiping ? undefined : () => setConfirmWipe(false)}>
          <p className="muted">
            Every intervention, equipment, line, project, KPI target, failure type and user account (except
            yours) will be permanently deleted. This cannot be undone.
          </p>
          {wiping && (
            <p className="note">
              Deleting all data<span className="dots">…</span>
            </p>
          )}
          <div className="modal-actions">
            <Button variant="danger" block onClick={wipe} disabled={wiping}>
              {wiping ? "Deleting…" : "Yes, delete everything"}
            </Button>
            <Button block onClick={() => setConfirmWipe(false)} disabled={wiping}>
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
    <Modal maxWidth={620} title="How to import your file" onClose={onClose}>
      <ol className="bullet-list">
        <li><strong className="strong">Pick your file.</strong> Your normal maintenance Excel workbook (.xlsx) or a CSV export. No need to clean, rename or split it.</li>
        <li><strong className="strong">Press “Check file”.</strong> Nothing is written — you see which sheet was understood as what, and every row that would be refused.</li>
        <li><strong className="strong">Press Import.</strong> The same run, applied for real.</li>
      </ol>

      <div className="stack-sm">
        <h3>What your file must contain</h3>
        <p className="muted">Two kinds of data. A file can hold one or both, in any sheet, in any column order.</p>
        <ul className="bullet-list">
          <li>
            <strong className="strong">Machine catalogue</strong> — required: <code>PROJECT</code> +{" "}
            <code>Équipement</code>. Optional: <code>Ligne</code> (defaults to the machine name),{" "}
            <code>N.SHIFT</code> (defaults to 3), <code>H.SHIFT</code> (defaults to 7.67).
          </li>
          <li>
            <strong className="strong">Interventions history</strong> — required: <code>Date</code> +{" "}
            <code>Équipement</code> + a <code>Heure fin</code> column. A blank <code>Heure fin</code> cell is fine —
            that row is imported as a still-open repair (waiting for takeover) instead of being rejected, and gets
            closed out automatically if you re-upload the file once the end time is filled in. Optional:{" "}
            <code>PROJECT</code>, <code>CW</code>, <code>Type</code>, <code>Heure l'arrêt</code>,{" "}
            <code>Heure début</code>, <code>Description De Problem</code>, <code>Action</code>,{" "}
            <code>Technicien</code>, <code>Pièces de rechange</code>, <code>QTY</code>.
          </li>
        </ul>
      </div>

      <div className="stack-sm">
        <h3>What is tolerated</h3>
        <ul className="bullet-list">
          <li><strong className="strong">The header doesn't have to be row 1.</strong> Title rows and logos above it are fine — the first 15 rows are scanned.</li>
          <li><strong className="strong">Header spelling is free.</strong> Accents, case and punctuation are ignored: “Heure l'arrêt” = “HEURE D ARRET”.</li>
          <li><strong className="strong">Merged cells.</strong> A project or date written once for a block of rows is carried down.</li>
          <li><strong className="strong">Any date/time spelling.</strong> Real Excel cells, “12/03/2025”, “8:30”, “8h30”, “0830”.</li>
          <li><strong className="strong">CSV from a French Excel.</strong> Semicolons and Windows accents are detected automatically.</li>
          <li><strong className="strong">Unknown columns and blank rows</strong> are ignored, never fatal.</li>
          <li><strong className="strong">No double entries.</strong> Re-uploading the same file is safe.</li>
        </ul>
      </div>

      <div className="stack-sm">
        <h3>When a row is refused</h3>
        <p className="muted">
          It never blocks the rest. The report names the sheet, the row number, the column and the value that
          was found — fix those cells and re-upload the same file; what was already imported is skipped.
        </p>
      </div>

      <div className="stack-sm">
        <h3>You don't import KPIs</h3>
        <p className="muted">
          The “KPI” and “DT per project” summary sheets don't need importing — the app calculates all KPIs,
          charts and trends itself from the history. Import the raw data once, and the Dashboard does the math.
        </p>
      </div>

      <div className="row-end">
        <Button variant="primary" onClick={onClose}>Got it</Button>
      </div>
    </Modal>
  );
}
