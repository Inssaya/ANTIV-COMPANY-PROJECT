import { useCallback, useEffect, useState } from "react";
import { api, getToken } from "../../api";
import type { BackupFile, DataOperation } from "../../types";
import { formatLocal } from "../../util";

/**
 * Files & data trace. We deliberately don't store uploaded/exported files in the
 * app — this is the dated, categorized *record* of every import and export, plus
 * the list of nightly database backups on disk. Keeps the app fast; gives a full
 * audit of who moved what data and when.
 */
export default function Files() {
  const [tab, setTab] = useState<"import" | "export" | "backup">("import");
  const [ops, setOps] = useState<DataOperation[]>([]);
  const [backups, setBackups] = useState<BackupFile[]>([]);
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
    if (tab === "backup") api.get<BackupFile[]>("/api/data/backups").then(setBackups).catch((e) => setError(e.message));
    else loadOps();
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

  const kb = (n: number) => (n < 1024 * 1024 ? `${(n / 1024).toFixed(0)} KB` : `${(n / 1024 / 1024).toFixed(1)} MB`);

  return (
    <div>
      <div className="tabs">
        <button className={"tab" + (tab === "import" ? " active" : "")} onClick={() => setTab("import")}>Imports</button>
        <button className={"tab" + (tab === "export" ? " active" : "")} onClick={() => setTab("export")}>Exports</button>
        <button className={"tab" + (tab === "backup" ? " active" : "")} onClick={() => setTab("backup")}>Backups</button>
      </div>

      {error && <div className="error">{error}</div>}

      {tab === "backup" ? (
        <div className="card">
          <h3>Database backups <span className="muted">({backups.length})</span></h3>
          <p className="muted" style={{ marginTop: 0 }}>
            Automatic nightly dumps of the whole database, kept on the server (14 most recent). Download one to
            keep an off-site copy.
          </p>
          {backups.length === 0 ? (
            <div className="empty"><div className="icon">💾</div><h4>No backups yet</h4>
              <p style={{ margin: 0 }}>The first nightly backup will appear here within 24h of starting the app.</p></div>
          ) : (
            <div className="table-wrap">
              <table>
                <thead><tr><th>File</th><th>Date</th><th>Size</th><th>Actions</th></tr></thead>
                <tbody>
                  {backups.map((b) => (
                    <tr key={b.filename}>
                      <td>{b.filename}</td>
                      <td className="num">{formatLocal(b.created_at)}</td>
                      <td className="num">{kb(b.size_bytes)}</td>
                      <td>
                        <div style={{ display: "flex", gap: 6 }}>
                          <button className="secondary" style={{ minHeight: 34, padding: "4px 12px" }} onClick={() => downloadBackup(b.filename)}>
                            ⬇ Download
                          </button>
                          <button
                            className="danger"
                            style={{ minHeight: 34, padding: "4px 12px" }}
                            onClick={() => {
                              if (window.confirm(`Delete backup "${b.filename}"? This cannot be undone.`))
                                run(() => api.delete(`/api/data/backups/${encodeURIComponent(b.filename)}`), reloadBackups);
                            }}
                          >
                            Delete
                          </button>
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      ) : (
        <div className="card">
          <div className="filter-row" style={{ marginBottom: 12 }}>
            <div className="field">
              <label>From</label>
              <input type="date" value={dateFrom} onChange={(e) => setDateFrom(e.target.value)} />
            </div>
            <div className="field">
              <label>To</label>
              <input type="date" value={dateTo} onChange={(e) => setDateTo(e.target.value)} />
            </div>
          </div>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
            <h3 style={{ margin: 0 }}>{tab === "import" ? "Import" : "Export"} history <span className="muted">({ops.length})</span></h3>
            {ops.length > 0 && (
              <button
                className="secondary"
                style={{ minHeight: 36 }}
                onClick={() => {
                  if (window.confirm(`Clear the entire ${tab} history? The traced records are removed (your data is not touched).`))
                    run(() => api.delete(`/api/data/operations?action=${tab}`), loadOps);
                }}
              >
                Clear history
              </button>
            )}
          </div>
          {ops.length === 0 ? (
            <div className="empty"><div className="icon">🗂</div><h4>Nothing here yet</h4>
              <p style={{ margin: 0 }}>{tab === "import" ? "Imports" : "Exports"} you run will be traced here with date and details.</p></div>
          ) : (
            <div className="table-wrap">
              <table>
                <thead><tr><th>Date</th><th>Category</th><th>File</th><th>Summary</th><th>By</th><th></th></tr></thead>
                <tbody>
                  {ops.map((o) => (
                    <tr key={o.id}>
                      <td className="num">{formatLocal(o.created_at)}</td>
                      <td><span className="badge neutral">{o.category}</span></td>
                      <td>{o.filename}</td>
                      <td className="muted" style={{ whiteSpace: "normal" }}>{o.summary}</td>
                      <td>{o.user_name ?? "—"}</td>
                      <td>
                        <button
                          className="icon-btn"
                          title="Delete this record"
                          onClick={() => run(() => api.delete(`/api/data/operations/${o.id}`), loadOps)}
                        >
                          ✕
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
