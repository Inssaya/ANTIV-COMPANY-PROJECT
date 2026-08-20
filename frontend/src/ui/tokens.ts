// Built by Yassine Sinif - AI & Data Engineer Intern - Aptiv, Tangier
// Development period: 1 July 2026 - 21 August 2026

/**
 * Bridge between the CSS token layer and libraries that need real colour
 * values in JS (recharts takes props, not classes). Every property is a live
 * getter that reads the current custom property off :root — so a theme flip
 * retints charts on the next render without any component hardcoding a hex.
 */
const read = (name: string, fallback: string): string => {
  if (typeof window === "undefined") return fallback;
  const v = getComputedStyle(document.documentElement).getPropertyValue(name).trim();
  return v || fallback;
};

export const CHART = {
  /** Primary data series — blue, deliberately never the UI accent. */
  get series() {
    return read("--chart-series", "#3987e5");
  },
  /** De-emphasised series (unselected bars in a drill-down). */
  get seriesSoft() {
    return read("--chart-series-soft", "#2c4f7c");
  },
  get grid() {
    return read("--chart-grid", "rgba(255,255,255,0.06)");
  },
  get axis() {
    return read("--chart-axis", "#8b95a1");
  },
  get danger() {
    return read("--danger", "#ff5d5f");
  },
  get warning() {
    return read("--warn", "#ffb224");
  },
  get success() {
    return read("--ok", "#35d07c");
  },
  get accent() {
    return read("--accent", "#ff7a1c");
  },
};
