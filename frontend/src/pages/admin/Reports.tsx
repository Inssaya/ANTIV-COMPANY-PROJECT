// Built by Yassine Sinif - AI & Data Engineer Intern - Aptiv, Tangier
// Development period: 1 July 2026 - 21 August 2026

import { useCallback, useEffect, useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  LabelList,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { api } from "../../api";
import { LEVEL_TONE } from "../../components/RiskCard";
import { useI18n } from "../../i18n";
import type { AiReportFull, AiReportSummary, ReportChart } from "../../types";
import {
  Button,
  Card,
  CHART,
  DataTable,
  EmptyState,
  Icon,
  PageHeader,
  Pill,
  StatCard,
  type Column,
} from "../../ui";

const shortLabel = (s: string) => (s.length > 16 ? s.slice(0, 15) + "…" : s);

/**
 * Weekly AI reports. Every figure and chart comes from the report's `data`
 * blob, computed by the platform's own tools when the report was generated —
 * the AI wrote only the prose. Generated automatically every Monday; the
 * buttons here exist for the first run and for regenerating after imports.
 */

/** Render one tool-generated chart payload. The report stores DATA, not
 * pictures, so charts stay interactive and always match the stored numbers. */
function ChartBlock({ chart }: { chart: ReportChart }) {
  if (!chart.data.length) return null;
  if (chart.kind === "line") {
    return (
      <Card title={chart.title}>
        <ResponsiveContainer width="100%" height={220}>
          <LineChart data={chart.data} margin={{ top: 5, right: 12, bottom: 4, left: 4 }}>
            <CartesianGrid stroke={CHART.grid} vertical={false} />
            <XAxis dataKey={chart.x_key} stroke={CHART.axis} fontSize={11} />
            <YAxis stroke={CHART.axis} fontSize={11}
              label={{ value: chart.unit, angle: -90, position: "insideLeft", fontSize: 11, fill: CHART.axis }} />
            <Tooltip />
            <Line type="monotone" dataKey={chart.value_key} name={chart.unit || chart.title}
              stroke={CHART.series} strokeWidth={2} dot={{ r: 2.5 }} />
          </LineChart>
        </ResponsiveContainer>
      </Card>
    );
  }
  const rows = chart.data.slice(0, 10);
  return (
    <Card title={chart.title}>
      <ResponsiveContainer width="100%" height={Math.max(180, rows.length * 30 + 24)}>
        <BarChart data={rows} layout="vertical" margin={{ left: 8, right: 36, bottom: 4 }}>
          <CartesianGrid stroke={CHART.grid} horizontal={false} />
          <XAxis type="number" hide />
          <YAxis type="category" dataKey={chart.x_key} width={115} stroke={CHART.axis} fontSize={11}
            tickFormatter={(v: string) => shortLabel(String(v))} />
          <Tooltip />
          <Bar dataKey={chart.value_key} fill={CHART.series} radius={[0, 4, 4, 0]} barSize={14}>
            <LabelList dataKey={chart.value_key} position="right" fontSize={11} fill={CHART.axis} />
          </Bar>
        </BarChart>
      </ResponsiveContainer>
    </Card>
  );
}

function NarrativeList({ title, items }: { title: string; items?: string[] }) {
  if (!items?.length) return null;
  return (
    <div className="stack-sm">
      <h3>{title}</h3>
      <ul className="bullet-list">
        {items.map((s, i) => <li key={i}>{s}</li>)}
      </ul>
    </div>
  );
}

type ProjectRow = AiReportFull["data"]["per_project"][number];

function ReportDetail({ id, onBack }: { id: number; onBack: () => void }) {
  const { t } = useI18n();
  const [report, setReport] = useState<AiReportFull | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    api.get<AiReportFull>(`/api/reports/${id}`).then(setReport).catch((e) => setError(e.message));
  }, [id]);

  if (error) return <div className="error">{error}</div>;
  if (!report) return <p className="muted">Loading report…</p>;

  const d = report.data;
  const n = report.narrative;
  const risks = d.current_risks?.top_risks ?? [];

  const projectColumns: Column<ProjectRow>[] = [
    { key: "project", header: "Project", render: (r) => r.scope_name },
    { key: "interventions", header: "Interventions", align: "right", render: (r) => r.interventions },
    { key: "mttr", header: "MTTR (min)", align: "right", render: (r) => r.mttr_minutes ?? "—" },
    {
      key: "availability",
      header: "Availability",
      align: "right",
      render: (r) => (r.availability_pct == null ? "—" : `${r.availability_pct}%`),
    },
    { key: "downtime", header: "Downtime (h)", align: "right", render: (r) => r.downtime_hours },
  ];

  return (
    <>
      <div className="toolbar" style={{ justifyContent: "space-between" }}>
        <span className="badge-cluster">
          <Pill tone="brand">{t("reports.week", { cw: report.cw, year: report.year })}</Pill>
          <span className="muted">
            generated {new Date(report.created_at).toLocaleString()}
            {report.status === "complete" ? ` · narrative by ${report.model}` : " · data only"}
          </span>
        </span>
        <span className="row">
          <Button
            variant="primary"
            icon="download"
            onClick={() => api.download(`/api/reports/${id}/pdf`, `weekly-report-${report.year}-W${String(report.cw).padStart(2, "0")}.pdf`)}
          >
            {t("reports.downloadPdf")}
          </Button>
          <Button icon="chevronLeft" onClick={onBack}>{t("reports.allReports")}</Button>
        </span>
      </div>

      {/* Headline numbers — straight from the data blob. */}
      <div className="stat-grid cols-4">
        <StatCard
          label="Interventions"
          value={d.overall.interventions}
          caption={
            d.delta.interventions === 0
              ? "same as previous week"
              : d.delta.interventions > 0
                ? `▲ ${d.delta.interventions} vs previous week`
                : `▼ ${-d.delta.interventions} vs previous week`
          }
        />
        <StatCard
          label="Downtime"
          value={`${d.overall.downtime_hours} h`}
          caption={
            d.delta.downtime_hours === 0
              ? "same as previous week"
              : d.delta.downtime_hours > 0
                ? `▲ ${d.delta.downtime_hours} h worse`
                : `▼ ${-d.delta.downtime_hours} h better`
          }
        />
        <StatCard
          label="Availability"
          value={d.overall.availability_pct == null ? "—" : `${d.overall.availability_pct}%`}
          caption="vs planned time"
        />
        <StatCard
          label="MTTR"
          value={d.overall.mttr_minutes == null ? "—" : `${d.overall.mttr_minutes} min`}
          caption="mean time to repair"
        />
      </div>

      {/* AI narrative (prose only — the numbers around it come from the data). */}
      {(n.executive_summary || n.highlights?.length || n.concerns?.length || n.recommendations?.length) && (
        <Card title="Summary" subtitle="Written by the AI around the figures above">
          <div className="stack">
            {n.executive_summary && <p>{n.executive_summary}</p>}
            <NarrativeList title={t("reports.wentWell")} items={n.highlights} />
            <NarrativeList title={t("reports.needsAttention")} items={n.concerns} />
            <NarrativeList title={t("reports.recommended")} items={n.recommendations} />
          </div>
        </Card>
      )}

      {/* Tool-generated charts. */}
      <div className="grid grid-2">
        {d.charts.map((c) => <ChartBlock key={c.id} chart={c} />)}
      </div>

      {/* Per-project table. */}
      {d.per_project.length > 0 && (
        <Card title={t("reports.perProject")}>
          <DataTable columns={projectColumns} rows={d.per_project} rowKey={(r) => r.scope_id} />
        </Card>
      )}

      {/* Current risk watchlist at generation time. */}
      {risks.length > 0 && (
        <Card title="Machines to watch" subtitle="Risk ranking when the report was generated">
          <div className="row">
            {risks.map((r, i) => (
              <Pill key={i} tone={LEVEL_TONE[r.risk_level as keyof typeof LEVEL_TONE] ?? "neutral"}>
                {r.equipment_name} · {(r.score * 100).toFixed(0)}%
              </Pill>
            ))}
          </div>
        </Card>
      )}
    </>
  );
}

