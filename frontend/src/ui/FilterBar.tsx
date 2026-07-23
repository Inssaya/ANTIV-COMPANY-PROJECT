import type { ReactNode } from "react";

export interface FilterGroup {
  /** Group label, e.g. "Time" or "Scope" — gives the controls a visual grouping. */
  label: string;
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
        {groups.map((g) => (
          <div className="filter-group" key={g.label}>
            <span className="filter-group-label">{g.label}</span>
            <div className="filter-controls">{g.controls}</div>
          </div>
        ))}
        {trailing && <div className="filter-trailing">{trailing}</div>}
      </div>
    </div>
  );
}
