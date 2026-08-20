// Built by Yassine Sinif - AI & Data Engineer Intern - Aptiv, Tangier
// Development period: 1 July 2026 - 21 August 2026

import type { Tone } from "./Pill";

/**
 * Proportion bar. `value` is 0..1. The numeric read-out is optional: where a
 * Pill already names the band, the bar + tooltip carry the magnitude and the
 * percentage would be a third encoding of the same variable.
 */
export default function ProgressBar({
  value,
  tone = "brand",
  showValue = false,
  label,
}: {
  value: number;
  tone?: Tone;
  showValue?: boolean;
  label?: string;
}) {
  const pct = Math.round(Math.min(1, Math.max(0, value)) * 100);
  return (
    <div className="progress-row">
      <div
        className="progress"
        role="progressbar"
        aria-valuenow={pct}
        aria-valuemin={0}
        aria-valuemax={100}
        aria-label={label}
        title={`${pct}%`}
      >
        <span className={`progress-fill tone-${tone}`} style={{ width: `${pct}%` }} />
      </div>
      {showValue && <span className="progress-value">{pct}%</span>}
    </div>
  );
}
