// Built by Yassine Sinif - AI & Data Engineer Intern - Aptiv, Tangier
// Development period: 1 July 2026 - 21 August 2026

import { useEffect, useState } from "react";
import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { api } from "../api";
import { RiskBadge, ScoreBar } from "./RiskCard";
import type { MachineRiskDetail as Detail } from "../types";
import { CHART, DataTable, Modal, StatCard, type Column } from "../ui";
import { formatLocal } from "../util";

type HistoryRow = Detail["failure_history"][number];

/** Machine detail view (FR-04 + FR-07): score, contributing factors, failure
 *  history and the score trend over recent runs. Opened from the risk card. */
export default function MachineRiskDetail({
  equipmentId,
  onClose,
}: {
  equipmentId: number;
  onClose: () => void;
}) {
  const [detail, setDetail] = useState<Detail | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    setDetail(null);
    api
      .get<Detail>(`/api/predictions/machine/${equipmentId}`)
      .then(setDetail)
      .catch((e) => setError(e.message));
  }, [equipmentId]);

  const trend = (detail?.score_history ?? []).map((s) => ({
    label: new Date(s.run_date).toLocaleDateString(undefined, { month: "short", day: "numeric" }),
    score: Math.round(s.score * 100),
  }));

  const historyColumns: Column<HistoryRow>[] = [
    { key: "when", header: "When", render: (h) => formatLocal(h.stop_time) },
    { key: "type", header: "Type", render: (h) => h.failure_type },
    {
      key: "downtime",
      header: "Downtime",
      align: "right",
      render: (h) => (h.downtime_hours != null ? `${h.downtime_hours} h` : "—"),
    },
    {
      key: "repair",
      header: "Repair",
      align: "right",
      render: (h) => (h.repair_hours != null ? `${h.repair_hours} h` : "—"),
    },
  ];

  return (
    <Modal
      maxWidth={720}
      title={detail?.equipment_name ?? "Machine risk"}
      subtitle={detail ? `${detail.project_name} · ${detail.line_name}` : undefined}
      onClose={onClose}
    >
      {error && <div className="error">{error}</div>}
      {!detail ? (
        <p className="muted">Loading…</p>
      ) : (
        <>
          {/* Headline score + band. */}
          <div className="stat-grid cols-4">
            <StatCard
              label={`Failure risk (next ${detail.horizon_days} d)`}
              value={`${(detail.score * 100).toFixed(0)}%`}
              status={<RiskBadge level={detail.risk_level} />}
            />
            <StatCard
              label="MTBF"
              value={detail.mtbf_days != null ? `${detail.mtbf_days} d` : "—"}
              caption="mean time between failures"
            />
            <StatCard
              label="Since last failure"
              value={detail.days_since_last_failure != null ? `${detail.days_since_last_failure} d` : "—"}
              caption="days elapsed"
            />
            <StatCard label="Failures on record" value={detail.n_failures} caption="corrective interventions" />
          </div>

          <ScoreBar score={detail.score} level={detail.risk_level} />

          {/* Explainability: why this machine is flagged (FR-07). */}
          <div className="stack-sm">
            <h3>Why this score</h3>
            <div className="card flush pad-sm">
              {detail.top_factors.length === 0 ? (
                <p className="muted">No factors available.</p>
              ) : (
                <div className="detail-list">
                  {detail.top_factors.map((f, i) => (
                    <div className="detail-row" key={i}>
                      <span className="detail-key">{f.factor}</span>
                      <span className="detail-val">{f.value}</span>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>

          {/* Score trend over recent runs. */}
          {trend.length > 1 && (
            <div className="stack-sm">
              <h3>Score trend</h3>
              <ResponsiveContainer width="100%" height={180}>
                <LineChart data={trend} margin={{ top: 5, right: 12, bottom: 4, left: 4 }}>
                  <CartesianGrid stroke={CHART.grid} vertical={false} />
                  <XAxis dataKey="label" stroke={CHART.axis} fontSize={12} />
                  <YAxis stroke={CHART.axis} fontSize={12} domain={[0, 100]} unit="%" />
                  <Tooltip formatter={(v: number) => [`${v}%`, "Risk"]} />
                  <Line type="monotone" name="Risk" dataKey="score" stroke={CHART.series} strokeWidth={2} dot={{ r: 2 }} />
                </LineChart>
              </ResponsiveContainer>
            </div>
          )}

          {/* Failure history. */}
          <div className="stack-sm">
            <h3>Failure history</h3>
            {detail.failure_history.length === 0 ? (
              <p className="muted">No recorded failures.</p>
            ) : (
              <div style={{ maxHeight: 220, overflowY: "auto" }}>
                <DataTable
                  columns={historyColumns}
                  rows={detail.failure_history}
                  rowKey={(_h, i) => i}
                  stickyHeader
                />
              </div>
            )}
          </div>
        </>
      )}
    </Modal>
  );
}
