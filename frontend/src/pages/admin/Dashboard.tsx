import { useCallback, useEffect, useMemo, useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { api } from "../../api";
import CascadeFilter, { EMPTY_SCOPE, WeekPicker, type Scope } from "../../components/CascadeFilter";
import type { FailureTypeRow, KpiRow, ParetoRow, TrendRow } from "../../types";
import { isoWeek, isoWeekMonday } from "../../util";

// Validated categorical slot 1 (see dataviz palette); single-series charts only,
// so no legend is needed — each chart title names its series.
const SERIES_1 = "#2a78d6";
const GRID = "#e1e0d9";
const MUTED = "#898781";

/** Compare a KPI value against its target; direction differs per metric. */
function TargetCell({
  value,
  target,
  higherIsBetter,
  unit,
}: {
  value: number | null;
  target: number | null;
  higherIsBetter: boolean;
  unit: string;
}) {
  if (value == null) return <td className="num">—</td>;
  let cls = "";
  if (target != null) {
    const ok = higherIsBetter ? value >= target : value <= target;
    cls = ok ? "ok" : "bad";
  }
  return (
    <td className="num">
      {cls ? <span className={`badge ${cls}`}>{value}{unit}</span> : <>{value}{unit}</>}
      {target != null && <div className="muted">target {higherIsBetter ? "≥" : "≤"} {target}{unit}</div>}
    </td>
  );
}

type PeriodMode = "week" | "month" | "custom";

export default function Dashboard() {
  const now = isoWeek();
  const today = new Date();
  const [periodMode, setPeriodMode] = useState<PeriodMode>("week");
  const [year, setYear] = useState(now.year);
  const [cw, setCw] = useState(now.cw);
  const [month, setMonth] = useState(`${today.getFullYear()}-${String(today.getMonth() + 1).padStart(2, "0")}`);
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");
  const [groupBy, setGroupBy] = useState<"equipment" | "line" | "project">("project");
  const [scopeFilter, setScopeFilter] = useState<Scope>(EMPTY_SCOPE);
  const [showAll, setShowAll] = useState(false);
  const { projectId, lineId, equipmentId } = scopeFilter;

  const [summary, setSummary] = useState<KpiRow[]>([]);
  const [pareto, setPareto] = useState<ParetoRow[]>([]);
  const [trend, setTrend] = useState<TrendRow[]>([]);
  const [failures, setFailures] = useState<FailureTypeRow[]>([]);
  const [error, setError] = useState("");

  // Resolve the selected period into query params + a human label + filename hint.
  const period = useMemo(() => {
    if (periodMode === "week") {
      const monday = isoWeekMonday(year, cw).toLocaleDateString(undefined, { day: "numeric", month: "short" });
      return {
        pairs: [["year", String(year)], ["cw", String(cw)]] as [string, string][],
        label: `Calendar week ${cw} · ${year} — week of ${monday}`,
        file: `cw${cw}-${year}`,
        valid: true,
      };
    }
    if (periodMode === "month") {
      const [y, m] = month.split("-").map(Number);
      const last = new Date(y, m, 0).getDate();
      const from = `${month}-01`;
      const to = `${month}-${String(last).padStart(2, "0")}`;
      const label = new Date(y, m - 1, 1).toLocaleDateString(undefined, { month: "long", year: "numeric" });
      return { pairs: [["date_from", from], ["date_to", to]] as [string, string][], label, file: month, valid: true };
    }
    const valid = Boolean(dateFrom && dateTo && dateFrom <= dateTo);
    return {
      pairs: valid ? ([["date_from", dateFrom], ["date_to", dateTo]] as [string, string][]) : [],
      label: valid ? `${dateFrom} → ${dateTo}` : "Pick a start and end date",
      file: `${dateFrom}_${dateTo}`,
      valid,
    };
  }, [periodMode, year, cw, month, dateFrom, dateTo]);

  const periodPairs = JSON.stringify(period.pairs); // stable dep for useCallback

  const load = useCallback(() => {
    if (!period.valid) {
      setSummary([]);
      setPareto([]);
      setFailures([]);
      return;
    }
    const scope = new URLSearchParams();
    if (projectId) scope.set("project_id", projectId);
    if (lineId) scope.set("line_id", lineId);
    const periodQS = new URLSearchParams(scope);
    for (const [k, v] of period.pairs) periodQS.set(k, v);

    const summaryParams = new URLSearchParams(periodQS);
    summaryParams.set("group_by", groupBy);
    if (equipmentId) summaryParams.set("equipment_id", equipmentId);

    const trendParams = new URLSearchParams(scope);
    if (equipmentId) trendParams.set("equipment_id", equipmentId);
    trendParams.set("weeks", "12");

    Promise.all([
      api.get<KpiRow[]>(`/api/kpi/summary?${summaryParams}`),
      api.get<ParetoRow[]>(`/api/kpi/pareto?${periodQS}`),
      api.get<TrendRow[]>(`/api/kpi/trend?${trendParams}`),
      api.get<FailureTypeRow[]>(`/api/kpi/failure-types?${periodQS}`),
    ])
      .then(([s, p, t, f]) => {
        setSummary(s);
        setPareto(p);
        setTrend(t);
        setFailures(f);
        setError("");
      })
      .catch((e) => setError(e.message));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [periodPairs, period.valid, groupBy, projectId, lineId, equipmentId]);

  useEffect(load, [load]);

  const trendData = trend.map((t) => ({ ...t, week: `${String(t.year).slice(2)}-W${t.cw}` }));

  // Week totals for the stat tiles.
  const totalInterventions = summary.reduce((s, r) => s + r.interventions, 0);
  const totalDowntime = summary.reduce((s, r) => s + (r.downtime_hours ?? 0), 0);
  const totalPlanned = summary.reduce((s, r) => s + (r.operating_hours ?? 0), 0);
  const totalRepairHours = summary.reduce((s, r) => s + (r.mttr_minutes ?? 0) * r.interventions, 0) / 60;
  const weightedMttr =
    totalInterventions > 0
      ? summary.reduce((s, r) => s + (r.mttr_minutes ?? 0) * r.interventions, 0) / totalInterventions
      : null;
  const availability = totalPlanned > 0 ? Math.max(0, (1 - totalDowntime / totalPlanned) * 100) : null;
  // MTBF = mean operating time between failures = uptime / number of failures.
  const mtbf = totalInterventions > 0 ? Math.max(0, totalPlanned - totalRepairHours) / totalInterventions : null;

  // Machines that ran without a single failure are noise in a 160-row table:
  // show the ones with activity first, hide the rest behind a toggle.
  const activeRows = summary.filter((r) => r.interventions > 0);
  const visibleRows = (showAll ? summary : activeRows)
    .slice()
    .sort((a, b) => (b.downtime_hours ?? 0) - (a.downtime_hours ?? 0) || b.interventions - a.interventions);
  const hiddenCount = summary.length - activeRows.length;

  const exportKpi = () => {
    const p = new URLSearchParams({ group_by: groupBy });
    for (const [k, v] of period.pairs) p.set(k, v);
    if (projectId) p.set("project_id", projectId);
    if (lineId) p.set("line_id", lineId);
    api.download(`/api/export/kpi.xlsx?${p}`, `kpi-${period.file}.xlsx`);
  };
  const exportInterventions = () => {
    const p = new URLSearchParams();
    for (const [k, v] of period.pairs) p.set(k, v);
    if (projectId) p.set("project_id", projectId);
    if (lineId) p.set("line_id", lineId);
    api.download(`/api/export/interventions.xlsx?${p}`, `interventions-${period.file}.xlsx`);
  };

  return (
    <div>
      <div className="page-head">
        <div>
          <h2>Dashboard</h2>
          <p className="page-sub">{period.label}</p>
        </div>
        <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
          <button className="secondary" onClick={exportKpi}>⬇ KPI report</button>
          <button className="secondary" onClick={exportInterventions}>⬇ Interventions</button>
        </div>
      </div>

      <div className="card toolbar">
        <div className="filter-row">
          <div className="field">
            <label>Period</label>
            <select value={periodMode} onChange={(e) => setPeriodMode(e.target.value as PeriodMode)}>
              <option value="week">By week</option>
              <option value="month">By month</option>
              <option value="custom">Custom range</option>
            </select>
          </div>
          {periodMode === "week" && (
            <WeekPicker year={year} cw={cw} onChange={(v) => { setYear(v.year); setCw(v.cw); }} />
          )}
          {periodMode === "month" && (
            <div className="field">
              <label>Month</label>
              <input type="month" value={month} onChange={(e) => setMonth(e.target.value)} />
            </div>
          )}
          {periodMode === "custom" && (
            <>
              <div className="field">
                <label>From</label>
                <input type="date" value={dateFrom} onChange={(e) => setDateFrom(e.target.value)} />
              </div>
              <div className="field">
                <label>To</label>
                <input type="date" value={dateTo} onChange={(e) => setDateTo(e.target.value)} />
              </div>
            </>
          )}
          <div className="field">
            <label>Group by</label>
            <select value={groupBy} onChange={(e) => setGroupBy(e.target.value as typeof groupBy)}>
              <option value="project">Project</option>
              <option value="line">Line</option>
              <option value="equipment">Equipment</option>
            </select>
          </div>
          <CascadeFilter value={scopeFilter} onChange={setScopeFilter} />
        </div>
      </div>

      {error && <div className="error">{error}</div>}

      <div className="stat-grid">
        <div className="stat">
          <div className="label">Interventions</div>
          <div className="value">{totalInterventions}</div>
          <div className="sub">selected period</div>
        </div>
        <div className="stat">
          <div className="label">Availability</div>
          <div className="value">{availability == null ? "—" : `${availability.toFixed(1)}%`}</div>
          <div className="sub">vs planned time (approx.)</div>
        </div>
        <div className="stat">
          <div className="label">MTTR</div>
          <div className="value">{weightedMttr == null ? "—" : `${weightedMttr.toFixed(0)} min`}</div>
          <div className="sub">mean time to repair</div>
        </div>
        <div className="stat">
          <div className="label">MTBF</div>
          <div className="value">{mtbf == null ? "—" : `${mtbf.toFixed(1)} h`}</div>
          <div className="sub">mean time between failures</div>
        </div>
        <div className="stat">
          <div className="label">Downtime</div>
          <div className="value">{totalDowntime.toFixed(1)} h</div>
          <div className="sub">machine stopped</div>
        </div>
      </div>

      {totalInterventions === 0 ? (
        <div className="card">
          <div className="empty">
            <div className="icon">📭</div>
            <h4>No interventions in this period</h4>
            <p style={{ margin: "0 0 12px" }}>
              {periodMode === "week"
                ? "Try a previous week, or switch to By month / Custom range for a wider view."
                : "Try a different month or date range."}
            </p>
            {periodMode === "week" && (
              <button
                className="secondary"
                onClick={() => {
                  const monday = isoWeekMonday(year, cw);
                  monday.setUTCDate(monday.getUTCDate() - 7);
                  const prev = isoWeek(monday);
                  setYear(prev.year);
                  setCw(prev.cw);
                }}
              >
                ◀ View previous week
              </button>
            )}
          </div>
        </div>
      ) : (
        <>
          <div className="card">
            <h3>KPIs per {groupBy} — vs target</h3>
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th style={{ cursor: "default" }}>{groupBy}</th>
                    <th style={{ cursor: "default" }}>Interventions</th>
                    <th style={{ cursor: "default" }}>Planned h</th>
                    <th style={{ cursor: "default" }}>MTTR (min)</th>
                    <th style={{ cursor: "default" }}>MTBF (h)</th>
                    <th style={{ cursor: "default" }}>Availability</th>
                    <th style={{ cursor: "default" }}>Downtime (h)</th>
                    <th style={{ cursor: "default" }}>Downtime rate</th>
                  </tr>
                </thead>
                <tbody>
                  {visibleRows.map((r) => (
                    <tr key={`${r.scope_type}-${r.scope_id}`}>
                      <td>{r.scope_name}</td>
                      <td className="num">{r.interventions}</td>
                      <td className="num">{r.operating_hours}</td>
                      <TargetCell value={r.mttr_minutes} target={r.mttr_target_minutes} higherIsBetter={false} unit="" />
                      <TargetCell value={r.mtbf_hours} target={r.mtbf_target_hours} higherIsBetter={true} unit="" />
                      <TargetCell value={r.availability_pct} target={r.availability_target} higherIsBetter={true} unit="%" />
                      <td className="num">{r.downtime_hours}</td>
                      <TargetCell value={r.downtime_rate_pct} target={r.downtime_rate_target} higherIsBetter={false} unit="%" />
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {hiddenCount > 0 && (
              <label style={{ display: "flex", alignItems: "center", gap: 8, marginTop: 10, cursor: "pointer" }}>
                <input
                  type="checkbox"
                  checked={showAll}
                  onChange={(e) => setShowAll(e.target.checked)}
                  style={{ width: "auto", minHeight: "auto" }}
                />
                <span className="muted" style={{ margin: 0 }}>
                  Show the {hiddenCount} {groupBy}(s) with no interventions this week
                </span>
              </label>
            )}
          </div>

          <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(320px, 1fr))", gap: 16 }}>
            <div className="card">
              <h3>Pareto — downtime by machine</h3>
              <ResponsiveContainer width="100%" height={Math.max(220, Math.min(12, pareto.length) * 36 + 30)}>
                <BarChart data={pareto.slice(0, 12)} layout="vertical" margin={{ left: 24, bottom: 20 }}>
                  <CartesianGrid stroke={GRID} horizontal={false} />
                  <XAxis type="number" stroke={MUTED} fontSize={12}
                    label={{ value: "Downtime (hours)", position: "insideBottom", offset: -8, fontSize: 12, fill: MUTED }} />
                  <YAxis type="category" dataKey="equipment_name" width={110} stroke={MUTED} fontSize={12} />
                  <Tooltip formatter={(v: number) => [`${v} h`, "Downtime"]} />
                  <Bar dataKey="downtime_hours" name="Downtime (h)" fill={SERIES_1} radius={[0, 4, 4, 0]} barSize={16} />
                </BarChart>
              </ResponsiveContainer>
              <p className="muted" style={{ margin: 0, textAlign: "center" }}>Machines ranked by total hours stopped</p>
            </div>

            <div className="card">
              <h3>Most frequent failure types</h3>
              <ResponsiveContainer width="100%" height={Math.max(220, Math.min(12, failures.length) * 36 + 30)}>
                <BarChart data={failures.slice(0, 12)} layout="vertical" margin={{ left: 24, bottom: 20 }}>
                  <CartesianGrid stroke={GRID} horizontal={false} />
                  <XAxis type="number" allowDecimals={false} stroke={MUTED} fontSize={12}
                    label={{ value: "Number of interventions", position: "insideBottom", offset: -8, fontSize: 12, fill: MUTED }} />
                  <YAxis type="category" dataKey="failure_type" width={110} stroke={MUTED} fontSize={12} />
                  <Tooltip formatter={(v: number, _n, item) => [`${v} interventions · ${item.payload.downtime_hours} h downtime`, ""]} />
                  <Bar dataKey="count" name="Interventions" fill={SERIES_1} radius={[0, 4, 4, 0]} barSize={16} />
                </BarChart>
              </ResponsiveContainer>
              <p className="muted" style={{ margin: 0, textAlign: "center" }}>Failure categories by number of interventions</p>
            </div>
          </div>
        </>
      )}

      {/* Trend: one measure per chart (never dual axes). Always the last 12 weeks. */}
      <h3 style={{ marginTop: 8 }}>12-week trend</h3>
      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(320px, 1fr))", gap: 16 }}>
        <TrendChart title="Availability trend" unit="%" data={trendData} dataKey="availability_pct" domain={[0, 100]} />
        <TrendChart title="MTTR trend" unit="minutes" data={trendData} dataKey="mttr_minutes" />
        <TrendChart title="Downtime trend" unit="hours" data={trendData} dataKey="downtime_hours" />
      </div>
    </div>
  );
}

function TrendChart({
  title,
  unit,
  data,
  dataKey,
  domain,
}: {
  title: string;
  unit: string;
  data: (TrendRow & { week: string })[];
  dataKey: keyof TrendRow;
  domain?: [number, number];
}) {
  return (
    <div className="card">
      <h3>{title}</h3>
      <ResponsiveContainer width="100%" height={250}>
        <LineChart data={data} margin={{ top: 5, right: 12, bottom: 22, left: 4 }}>
          <CartesianGrid stroke={GRID} vertical={false} />
          <XAxis dataKey="week" stroke={MUTED} fontSize={12}
            label={{ value: "Calendar week", position: "insideBottom", offset: -10, fontSize: 12, fill: MUTED }} />
          <YAxis stroke={MUTED} fontSize={12} domain={domain}
            label={{ value: unit, angle: -90, position: "insideLeft", fontSize: 12, fill: MUTED }} />
          <Tooltip />
          <Line type="monotone" name={unit} dataKey={dataKey} stroke={SERIES_1} strokeWidth={2} dot={{ r: 3 }} />
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
}
