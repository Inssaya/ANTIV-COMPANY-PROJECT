import type { ReactNode } from "react";

export interface FilterGroup {
  /** Group label, e.g. "Time" or "Scope" — gives the controls a visual grouping. */
  label: string;
  controls: ReactNode;
}

/**
 * Filter card. Controls sit in an auto-fit grid so widths are even at every
 * breakpoint, and related controls are grouped under a labelled heading
 * instead of running together in one flat row.
 */
export default function FilterBar({ groups }: { groups: FilterGroup[] }) {
  return (
    <div className="card pad-sm">
      <div className="filter-bar">
        <div className="filter-groups">
          {groups.map((g) => (
            <div className="filter-group" key={g.label}>
              <span className="filter-group-label">{g.label}</span>
              <div className="filter-controls">{g.controls}</div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
