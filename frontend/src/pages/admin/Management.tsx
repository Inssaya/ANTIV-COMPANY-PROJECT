import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../../api";
import type { BackupFile, DataOperation, Equipment, KpiTarget, Line, Project, User } from "../../types";
import { Icon, PageHeader } from "../../ui";
import { MGMT_SECTIONS } from "./ManagementSection";
import { formatLocal } from "../../util";

/**
 * Management hub. Three cards — Plant, Users, Data — each a live summary of the
 * section it opens, so the questions people usually come here to answer ("did
 * the backup run?", "how many active users?", "any line without a target?") are
 * answered before a single click. A thin alert strip appears only when something
 * actually needs attention.
 */

interface Counts {
  projects: number;
  lines: number;
  activeEquip: number;
  inactiveEquip: number;
  targets: number;
  linesWithoutTarget: number;
  users: number;
  admins: number;
  inactiveUsers: number;
  lastBackup: BackupFile | null;
  backupStale: boolean;
  lastOp: DataOperation | null;
  opsThisMonth: number;
}

export default function Management() {
  const [c, setC] = useState<Counts | null>(null);

  useEffect(() => {
    Promise.all([
      api.get<Project[]>("/api/catalogue/projects").catch(() => [] as Project[]),
      api.get<Line[]>("/api/catalogue/lines").catch(() => [] as Line[]),
      api.get<Equipment[]>("/api/catalogue/equipment?include_inactive=true").catch(() => [] as Equipment[]),
      api.get<KpiTarget[]>("/api/kpi/targets").catch(() => [] as KpiTarget[]),
      api.get<User[]>("/api/users").catch(() => [] as User[]),
      api.get<BackupFile[]>("/api/data/backups").catch(() => [] as BackupFile[]),
      api.get<DataOperation[]>("/api/data/operations?limit=200").catch(() => [] as DataOperation[]),
    ]).then(([projects, lines, equipment, targets, users, backups, ops]) => {
      const activeEquip = equipment.filter((e) => e.is_active).length;
      const linesWithTarget = new Set(
        targets.filter((t) => t.scope_type === "line").map((t) => t.scope_id),
      );
      const lastBackup = backups[0] ?? null;
      const backupStale =
        !lastBackup || Date.now() - new Date(lastBackup.created_at).getTime() > 26 * 3600 * 1000;
      const now = new Date();
      const opsThisMonth = ops.filter((o) => {
        const d = new Date(o.created_at);
        return d.getFullYear() === now.getFullYear() && d.getMonth() === now.getMonth();
      }).length;
      setC({
        projects: projects.length,
        lines: lines.length,
        activeEquip,
        inactiveEquip: equipment.length - activeEquip,
        targets: targets.length,
        linesWithoutTarget: lines.filter((l) => !linesWithTarget.has(l.id)).length,
        users: users.filter((u) => u.is_active).length,
        admins: users.filter((u) => u.is_active && u.role === "admin").length,
        inactiveUsers: users.filter((u) => !u.is_active).length,
        lastBackup,
        backupStale,
        lastOp: ops[0] ?? null,
        opsThisMonth,
      });
    });
  }, []);

  const alerts: string[] = [];
  if (c?.backupStale) alerts.push("No database backup in the last 26 hours — check the backup service.");
  if (c && c.linesWithoutTarget > 0)
    alerts.push(
      `${c.linesWithoutTarget} production line${c.linesWithoutTarget > 1 ? "s have" : " has"} no KPI target set.`,
    );

  return (
    <>
      <PageHeader title="Management" subtitle="Plant catalogue, users and data — pick a section" />

      {alerts.length > 0 && (
        <div className="mgmt-alert">
          <Icon name="bell" size={16} />
          <div>
            {alerts.map((a) => (
              <div key={a}>{a}</div>
            ))}
          </div>
        </div>
      )}

      <div className="mgmt-hub">
        {MGMT_SECTIONS.map((s) => (
          <Link key={s.key} to={s.to} className="mgmt-hub-card card">
            <div className="mgmt-hub-head">
              <span className="mgmt-hub-icon" aria-hidden><Icon name={s.icon} /></span>
              <h2>{s.label}</h2>
              <Icon name="chevronRight" size={18} />
            </div>
            <p className="muted">{s.blurb}</p>
            <div className="mgmt-hub-stats">
              {!c && <span className="muted">Loading…</span>}
              {s.key === "plant" && c && (
                <>
                  <Stat n={c.projects} label="projects" />
                  <Stat n={c.lines} label="lines" />
                  <Stat n={c.activeEquip} label="machines" />
                  <Stat n={c.targets} label="targets" />
                  {c.inactiveEquip > 0 && <Stat n={c.inactiveEquip} label="retired" muted />}
                </>
              )}
              {s.key === "users" && c && (
                <>
                  <Stat n={c.users} label="active" />
                  <Stat n={c.admins} label="admins" />
                  {c.inactiveUsers > 0 && <Stat n={c.inactiveUsers} label="inactive" muted />}
                </>
              )}
              {s.key === "data" && c && (
                <>
                  <div className={"mgmt-line" + (c.backupStale ? " bad" : " ok")}>
                    {c.backupStale ? "⚠ backup overdue" : "✓ backup"}{" "}
                    {c.lastBackup && <span className="muted">{formatLocal(c.lastBackup.created_at)}</span>}
                  </div>
                  {c.lastOp && (
                    <div className="mgmt-line muted">
                      last: {c.lastOp.action} · {c.lastOp.category}
                    </div>
                  )}
                  <Stat n={c.opsThisMonth} label="operations this month" />
                </>
              )}
            </div>
          </Link>
        ))}
      </div>
    </>
  );
}

function Stat({ n, label, muted }: { n: number; label: string; muted?: boolean }) {
  return (
    <span className={"mgmt-stat" + (muted ? " muted" : "")}>
      <span className="mgmt-stat-n num">{n}</span> {label}
    </span>
  );
}
