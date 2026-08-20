// Built by Yassine Sinif - AI & Data Engineer Intern - Aptiv, Tangier
// Development period: 1 July 2026 - 21 August 2026

import type { ReactNode } from "react";

export interface SegmentedOption<T extends string> {
  value: T;
  label: ReactNode;
}

/**
 * Compact segmented switch (Corrective / Preventive, tab strips). Sized to its
 * content so it reads as a switch rather than a full-width slab. The active
 * option lifts on a surface fill — solid brand stays reserved for primary
 * actions, so colour keeps its hierarchy.
 */
export default function Segmented<T extends string>({
  value,
  options,
  onChange,
  ariaLabel,
  size = "sm",
}: {
  value: T;
  options: SegmentedOption<T>[];
  onChange: (v: T) => void;
  ariaLabel?: string;
  size?: "sm" | "lg";
}) {
  return (
    <div className={`segmented${size === "lg" ? " lg" : ""}`} role="group" aria-label={ariaLabel}>
      {options.map((o) => (
        <button
          key={o.value}
          type="button"
          className={"segmented-option" + (o.value === value ? " active" : "")}
          aria-pressed={o.value === value}
          onClick={() => onChange(o.value)}
        >
          {o.label}
        </button>
      ))}
    </div>
  );
}
