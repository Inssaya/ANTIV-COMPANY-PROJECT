// Built by Yassine Sinif - AI & Data Engineer Intern - Aptiv, Tangier
// Development period: 1 July 2026 - 21 August 2026

import type { ReactNode } from "react";

interface StatCardProps {
  label: ReactNode;
  value: ReactNode;
  caption?: ReactNode;
  /** Optional status chip shown in the caption slot (a Pill, never a coloured number). */
  status?: ReactNode;
}

/** KPI tile: label → value → caption, each one --space-1 apart so the number is the hero. */
export default function StatCard({ label, value, caption, status }: StatCardProps) {
  return (
    <div className="stat-card">
      <div className="stat-label">{label}</div>
      <div className="stat-value">{value}</div>
      {(caption || status) && (
        <div className="stat-caption">
          {status}
          {caption}
        </div>
      )}
    </div>
  );
}
