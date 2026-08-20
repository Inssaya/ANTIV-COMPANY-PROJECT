// Built by Yassine Sinif - AI & Data Engineer Intern - Aptiv, Tangier
// Development period: 1 July 2026 - 21 August 2026

import type { PredictionList, PredictionRow, RiskLevel } from "../types";
import { useI18n } from "../i18n";
import { Card, DataTable, EmptyState, Icon, Pill, ProgressBar, type Column, type Tone } from "../ui";
import { formatLocal } from "../util";

const LEVEL_LABEL: Record<RiskLevel, "risk.high" | "risk.medium" | "risk.low"> = {
  red: "risk.high",
  orange: "risk.medium",
  green: "risk.low",
};

/** Risk bands map onto the semantic tones — status colour lives only here. */
export const LEVEL_TONE: Record<RiskLevel, Tone> = {
  red: "danger",
  orange: "warning",
  green: "success",
};

/** A score bar coloured by risk band (0..1). The % lives in its tooltip — the
 *  band Pill already names the level, so a third read-out would be redundant. */
export function ScoreBar({ score, level }: { score: number; level: RiskLevel }) {
  return <ProgressBar value={score} tone={LEVEL_TONE[level]} label="Failure risk score" />;
}

export function RiskBadge({ level }: { level: RiskLevel }) {
  const { t } = useI18n();
  return <Pill tone={LEVEL_TONE[level]}>{t(LEVEL_LABEL[level])}</Pill>;
}

/**
 * Ranked, colour-coded risk list — the heart of the predictive dashboard (FR-04).
 * Machines are ordered highest-risk-first; clicking a row opens the detail view.
 */
export default function RiskCard({
  data,
  onSelect,
  actions,
}: {
  data: PredictionList;
  onSelect: (row: PredictionRow) => void;
  /** Controls that act on this table (view switch, Recompute) — they live in
   *  the card head, attached to the object they operate on, never floating. */
  actions?: React.ReactNode;
}) {
  const { t } = useI18n();
  if (data.total === 0) {
    return (
      <Card actions={actions}>
        <EmptyState
          icon={<Icon name="pulse" size={30} />}
          title={t("risk.noPredictions")}
          hint="Generate synthetic data (or import real history), then press “Recompute now”."
        />
      </Card>
    );
  }

  const columns: Column<PredictionRow>[] = [
    { key: "rank", header: "#", align: "right", width: "56px", render: (_r, i) => i + 1 },
    { key: "machine", header: t("common.machine"), render: (r) => r.equipment_name },
    { key: "line", header: t("common.line"), render: (r) => r.line_name },
    { key: "risk", header: t("board.failureRisk"), render: (r) => <RiskBadge level={r.risk_level} /> },
    {
      key: "score",
      header: t("risk.score"),
      width: "160px",
      render: (r) => <ScoreBar score={r.score} level={r.risk_level} />,
    },
    { key: "mtbf", header: "MTBF", align: "right", render: (r) => (r.mtbf_days != null ? `${r.mtbf_days} d` : "—") },
    {
      key: "since",
      header: t("risk.sinceLast"),
      align: "right",
      render: (r) => (r.days_since_last_failure != null ? `${r.days_since_last_failure} d` : "—"),
    },
    { key: "factor", header: t("risk.topFactor"), render: (r) => r.top_factors[0]?.factor ?? "—" },
  ];

  return (
    <Card
      title={t("risk.title", { n: data.horizon_days })}
      subtitle={`Last run ${formatLocal(data.run_date)} · model ${data.model_version ?? "—"} · click a machine to see why it is flagged`}
      actions={actions}
    >
      <DataTable
        columns={columns}
        rows={data.predictions}
        rowKey={(r) => r.equipment_id}
        onRowClick={onSelect}
        rowTone={(r) => LEVEL_TONE[r.risk_level]}
        stickyHeader
      />
    </Card>
  );
}