export default function Reports() {
  const { t } = useI18n();
  const [reports, setReports] = useState<AiReportSummary[]>([]);
  const [openId, setOpenId] = useState<number | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const load = useCallback(() => {
    api.get<AiReportSummary[]>("/api/reports").then(setReports).catch((e) => setError(e.message));
  }, []);
  useEffect(load, [load]);

  const generate = async () => {
    setBusy(true);
    setError("");
    try {
      const r = await api.post<AiReportFull>("/api/reports/generate", {});
      load();
      setOpenId(r.id);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Generation failed");
    } finally {
      setBusy(false);
    }
  };

  if (openId != null) return <ReportDetail id={openId} onBack={() => { setOpenId(null); load(); }} />;

  return (
    <>
      <PageHeader
        subtitle="Generated every Monday for the week that ended — data computed by the platform's tools, narrative by the AI"
        actions={
          <Button variant="primary" icon="spark" onClick={generate} disabled={busy}>
            {busy ? t("reports.generating") : t("reports.generate")}
          </Button>
        }
      />

      {error && <div className="error">{error}</div>}

      {reports.length === 0 ? (
        <Card>
          <EmptyState
            icon={<Icon name="doc" size={30} />}
            title={t("reports.none")}
            hint="The first report appears automatically next Monday — or press “Generate for last week” now."
          />
        </Card>
      ) : (
        <div className="grid grid-tiles">
          {/* Each card is a div rather than a button: it is clickable, but it
              carries its own Download action and a button cannot nest one. */}
          {reports.map((r) => (
            <div
              key={r.id}
              className="report-card card"
              role="button"
              tabIndex={0}
              onClick={() => setOpenId(r.id)}
              onKeyDown={(e) => {
                if (e.key === "Enter" || e.key === " ") {
                  e.preventDefault();
                  setOpenId(r.id);
                }
              }}
            >
              <div className="card-head">
                <div className="card-head-text">
                  <h2>{t("reports.week", { cw: r.cw, year: r.year })}</h2>
                </div>
                <div className="card-head-actions">
                  <Pill tone={r.status === "complete" ? "success" : "neutral"}>
                    {r.status === "complete" ? t("reports.aiNarrative") : t("reports.dataOnly")}
                  </Pill>
                </div>
              </div>
              <p className="muted">
                {r.period_start} → {r.period_end}
                <br />generated {new Date(r.created_at).toLocaleDateString()}
              </p>
              <div className="row" onClick={(e) => e.stopPropagation()}>
                <Button
                  size="sm"
                  icon="download"
                  onClick={() =>
                    api.download(
                      `/api/reports/${r.id}/pdf`,
                      `weekly-report-${r.year}-W${String(r.cw).padStart(2, "0")}.pdf`,
                    )
                  }
                >
                  {t("reports.downloadPdf")}
                </Button>
              </div>
            </div>
          ))}
        </div>
      )}
    </>
  );
}
