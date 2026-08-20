// Built by Yassine Sinif - AI & Data Engineer Intern - Aptiv, Tangier
// Development period: 1 July 2026 - 21 August 2026

import type { ReactNode } from "react";
import type { Tone } from "./Pill";

export interface Column<T> {
  key: string;
  header: ReactNode;
  /** Numeric/duration columns pass "right" — alignment is a column decision, never a per-cell class. */
  align?: "left" | "right" | "center";
  sortable?: boolean;
  width?: string;
  /** Let this cell's text wrap (default: nowrap, table scrolls instead). */
  wrap?: boolean;
  render: (row: T, index: number) => ReactNode;
}

interface DataTableProps<T> {
  columns: Column<T>[];
  rows: T[];
  rowKey: (row: T, index: number) => string | number;
  sort?: { key: string; asc: boolean };
  onSort?: (key: string) => void;
  onRowClick?: (row: T) => void;
  /** Severity rail tone per row, drawn as an inset rail on the first cell. */
  rowTone?: (row: T) => Tone | undefined;
  stickyHeader?: boolean;
  /** Pin the first column while the rest scrolls horizontally (< md). */
  stickyFirstColumn?: boolean;
  empty?: ReactNode;
}

const RAIL_TONES: Partial<Record<Tone, string>> = {
  danger: "tone-danger",
  warning: "tone-warning",
  success: "tone-success",
};

/**
 * The only table. Numbers are tabular everywhere; alignment comes from
 * `Column.align`; the whole table scrolls inside its container so the page
 * never scrolls sideways.
 */
export default function DataTable<T>({
  columns,
  rows,
  rowKey,
  sort,
  onSort,
  onRowClick,
  rowTone,
  stickyHeader = false,
  stickyFirstColumn = true,
  empty,
}: DataTableProps<T>) {
  if (rows.length === 0 && empty) return <>{empty}</>;

  const tableCls = [
    "data-table",
    stickyHeader && "sticky-head",
    stickyFirstColumn && "sticky-first",
  ]
    .filter(Boolean)
    .join(" ");

  const alignCls = (c: Column<T>) => (c.align && c.align !== "left" ? `align-${c.align}` : "");

  return (
    <div className="table-scroll">
      <table className={tableCls}>
        <thead>
          <tr>
            {columns.map((c) => {
              const sortable = Boolean(c.sortable && onSort);
              return (
                <th
                  key={c.key}
                  style={c.width ? { width: c.width } : undefined}
                  className={[alignCls(c), sortable && "sortable"].filter(Boolean).join(" ")}
                  onClick={sortable ? () => onSort!(c.key) : undefined}
                  aria-sort={
                    sort?.key === c.key ? (sort.asc ? "ascending" : "descending") : undefined
                  }
                >
                  {c.header}
                  {sort?.key === c.key && <span className="sort-caret">{sort.asc ? "▲" : "▼"}</span>}
                </th>
              );
            })}
          </tr>
        </thead>
        <tbody>
          {rows.map((row, i) => {
            const tone = rowTone?.(row);
            const rail = tone ? RAIL_TONES[tone] : undefined;
            return (
              <tr
                key={rowKey(row, i)}
                className={onRowClick ? "clickable" : undefined}
                onClick={onRowClick ? () => onRowClick(row) : undefined}
              >
                {columns.map((c, ci) => (
                  <td
                    key={c.key}
                    className={[alignCls(c), c.wrap && "wrap", ci === 0 && rail && "has-rail"]
                      .filter(Boolean)
                      .join(" ")}
                  >
                    {ci === 0 && rail && <span className={`severity-rail ${rail}`} aria-hidden />}
                    {c.render(row, i)}
                  </td>
                ))}
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
