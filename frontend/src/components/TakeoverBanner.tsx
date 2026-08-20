// Built by Yassine Sinif - AI & Data Engineer Intern - Aptiv, Tangier
// Development period: 1 July 2026 - 21 August 2026

import { useCallback, useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { api } from "../api";
import type { Intervention } from "../types";
import { Button, Pill } from "../ui";
import { formatDuration, formatLocalTime } from "../util";

/**
 * Floating notification for interventions paused mid-repair and waiting for a
 * technician to take over (the shift-handover case). Polls the /waiting list,
 * shows a bell with a count, and lets any technician take one over.
 */
export default function TakeoverBanner() {
  const [waiting, setWaiting] = useState<Intervention[]>([]);
  const [open, setOpen] = useState(false);
  const [busyId, setBusyId] = useState<number | null>(null);
  const [error, setError] = useState("");
  const navigate = useNavigate();

  const refresh = useCallback(() => {
    api
      .get<Intervention[]>("/api/interventions/waiting")
      .then(setWaiting)
      .catch(() => { /* silent — the bell just won't show */ });
  }, []);

  useEffect(() => {
    refresh();
    const id = setInterval(refresh, 20000); // light poll every 20s
    return () => clearInterval(id);
  }, [refresh]);

  const takeover = async (iv: Intervention) => {
    setBusyId(iv.id);
    setError("");
    try {
      await api.post(`/api/interventions/${iv.id}/takeover`, {});
      setOpen(false);
      refresh();
      navigate("/"); // land on the intervention screen, now resumed for me
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not take over");
    } finally {
      setBusyId(null);
    }
  };

  if (waiting.length === 0) return null;

  return (
    <div className="takeover">
      <Button icon="bell" aria-expanded={open} onClick={() => setOpen((o) => !o)}>
        {waiting.length} intervention{waiting.length > 1 ? "s" : ""} waiting to be taken over
        <Pill tone="warning">{waiting.length}</Pill>
      </Button>

      {open && (
        <div className="card takeover-pop">
          <div className="card-head">
            <div className="card-head-text">
              <h2>Waiting for takeover</h2>
            </div>
            <div className="card-head-actions">
              <Button variant="ghost" size="sm" icon="close" iconOnly aria-label="Close" onClick={() => setOpen(false)} />
            </div>
          </div>
          {error && <div className="error">{error}</div>}
          <div className="stack">
            {waiting.map((iv) => {
              const done = iv.segments.filter((s) => s.ended_at !== null);
              const doneSecs = done.reduce((sum, s) => sum + (s.seconds ?? 0), 0);
              return (
                <div className="takeover-row" key={iv.id}>
                  <div className="stack-sm">
                    <span className="strong">
                      {iv.equipment_name} <span className="muted">· {iv.line_name}</span>
                    </span>
                    <span className="muted">
                      Stopped {formatLocalTime(iv.stop_time)} · opened by {iv.technician_name} · work so far{" "}
                      {formatDuration(doneSecs)}
                    </span>
                  </div>
                  <Button variant="primary" size="sm" disabled={busyId === iv.id} onClick={() => takeover(iv)}>
                    Take over
                  </Button>
                </div>
              );
            })}
          </div>
        </div>
      )}
    </div>
  );
}
