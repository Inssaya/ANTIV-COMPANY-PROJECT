// Built by Yassine Sinif - AI & Data Engineer Intern - Aptiv, Tangier
// Development period: 1 July 2026 - 21 August 2026

import { useCallback, useEffect, useState, type ReactNode } from "react";
import { api } from "../../api";
import MachineRiskDetail from "../../components/MachineRiskDetail";
import RiskCard from "../../components/RiskCard";
import type { DataOperation, PredictionConfig, PredictionList, RecomputeResult } from "../../types";
import { useI18n } from "../../i18n";
import { Button, PageHeader, Pill, StatCard } from "../../ui";

/**
 * Predictive Maintenance dashboard. Shows the ranked failure-risk list.
 * Everything operational is automated: scoring runs nightly, and the
 * backtest + train/challenge self-check runs weekly in the scheduler —
 * the last self-check result is surfaced as a one-line status. The only
 * manual action left is "Recompute now" (instant refresh after an import).
 */
export default function Predictions({
  embedded = false,
  leading,
}: {
  embedded?: boolean;
  /** The Dashboard's Performance/Risk switch — shares ONE row with Recompute
   *  instead of stacking as a second row (that stacking was the dead space). */
  leading?: ReactNode;
}) {
  const [list, setList] = useState<PredictionList | null>(null);
  const [config, setConfig] = useState<PredictionConfig | null>(null);
  const [selected, setSelected] = useState<number | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [lastCheck, setLastCheck] = useState<DataOperation | null>(null);
  const { t } = useI18n();

  const loadList = useCallback(() => {
    api.get<PredictionList>("/api/predictions").then(setList).catch((e) => setError(e.message));
  }, []);

  useEffect(() => {
    loadList();
    api.get<PredictionConfig>("/api/predictions/config").then(setConfig).catch(() => {});
    // Last automated weekly self-check (backtest + train), from the operations trace.
    api
      .get<DataOperation[]>("/api/data/operations?action=ml&limit=1")
      .then((ops) => setLastCheck(ops[0] ?? null))
      .catch(() => {});
  }, [loadList]);

  const recompute = async () => {
    setBusy(true);
    setError("");
    setNotice("");
    try {
      const r = await api.post<RecomputeResult>("/api/predictions/recompute", {});
      loadList();
      setNotice(`Scored ${r.machines_scored} machines · ${r.red} red, ${r.orange} orange, ${r.green} green.`);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  };

  return (
    <>
      {!embedded && (
        <PageHeader
          subtitle="Failure risk scored nightly per machine · High = act now, Medium = watch, Low = healthy"
          actions={
            <Button variant="primary" icon="refresh" onClick={recompute} disabled={busy}>
              {busy ? t("risk.scoring") : t("risk.recompute")}
            </Button>
          }
        />
      )}

      {error && <div className="error">{error}</div>}
      {notice && <p className="note brand">{notice}</p>}

      {/* NO toolbar row — the tile row IS the first row of the page. */}
      {list && list.total > 0 && (
        <div className="stat-grid cols-4">
          <StatCard label={t("risk.machinesScored")} value={list.total} caption={t("risk.activeMachines")} />
          <StatCard
            label={t("risk.high")}
            value={list.red}
            status={<Pill tone="danger">{t("risk.actThisWeek")}</Pill>}
          />
          <StatCard
            label={t("risk.medium")}
            value={list.orange}
            status={<Pill tone="warning">{t("risk.keepWatching")}</Pill>}
          />
          <StatCard label={t("risk.low")} value={list.green} status={<Pill tone="success">{t("risk.healthy")}</Pill>} />
        </div>
      )}

      {/* Controls live in the table card's head — attached to the object they
          act on (the switch changes this view, Recompute rescores this table). */}
      {list && (
        <RiskCard
          data={list}
          onSelect={(r) => setSelected(r.equipment_id)}
          actions={
            embedded && (
              <>
                {leading}
                <Button variant="primary" icon="refresh" onClick={recompute} disabled={busy}>
                  {busy ? t("risk.scoring") : t("risk.recompute")}
                </Button>
              </>
            )
          }
        />
      )}

      {/* One-line automation status — the pipeline maintains itself. */}
      <p className="muted" style={{ textAlign: "center" }}>
        Method:{" "}
        <strong className="strong">
          {config?.champion_name && config.champion_available ? "machine-learning model" : "statistical (MTBF/Weibull)"}
        </strong>
        {" · "}looks {config?.horizon_days ?? 7} days ahead · re-scored nightly, self-checked weekly
        {lastCheck && (
          <>
            <br />
            Last self-check {new Date(lastCheck.created_at).toLocaleDateString()}: {lastCheck.summary}
          </>
        )}
      </p>
      {config?.champion_name && !config.champion_available && (
        <p className="error" style={{ textAlign: "center", fontSize: 13 }}>
          {config.champion_name} is registered as champion but its model file is missing on this
          host — scoring has safely fallen back to the statistical method. This is expected after a
          redeploy on a host with no persistent storage for trained models; retrain to restore it
          (Predictions → Train / challenge Level 2), or wait for Sunday's automatic self-check.
        </p>
      )}

      {selected != null && <MachineRiskDetail equipmentId={selected} onClose={() => setSelected(null)} />}
    </>
  );
}
