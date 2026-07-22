import { useCallback, useEffect, useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  LabelList,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { api } from "../../api";
import CascadeFilter, { EMPTY_SCOPE, WeekPicker, type Scope } from "../../components/CascadeFilter";
import type { FailureTypeRow, KpiRow, ParetoRow, PartsByEquipmentRow, PartUsageRow, TrendRow } from "../../types";
import {
  Button,
  Card,
  CHART,
  DataTable,
  EmptyState,
  FilterBar,
  PageHeader,
  Pill,
  Segmented,
  Select,
  StatCard,
  TextInput,
  type Column,
} from "../../ui";
import { isoWeek, isoWeekMonday } from "../../util";
import Predictions from "./Predictions";

export type DashboardTab = "performance" | "risk";

const TAB_OPTIONS = [
  { value: "performance" as const, label: "📊 Performance" },
  { value: "risk" as const, label: "⚠️ Risk" },
];

/** Keep long machine / part names from overflowing a vertical axis. */
const shortLabel = (s: string) => (s.length > 16 ? s.slice(0, 15) + "…" : s);

/** A KPI value with its target comparison underneath. */
function TargetValue({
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
  if (value == null) return <>—</>;
  const ok = target != null ? (higherIsBetter ? value >= target : value <= target) : null;
  return (
    <>
      {ok == null ? (
        <>{value}{unit}</>
      ) : (
        <Pill tone={ok ? "success" : "danger"}>{value}{unit}</Pill>
      )}
      {target != null && (
        <div className="cell-sub">target {higherIsBetter ? "≥" : "≤"} {target}{unit}</div>
      )}
    </>
  );
}

type PeriodMode = "week" | "month" | "custom";

export default function Dashboard({ tab = "performance" }: { tab?: DashboardTab }) {
  const navigate = useNavigate();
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
  const [parts, setParts] = useState<PartUsageRow[]>([]);
  const [partsByEquip, setPartsByEquip] = useState<PartsByEquipmentRow[]>([]);
  const [drillEquip, setDrillEquip] = useState<{ id: number; name: string } | null>(null);
  const [drillParts, setDrillParts] = useState<PartUsageRow[]>([]);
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

  // The trend range FOLLOWS the period picker instead of owning a second filter:
  // a single week shows the surrounding quarter for context; a month/custom range
  // shows enough weeks to cover the whole span (min 8, max 52).
  const trendWeeks = useMemo(() => {
    if (periodMode === "week") return 12;
    if (periodMode === "month") return 12;
    if (dateFrom && dateTo) {
      const days = (new Date(dateTo).getTime() - new Date(dateFrom).getTime()) / 86400000;
      return Math.max(8, Math.min(52, Math.ceil(days / 7) + 4));
    }
    return 12;
  }, [periodMode, dateFrom, dateTo]);

  const periodPairs = JSON.stringify(period.pairs); // stable dep for useCallback

  const load = useCallback(() => {
    if (tab === "risk") return; // the Risk tab has its own data source
    if (!period.valid) {
      setSummary([]);
      setPareto([]);
      setFailures([]);
      setParts([]);
      setPartsByEquip([]);
      return;
    }
    setDrillEquip(null); // filters changed → drop any parts drill-down
    const scope = new URLSearchParams();
    if (projectId) scope.set("project_id", projectId);
    if (lineId) scope.set("line_id", lineId);
    const periodQS = new URLSearchParams(scope);
    for (const [k, v] of period.pairs) periodQS.set(k, v);

    const summaryParams = new URLSearchParams(periodQS);
    summaryParams.set("group_by", groupBy);
    if (equipmentId) summaryParams.set("equipment_id", equipmentId);

    // Parts usage honours the equipment filter too (unlike Pareto/failures).
    const partsParams = new URLSearchParams(periodQS);
    if (equipmentId) partsParams.set("equipment_id", equipmentId);

    const trendParams = new URLSearchParams(scope);
    if (equipmentId) trendParams.set("equipment_id", equipmentId);
    trendParams.set("weeks", String(trendWeeks));

    Promise.all([
      api.get<KpiRow[]>(`/api/kpi/summary?${summaryParams}`),
      api.get<ParetoRow[]>(`/api/kpi/pareto?${periodQS}`),
      api.get<TrendRow[]>(`/api/kpi/trend?${trendParams}`),
      api.get<FailureTypeRow[]>(`/api/kpi/failure-types?${periodQS}`),
      api.get<PartUsageRow[]>(`/api/kpi/parts?${partsParams}`),
      api.get<PartsByEquipmentRow[]>(`/api/kpi/parts-by-equipment?${periodQS}`),
    ])
      .then(([s, p, t, f, pu, pe]) => {
        setSummary(s);
        setPareto(p);
        setTrend(t);
        setFailures(f);
        setParts(pu);
        setPartsByEquip(pe);
        setError("");
      })
      .catch((e) => setError(e.message));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [tab, periodPairs, period.valid, groupBy, projectId, lineId, equipmentId, trendWeeks]);

  useEffect(load, [load]);

  // Drill-down: fetch the selected machine's part breakdown on demand (never
  // loads every part up front — that's the scale-safe part of this design).
  useEffect(() => {
    if (!drillEquip || !period.valid) { setDrillParts([]); return; }
    const p = new URLSearchParams();
    for (const [k, v] of period.pairs) p.set(k, v);
    p.set("equipment_id", String(drillEquip.id));
    api.get<PartUsageRow[]>(`/api/kpi/parts?${p}`).then(setDrillParts).catch(() => setDrillParts([]));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [drillEquip, periodPairs, period.valid]);

  const trendData = trend.map((t) => ({ ...t, week: `W${t.cw} · ${t.year}` }));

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

  const kpiColumns: Column<KpiRow>[] = [
    { key: "scope", header: groupBy, render: (r) => r.scope_name },
    { key: "interventions", header: "Interventions", align: "right", render: (r) => r.interventions },
    { key: "planned", header: "Planned h", align: "right", render: (r) => r.operating_hours },
    {
      key: "mttr",
      header: "MTTR (min)",
      align: "right",
      render: (r) => (
        <TargetValue value={r.mttr_minutes} target={r.mttr_target_minutes} higherIsBetter={false} unit="" />
      ),
    },
    {
      key: "mtbf",
      header: "MTBF (h)",
      align: "right",
      render: (r) => <TargetValue value={r.mtbf_hours} target={r.mtbf_target_hours} higherIsBetter unit="" />,
    },
    {
      key: "availability",
      header: "Availability",
      align: "right",
      render: (r) => (
        <TargetValue value={r.availability_pct} target={r.availability_target} higherIsBetter unit="%" />
      ),
    },
    { key: "downtime", header: "Downtime (h)", align: "right", render: (r) => r.downtime_hours },
    {
      key: "downtime_rate",
      header: "Downtime rate",
      align: "right",
      render: (r) => (
        <TargetValue
          value={r.downtime_rate_pct}
          target={r.downtime_rate_target}
          higherIsBetter={false}
          unit="%"
        />
      ),
    },
  ];

  return (
    <>
      <PageHeader
        title="Dashboard"
        subtitle={tab === "risk" ? "Failure risk, scored nightly per machine" : period.label}
        actions={
          tab === "performance" && (
            <>
              <Button icon="download" onClick={exportKpi}>KPI report</Button>
              <Button icon="download" onClick={exportInterventions}>Interventions</Button>
            </>
          )
        }
      />

      {/* Two faces of "where is the problem": Performance looks back, Risk looks
          ahead. A real route per tab keeps each shareable and back-button sane. */}
      <Segmented
        value={tab}
        options={TAB_OPTIONS}
        onChange={(v) => navigate(v === "risk" ? "/risk" : "/")}
        ariaLabel="Dashboard view"
      />

      {tab === "risk" && <Predictions embedded />}

      {tab === "performance" && (
        <>
          <FilterBar
        groups={[
          {
            label: "Time",
            controls: (
              <>
                <Select
                  label="Period"
                  value={periodMode}
                  onChange={(e) => setPeriodMode(e.target.value as PeriodMode)}
                >
                  <option value="week">By week</option>
                  <option value="month">By month</option>
                  <option value="custom">Custom range</option>
                </Select>
                {periodMode === "week" && (
                  <WeekPicker year={year} cw={cw} onChange={(v) => { setYear(v.year); setCw(v.cw); }} />
                )}
                {periodMode === "month" && (
                  <TextInput type="month" label="Month" value={month} onChange={(e) => setMonth(e.target.value)} />
                )}
                {periodMode === "custom" && (
                  <>
                    <TextInput type="date" label="From" value={dateFrom} onChange={(e) => setDateFrom(e.target.value)} />
                    <TextInput type="date" label="To" value={dateTo} onChange={(e) => setDateTo(e.target.value)} />
                  </>
                )}
              </>
            ),
          },
          {
            label: "Scope",
            controls: (
              <>
                <Select
                  label="Group by"
                  value={groupBy}
                  onChange={(e) => setGroupBy(e.target.value as typeof groupBy)}
                >
                  <option value="project">Project</option>
                  <option value="line">Line</option>
                  <option value="equipment">Equipment</option>
                </Select>
                <CascadeFilter value={scopeFilter} onChange={setScopeFilter} />
              </>
            ),
          },
        ]}
      />

      {error && <div className="error">{error}</div>}

      <div className="stat-grid cols-5">
        <StatCard label="Interventions" value={totalInterventions} caption="selected period" />
        <StatCard
          label="Availability"
          value={availability == null ? "—" : `${availability.toFixed(1)}%`}
          caption="vs planned time (approx.)"
        />
        <StatCard
          label="MTTR"
          value={weightedMttr == null ? "—" : `${weightedMttr.toFixed(0)} min`}
          caption="mean time to repair"
        />
        <StatCard
          label="MTBF"
          value={mtbf == null ? "—" : `${mtbf.toFixed(1)} h`}
          caption="mean time between failures"
        />
        <StatCard label="Downtime" value={`${totalDowntime.toFixed(1)} h`} caption="machine stopped" />
      </div>

      {totalInterventions === 0 ? (
        <Card>
          <EmptyState
            icon="📭"
            title="No interventions in this period"
            hint={
              periodMode === "week"
                ? "Try a previous week, or switch to By month / Custom range for a wider view."
                : "Try a different month or date range."
            }
            action={
              periodMode === "week" && (
                <Button
                  icon="chevronLeft"
                  onClick={() => {
                    const monday = isoWeekMonday(year, cw);
                    monday.setUTCDate(monday.getUTCDate() - 7);
                    const prev = isoWeek(monday);
                    setYear(prev.year);
                    setCw(prev.cw);
                  }}
                >
                  View previous week
                </Button>
              )
            }
          />
        </Card>
      ) : (
        <>
          <Card title={`KPIs per ${groupBy} — vs target`}>
            <DataTable
              columns={kpiColumns}
              rows={visibleRows}
              rowKey={(r) => `${r.scope_type}-${r.scope_id}`}
            />
            {hiddenCount > 0 && (
              <label className="checkbox-row" style={{ marginTop: "var(--space-3)" }}>
                <input type="checkbox" checked={showAll} onChange={(e) => setShowAll(e.target.checked)} />
                Show the {hiddenCount} {groupBy}(s) with no interventions this week
              </label>
            )}
          </Card>

          <div className="grid grid-2">
            <Card title="Pareto — downtime by machine" subtitle="Machines ranked by total hours stopped">
              <ResponsiveContainer width="100%" height={Math.max(220, Math.min(12, pareto.length) * 36 + 30)}>
                <BarChart data={pareto.slice(0, 12)} layout="vertical" margin={{ left: 24, bottom: 20 }}>
                  <CartesianGrid stroke={CHART.grid} horizontal={false} />
                  <XAxis type="number" stroke={CHART.axis} fontSize={12}
                    label={{ value: "Downtime (hours)", position: "insideBottom", offset: -8, fontSize: 12, fill: CHART.axis }} />
                  <YAxis type="category" dataKey="equipment_name" width={110} stroke={CHART.axis} fontSize={12} />
                  <Tooltip formatter={(v: number) => [`${v} h`, "Downtime"]} />
                  <Bar dataKey="downtime_hours" name="Downtime (h)" fill={CHART.series} radius={[0, 4, 4, 0]} barSize={16} />
                </BarChart>
              </ResponsiveContainer>
            </Card>

            <Card title="Most frequent failure types" subtitle="Failure categories by number of interventions">
              <ResponsiveContainer width="100%" height={Math.max(220, Math.min(12, failures.length) * 36 + 30)}>
                <BarChart data={failures.slice(0, 12)} layout="vertical" margin={{ left: 24, bottom: 20 }}>
                  <CartesianGrid stroke={CHART.grid} horizontal={false} />
                  <XAxis type="number" allowDecimals={false} stroke={CHART.axis} fontSize={12}
                    label={{ value: "Number of interventions", position: "insideBottom", offset: -8, fontSize: 12, fill: CHART.axis }} />
                  <YAxis type="category" dataKey="failure_type" width={110} stroke={CHART.axis} fontSize={12} />
                  <Tooltip formatter={(v: number, _n, item) => [`${v} interventions · ${item.payload.downtime_hours} h downtime`, ""]} />
                  <Bar dataKey="count" name="Interventions" fill={CHART.series} radius={[0, 4, 4, 0]} barSize={16} />
                </BarChart>
              </ResponsiveContainer>
            </Card>
          </div>

          {/* Spare-parts consumption, told as ONE master→detail story:
              LEFT  = machines ranked by how many parts they consume (max ~100 bars,
                      so it stays readable even with thousands of distinct parts).
              RIGHT = the parts themselves — all machines, or just the machine you click.
              A usage log, not stock levels. */}
          <Card
            title="Spare parts consumed"
            subtitle="Consumption logged against interventions — a usage log, not stock levels"
            actions={
              drillEquip && (
                <Button size="sm" icon="chevronLeft" onClick={() => setDrillEquip(null)}>
                  All machines
                </Button>
              )
            }
          >
            {partsByEquip.length === 0 ? (
              <EmptyState
                icon="🔩"
                title="No spare parts logged"
                hint="No spare parts were recorded on interventions in this period."
              />
            ) : (
              <div className="stack">
                <p className="note">
                  Left: which <strong>machines</strong> use the most spare parts. Right: which <strong>parts</strong> are used.
                  {drillEquip ? " Showing one machine — press “All machines” to reset." : " Click a machine to see only its parts."}
                </p>

                <div className="grid grid-2">
                  {/* MASTER: machines */}
                  <div className="stack-sm">
                    <h3>By machine <span className="muted">(quantity used)</span></h3>
                    <ResponsiveContainer width="100%" height={Math.max(200, Math.min(15, partsByEquip.length) * 32 + 24)}>
                      <BarChart data={partsByEquip.slice(0, 15)} layout="vertical" margin={{ left: 8, right: 36, bottom: 4 }}>
                        <CartesianGrid stroke={CHART.grid} horizontal={false} />
                        <XAxis type="number" stroke={CHART.axis} fontSize={12} hide />
                        <YAxis type="category" dataKey="equipment_name" width={120} stroke={CHART.axis} fontSize={12}
                          tickFormatter={shortLabel} />
                        <Tooltip formatter={(v: number, _n, item) =>
                          [`${v} parts used · ${item.payload.distinct_parts} distinct part(s) · ${item.payload.interventions} intervention(s)`, item.payload.equipment_name]} />
                        <Bar dataKey="total_quantity" radius={[0, 4, 4, 0]} barSize={16} cursor="pointer"
                          onClick={(d: { equipment_id: number; equipment_name: string }) =>
                            setDrillEquip((cur) => (cur?.id === d.equipment_id ? null : { id: d.equipment_id, name: d.equipment_name }))}>
                          <LabelList dataKey="total_quantity" position="right" fontSize={12} fill={CHART.axis} />
                          {partsByEquip.slice(0, 15).map((row) => (
                            <Cell key={row.equipment_id}
                              fill={!drillEquip || drillEquip.id === row.equipment_id ? CHART.series : CHART.seriesSoft} />
                          ))}
                        </Bar>
                      </BarChart>
                    </ResponsiveContainer>
                    <p className="muted" style={{ textAlign: "center" }}>
                      Top {Math.min(15, partsByEquip.length)}{partsByEquip.length > 15 ? ` of ${partsByEquip.length}` : ""} machines · click a bar to filter the right chart
                    </p>
                  </div>

                  {/* DETAIL: parts (all machines, or the selected one) */}
                  <div className="stack-sm">
                    <h3>
                      {drillEquip ? `Parts on ${drillEquip.name}` : "By part "}
                      {!drillEquip && <span className="muted">(all machines)</span>}
                    </h3>
                    {(() => {
                      const detail = drillEquip ? drillParts : parts;
                      if (drillEquip && drillParts.length === 0) return <p className="muted">Loading…</p>;
                      if (detail.length === 0) return <p className="muted">No parts recorded.</p>;
                      return (
                        <ResponsiveContainer width="100%" height={Math.max(200, Math.min(15, detail.length) * 32 + 24)}>
                          <BarChart data={detail.slice(0, 15)} layout="vertical" margin={{ left: 8, right: 36, bottom: 4 }}>
                            <CartesianGrid stroke={CHART.grid} horizontal={false} />
                            <XAxis type="number" stroke={CHART.axis} fontSize={12} hide />
                            <YAxis type="category" dataKey="part_name" width={120} stroke={CHART.axis} fontSize={12}
                              tickFormatter={shortLabel} />
                            <Tooltip formatter={(v: number, _n, item) =>
                              [`${v} used · in ${item.payload.interventions} intervention(s)`, item.payload.part_name]} />
                            <Bar dataKey="total_quantity" fill={CHART.series} radius={[0, 4, 4, 0]} barSize={16}>
                              <LabelList dataKey="total_quantity" position="right" fontSize={12} fill={CHART.axis} />
                            </Bar>
                          </BarChart>
                        </ResponsiveContainer>
                      );
                    })()}
                    <p className="muted" style={{ textAlign: "center" }}>
                      Bar length = total quantity of that part used {drillEquip ? "on this machine" : "across all machines"}
                    </p>
                  </div>
                </div>
              </div>
            )}
          </Card>
        </>
      )}

      {/* Trend: one measure per chart (never dual axes). It has NO control of its
          own — the range follows the period picker at the top of the page (a week
          selection shows the surrounding quarter; a month or custom range shows
          enough weeks to cover it), and it honours the same scope filter. */}
      <div className="stack-sm">
        <h2>{trendWeeks}-week trend</h2>
        <p className="muted">Follows the period and filters selected above · {period.label}</p>
      </div>
      <div className="grid grid-auto">
        <TrendChart title="Availability trend" unit="%" data={trendData} dataKey="availability_pct" domain={[0, 100]} />
        <TrendChart title="MTTR trend" unit="minutes" data={trendData} dataKey="mttr_minutes" />
        <TrendChart title="Downtime trend" unit="hours" data={trendData} dataKey="downtime_hours" />
      </div>
        </>
      )}
    </>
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
    <Card title={title}>
      <ResponsiveContainer width="100%" height={250}>
        <LineChart data={data} margin={{ top: 5, right: 12, bottom: 22, left: 4 }}>
          <CartesianGrid stroke={CHART.grid} vertical={false} />
          <XAxis dataKey="week" stroke={CHART.axis} fontSize={12}
            label={{ value: "Calendar week", position: "insideBottom", offset: -10, fontSize: 12, fill: CHART.axis }} />
          <YAxis stroke={CHART.axis} fontSize={12} domain={domain}
            label={{ value: unit, angle: -90, position: "insideLeft", fontSize: 12, fill: CHART.axis }} />
          <Tooltip />
          <Line type="monotone" name={unit} dataKey={dataKey} stroke={CHART.series} strokeWidth={2} dot={{ r: 3 }} />
        </LineChart>
      </ResponsiveContainer>
    </Card>
  );
}
