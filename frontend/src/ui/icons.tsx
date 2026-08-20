// Built by Yassine Sinif - AI & Data Engineer Intern - Aptiv, Tangier
// Development period: 1 July 2026 - 21 August 2026

import type { ReactElement } from "react";

/* Inline stroke icons — no asset or icon font to load. `currentColor`
   everywhere, so an icon always inherits its context. */

const base = {
  viewBox: "0 0 24 24",
  fill: "none",
  stroke: "currentColor",
  strokeWidth: 1.8,
  strokeLinecap: "round" as const,
  strokeLinejoin: "round" as const,
};

export const ICONS = {
  dashboard: (
    <svg {...base}>
      <rect x="3" y="3" width="7" height="9" rx="1.5" /><rect x="14" y="3" width="7" height="5" rx="1.5" />
      <rect x="14" y="12" width="7" height="9" rx="1.5" /><rect x="3" y="16" width="7" height="5" rx="1.5" />
    </svg>
  ),
  pulse: (
    <svg {...base}><path d="M2 12h4l3-8 6 16 3-8h4" /></svg>
  ),
  chat: (
    <svg {...base}>
      <path d="M21 12a8 8 0 0 1-8 8H4l2-3a8 8 0 1 1 15-5z" /><path d="M8.5 11h.01M12 11h.01M15.5 11h.01" />
    </svg>
  ),
  list: (
    <svg {...base}>
      <path d="M8 6h13M8 12h13M8 18h13" />
      <circle cx="3.5" cy="6" r="1.3" fill="currentColor" stroke="none" />
      <circle cx="3.5" cy="12" r="1.3" fill="currentColor" stroke="none" />
      <circle cx="3.5" cy="18" r="1.3" fill="currentColor" stroke="none" />
    </svg>
  ),
  edit: (
    <svg {...base}><path d="M12 20h9" /><path d="M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4 12.5-12.5z" /></svg>
  ),
  doc: (
    <svg {...base}>
      <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z" /><path d="M14 2v6h6" />
      <path d="M8 13h8M8 17h5" />
    </svg>
  ),
  settings: (
    <svg {...base}>
      <path d="M4 21v-6M4 9V3M12 21v-9M12 6V3M20 21v-4M20 11V3" /><path d="M2 15h4M10 6h4M18 17h4" />
    </svg>
  ),
  user: (
    <svg {...base}><circle cx="12" cy="8" r="4" /><path d="M4 21c0-3.5 3.6-6 8-6s8 2.5 8 6" /></svg>
  ),
  users: (
    <svg {...base}>
      <circle cx="9" cy="8" r="3.5" /><path d="M2.5 20c0-3 2.9-5 6.5-5s6.5 2 6.5 5" />
      <path d="M16 4.6a3.5 3.5 0 0 1 0 6.8M17.5 15.4c2.4.6 4 2.3 4 4.6" />
    </svg>
  ),
  wrench: (
    <svg {...base}>
      <path d="M14.7 6.3a4.5 4.5 0 0 0-6 6L3 18l3 3 5.7-5.7a4.5 4.5 0 0 0 6-6L14 13l-3-3 3.7-3.7z" />
    </svg>
  ),
  clock: (
    <svg {...base}><circle cx="12" cy="12" r="9" /><path d="M12 7v5l3 3" /></svg>
  ),
  menu: (
    <svg {...base}><path d="M3 6h18M3 12h18M3 18h18" /></svg>
  ),
  close: (
    <svg {...base}><path d="M6 6l12 12M18 6L6 18" /></svg>
  ),
  chevronLeft: (
    <svg {...base}><path d="M15 6l-6 6 6 6" /></svg>
  ),
  chevronRight: (
    <svg {...base}><path d="M9 6l6 6-6 6" /></svg>
  ),
  chevronDown: (
    <svg {...base}><path d="M6 9l6 6 6-6" /></svg>
  ),
  chevronUp: (
    <svg {...base}><path d="M18 15l-6-6-6 6" /></svg>
  ),
  download: (
    <svg {...base}><path d="M12 3v12" /><path d="M7 11l5 5 5-5" /><path d="M4 20h16" /></svg>
  ),
  upload: (
    <svg {...base}><path d="M12 15V3" /><path d="M7 8l5-5 5 5" /><path d="M4 20h16" /></svg>
  ),
  refresh: (
    <svg {...base}><path d="M20 11a8 8 0 1 0-2.3 6.3L20 15" /><path d="M20 20v-5h-5" /></svg>
  ),
  plus: (
    <svg {...base}><path d="M12 5v14M5 12h14" /></svg>
  ),
  logout: (
    <svg {...base}><path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4" /><path d="M16 17l5-5-5-5" /><path d="M21 12H9" /></svg>
  ),
  search: (
    <svg {...base}><circle cx="11" cy="11" r="7" /><path d="M20 20l-3.5-3.5" /></svg>
  ),
  bell: (
    <svg {...base}><path d="M18 9a6 6 0 1 0-12 0c0 5-2 6-2 6h16s-2-1-2-6" /><path d="M13.7 20a2 2 0 0 1-3.4 0" /></svg>
  ),
  spark: (
    <svg {...base}><path d="M13 2L4 14h6l-1 8 9-12h-6l1-8z" /></svg>
  ),
  trash: (
    <svg {...base}><path d="M4 7h16" /><path d="M10 11v6M14 11v6" /><path d="M6 7l1 13h10l1-13" /><path d="M9 7V4h6v3" /></svg>
  ),
  camera: (
    <svg {...base}>
      <path d="M3 8a2 2 0 0 1 2-2h2.5l1.5-2h6l1.5 2H19a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z" />
      <circle cx="12" cy="13" r="3.5" />
    </svg>
  ),
  play: (
    <svg {...base}><path d="M6 4l14 8-14 8z" /></svg>
  ),
  pause: (
    <svg {...base}><path d="M9 4v16M15 4v16" /></svg>
  ),
  send: (
    <svg {...base}><path d="M4 12l16-8-6 16-2.5-6.5z" /></svg>
  ),
  help: (
    <svg {...base}><circle cx="12" cy="12" r="9" /><path d="M9.5 9a2.6 2.6 0 0 1 5 1c0 1.7-2.5 2-2.5 3.5" /><path d="M12 17h.01" /></svg>
  ),
  info: (
    <svg {...base}><circle cx="12" cy="12" r="9" /><path d="M12 11v5" /><path d="M12 8h.01" /></svg>
  ),
  alert: (
    <svg {...base}><path d="M12 3L1.8 20.2h20.4z" /><path d="M12 10v4.5" /><path d="M12 17.6h.01" /></svg>
  ),
  database: (
    <svg {...base}>
      <ellipse cx="12" cy="5" rx="8" ry="3" />
      <path d="M4 5v6c0 1.7 3.6 3 8 3s8-1.3 8-3V5" />
      <path d="M4 11v6c0 1.7 3.6 3 8 3s8-1.3 8-3v-6" />
    </svg>
  ),
  target: (
    <svg {...base}><circle cx="12" cy="12" r="9" /><circle cx="12" cy="12" r="5" /><circle cx="12" cy="12" r="1" fill="currentColor" stroke="none" /></svg>
  ),
  shield: (
    <svg {...base}><path d="M12 2l8 3.5v5.7c0 5-3.4 8.7-8 10.8-4.6-2.1-8-5.8-8-10.8V5.5z" /><path d="M8.8 12l2.2 2.2 4.2-4.4" /></svg>
  ),
  box: (
    <svg {...base}>
      <path d="M21 8l-9-5-9 5v8l9 5 9-5z" /><path d="M3 8l9 5 9-5" /><path d="M12 13v8" />
    </svg>
  ),
  sun: (
    <svg {...base}>
      <circle cx="12" cy="12" r="4.5" />
      <path d="M12 2.5v2.2M12 19.3v2.2M2.5 12h2.2M19.3 12h2.2M4.9 4.9l1.6 1.6M17.5 17.5l1.6 1.6M4.9 19.1l1.6-1.6M17.5 6.5l1.6-1.6" />
    </svg>
  ),
  moon: (
    <svg {...base}><path d="M20.5 14.5A8.5 8.5 0 1 1 9.5 3.5a7 7 0 0 0 11 11z" /></svg>
  ),
  globe: (
    <svg {...base}>
      <circle cx="12" cy="12" r="9" />
      <path d="M3 12h18" />
      <path d="M12 3a14 14 0 0 1 0 18a14 14 0 0 1 0-18z" />
    </svg>
  ),
} satisfies Record<string, ReactElement>;

export type IconName = keyof typeof ICONS;

/** Render a named icon at a given pixel size (20px is the default). */
export function Icon({ name, size = 20 }: { name: IconName; size?: number }) {
  const svg = ICONS[name];
  return <svg {...svg.props} width={size} height={size} aria-hidden />;
}
