// Built by Yassine Sinif - AI & Data Engineer Intern - Aptiv, Tangier
// Development period: 1 July 2026 - 21 August 2026

import type { ReactNode } from "react";

export interface FilterGroup {
  /** Group label, e.g. "Time" or "Scope" — gives the controls a visual grouping. Omit to show the controls unlabeled. */
  label?: string;
  controls: ReactNode;
}

/**
 * Filter console. Related controls are grouped under mono micro-labels.
 * `trailing` floats extra controls (a view switch, say) at the row's end —
 * so the console is the page's single top strip, with no separate toolbar.
 */
export default function FilterBar({ groups, trailing }: { groups: FilterGroup[]; trailing?: ReactNode }) {
  return (
    <div className="card pad-sm">
      <div className="filter-groups">
        {groups.map((g, i) => (
          <div className="filter-group" key={i}>
            {g.label && <span className="filter-group-label">{g.label}</span>}
            <div className="filter-controls">{g.controls}</div>
          </div>
        ))}
        {trailing && <div className="filter-trailing">{trailing}</div>}
      </div>
    </div>
  );
}
