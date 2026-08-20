// Built by Yassine Sinif - AI & Data Engineer Intern - Aptiv, Tangier
// Development period: 1 July 2026 - 21 August 2026

import { useCallback, useEffect, useState } from "react";
import { api, getToken } from "../../api";
import type { BackupFile, BackupStorage, DataOperation, EmailStatus } from "../../types";
import {
  Button,
  Card,
  DataTable,
  EmptyState,
  FilterBar,
  Icon,
  Pill,
  Segmented,
  TextInput,
  type Column,
} from "../../ui";
import { formatLocal } from "../../util";

type Tab = "import" | "export" | "backup";

const TAB_OPTIONS = [
  { value: "import" as const, label: "Imports" },
  { value: "export" as const, label: "Exports" },
  { value: "backup" as const, label: "Backups" },
];

/**
 * Files & data trace. We deliberately don't store uploaded/exported files in the
 * app — this is the dated, categorized *record* of every import and export, plus
 * the list of nightly database backups on disk. Keeps the app fast; gives a full
 * audit of who moved what data and when.
 */
export default function Files() {
  const [tab, setTab] = useState<Tab>("import");
  const [ops, setOps] = useState<DataOperation[]>([]);
  const [backups, setBackups] = useState<BackupFile[]>([]);
  const [storage, setStorage] = useState<BackupStorage | null>(null);
  const [backingUp, setBackingUp] = useState(false);
  const [backupNotice, setBackupNotice] = useState("");
  const [mail, setMail] = useState<EmailStatus | null>(null);
  const [mailBusy, setMailBusy] = useState(false);
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");
  const [error, setError] = useState("");

  const loadOps = useCallback(() => {
    const p = new URLSearchParams({ action: tab });
    if (dateFrom) p.set("date_from", dateFrom);
    if (dateTo) p.set("date_to", dateTo);
    api.get<DataOperation[]>(`/api/data/operations?${p}`).then(setOps).catch((e) => setError(e.message));
  }, [tab, dateFrom, dateTo]);

  useEffect(() => {
    if (tab === "backup") {
      api.get<BackupFile[]>("/api/data/backups").then(setBackups).catch((e) => setError(e.message));
      api.get<BackupStorage>("/api/data/backups/storage").then(setStorage).catch(() => setStorage(null));
    } else loadOps();
  }, [tab, loadOps]);

  const downloadBackup = async (name: string) => {
    const token = getToken();
    const res = await fetch(`/api/data/backups/${encodeURIComponent(name)}`, {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    });
    if (!res.ok) {
      setError("Download failed");
      return;
    }
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = name;
    a.click();
    URL.revokeObjectURL(url);
  };

  const run = async (fn: () => Promise<unknown>, reload: () => void) => {
    setError("");
    try {
      await fn();
      reload();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Operation failed");
    }
  };

  const reloadBackups = () => api.get<BackupFile[]>("/api/data/backups").then(setBackups).catch((e) => setError(e.message));

  const runBackup = async () => {
    setBackingUp(true);
    setError("");
    setBackupNotice("");
    try {
      // POSTs the dump straight back as a file, not JSON — it never depends on
      // server-side storage existing (see backups/run's docstring), so it
      // works the same whether or not this host has a persistent disk.
      const token = getToken();
      const res = await fetch("/api/data/backups/run", {
        method: "POST",
        headers: token ? { Authorization: `Bearer ${token}` } : {},
      });
      if (!res.ok) {
        const data = await res.json().catch(() => ({}));
        throw new Error(typeof data.detail === "string" ? data.detail : "Backup failed");
      }
      const disposition = res.headers.get("Content-Disposition") ?? "";
      const match = /filename="([^"]+)"/.exec(disposition);
      const filename = match ? match[1] : `maintenance-${Date.now()}.sql.gz`;

      const blob = await res.blob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = filename;
      a.click();
      URL.revokeObjectURL(url);

      setBackupNotice(
        storage?.mounted
          ? `Backup downloaded: ${filename} (also kept on the server).`
          : `Backup downloaded: ${filename}. This host has no persistent storage, so this copy — the one you just downloaded — is the only one; keep it somewhere safe.`
      );
      await reloadBackups();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Backup failed");
    } finally {
      setBackingUp(false);
    }
  };

  /** Check the mail transport without sending anything. */
  const checkMail = async () => {
    setMailBusy(true);
    try {
      setMail(await api.get<EmailStatus>("/api/data/email-status"));
    } catch (e) {
      setMail({ provider: "?", configured: false, detail: e instanceof Error ? e.message : "Check failed" });
    } finally {
      setMailBusy(false);
    }
  };

  /** Send one real message to the acting admin and report what came back. */
  const testMail = async () => {
    setMailBusy(true);
    try {
      setMail(await api.post<EmailStatus>("/api/data/email-test", {}));
    } catch (e) {
      setMail({ provider: "?", configured: false, sent: false, detail: e instanceof Error ? e.message : "Send failed" });
    } finally {
      setMailBusy(false);
    }
  };

  const kb = (n: number) => (n < 1024 * 1024 ? `${(n / 1024).toFixed(0)} KB` : `${(n / 1024 / 1024).toFixed(1)} MB`);

  const backupColumns: Column<BackupFile>[] = [
    {
      key: "file",
      header: "File",
      render: (b) => (
        <span className="badge-cluster">
          {b.filename}
          {/* A dump that failed still leaves a file behind. Listing it as an
              ordinary backup is worse than showing nothing, because it looks
              like the data is covered when it is not. */}
          {!b.is_valid && (
            <Pill tone="danger" title="This dump is empty — the backup run failed. It cannot be restored.">
              failed
            </Pill>
          )}
        </span>
      ),
    },
    { key: "date", header: "Date", align: "right", render: (b) => formatLocal(b.created_at) },
    { key: "size", header: "Size", align: "right", render: (b) => kb(b.size_bytes) },
    {
      key: "actions",
      header: "",
      align: "right",
      render: (b) => (
        <div className="row-actions">
          <Button size="sm" icon="download" disabled={!b.is_valid} onClick={() => downloadBackup(b.filename)}>
            Download
          </Button>
          <Button
            size="sm"
            variant="danger-outline"
            onClick={() => {
              if (window.confirm(`Delete backup "${b.filename}"? This cannot be undone.`))
                run(() => api.delete(`/api/data/backups/${encodeURIComponent(b.filename)}`), reloadBackups);
            }}
          >
            Delete
          </Button>
        </div>
      ),
    },
  ];

  const opsColumns: Column<DataOperation>[] = [
    { key: "date", header: "Date", align: "right", render: (o) => formatLocal(o.created_at) },
    { key: "category", header: "Category", render: (o) => <Pill tone="neutral">{o.category}</Pill> },
    { key: "file", header: "File", render: (o) => o.filename },
    { key: "summary", header: "Summary", wrap: true, render: (o) => <span className="muted">{o.summary}</span> },
    { key: "by", header: "By", render: (o) => o.user_name ?? "—" },
    {
      key: "actions",
      header: "",
      align: "right",
      render: (o) => (
        <div className="row-actions">
          <Button
            size="sm"
            variant="ghost"
            icon="close"
            iconOnly
            title="Delete this record"
            aria-label="Delete this record"
            onClick={() => run(() => api.delete(`/api/data/operations/${o.id}`), loadOps)}
          />
        </div>
      ),
    },
  ];

  return (
    <>
      <Segmented size="lg" value={tab} options={TAB_OPTIONS} onChange={setTab} ariaLabel="File category" />

      {error && <div className="error">{error}</div>}

      {tab === "backup" ? (
        <Card
          title={<>Database backups <span className="muted">({backups.length})</span></>}
          subtitle={
            storage?.mounted === false
              ? "This host keeps no backup history — “Back up now” downloads a fresh dump straight to your browser instead."
              : "Automatic nightly dumps of the whole database (14 most recent are kept). Download one to keep an off-site copy."
          }
          actions={
            <Button variant="primary" icon="database" disabled={backingUp} onClick={runBackup}>
              {backingUp ? "Backing up…" : "Back up now"}
            </Button>
          }
        >
          {backupNotice && <div className="note brand">{backupNotice}</div>}
          {storage?.mounted === false && (
            <div className="note" style={{ fontSize: 12 }}>{storage.detail}</div>
          )}
          <DataTable
            columns={backupColumns}
            rows={backups}
            rowKey={(b) => b.filename}
            empty={
              <EmptyState
                icon={<Icon name="database" size={30} />}
                title={storage?.mounted === false ? "No persistent storage on this host" : "No backups yet"}
                hint={
                  storage?.mounted === false
                    ? "Nothing is kept here between deploys. Press “Back up now” — it downloads a fresh dump directly to your device."
                    : "Nightly backups run once a day — or press “Back up now” to take one immediately."
                }
              />
            }
          />

          {/* Email diagnostics live here because the alternative way to test
              mail in production is to trigger a real password reset and read
              the server log, which needs shell access. */}
          <div className="stack-sm" style={{ marginTop: "var(--space-5)", borderTop: "1px solid var(--line)", paddingTop: "var(--space-4)" }}>
            <h3>Outbound email</h3>
            <p className="muted" style={{ fontSize: 12 }}>
              Password-reset and verification codes depend on this. Managed hosts often block
              outbound SMTP — if that is the case here, the check below says so.
            </p>
            <div className="row">
              <Button size="sm" icon="search" disabled={mailBusy} onClick={checkMail}>
                Check configuration
              </Button>
              <Button size="sm" icon="send" disabled={mailBusy} onClick={testMail}>
                {mailBusy ? "Working…" : "Send test to myself"}
              </Button>
            </div>
            {mail && (
              <div className={mail.sent === false || !mail.configured ? "error" : "note brand"}>
                <strong>{mail.provider}</strong>
                {mail.sent === true && " · delivered"}
                {mail.sent === false && " · not delivered"}
                {" — "}
                {mail.detail}
              </div>
            )}
          </div>
        </Card>
      ) : (
        <>
          <FilterBar
            groups={[
              {
                label: "Date range",
                controls: (
                  <>
                    <TextInput type="date" label="From" value={dateFrom} onChange={(e) => setDateFrom(e.target.value)} />
                    <TextInput type="date" label="To" value={dateTo} onChange={(e) => setDateTo(e.target.value)} />
                  </>
                ),
              },
            ]}
          />

          <Card
            title={<>{tab === "import" ? "Import" : "Export"} history <span className="muted">({ops.length})</span></>}
            actions={
              ops.length > 0 && (
                <Button
                  size="sm"
                  onClick={() => {
                    if (window.confirm(`Clear the entire ${tab} history? The traced records are removed (your data is not touched).`))
                      run(() => api.delete(`/api/data/operations?action=${tab}`), loadOps);
                  }}
                >
                  Clear history
                </Button>
              )
            }
          >
            <DataTable
              columns={opsColumns}
              rows={ops}
              rowKey={(o) => o.id}
              empty={
                <EmptyState
                  icon={<Icon name="doc" size={30} />}
                  title="Nothing here yet"
                  hint={`${tab === "import" ? "Imports" : "Exports"} you run will be traced here with date and details.`}
                />
              }
            />
          </Card>
        </>
      )}
    </>
  );
}
