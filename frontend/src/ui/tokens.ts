/**
 * Bridge between the CSS token layer and the libraries that need real colour
 * values in JS (recharts takes props, not classes). Values are read from the
 * `:root` custom properties at startup, so `styles.css` stays the single
 * source of truth and no component hardcodes a hex.
 */
const read = (name: string, fallback: string): string => {
  if (typeof window === "undefined") return fallback;
  const v = getComputedStyle(document.documentElement).getPropertyValue(name).trim();
  return v || fallback;
};

export const CHART = {
  /** Primary series — the one blue, used for data-viz. */
  series: read("--brand-600", "#2563eb"),
  /** Secondary / de-emphasised series: never the same blue at full strength. */
  seriesSoft: read("--brand-200", "#bfd3ff"),
  grid: read("--border", "#e5e7eb"),
  axis: read("--text-muted", "#6b7280"),
  danger: read("--danger-600", "#dc2626"),
  warning: read("--warning-600", "#d97706"),
  success: read("--success-600", "#16a34a"),
};
