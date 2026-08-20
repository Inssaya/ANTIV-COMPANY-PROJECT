// Built by Yassine Sinif - AI & Data Engineer Intern - Aptiv, Tangier
// Development period: 1 July 2026 - 21 August 2026

import type { ReactNode } from "react";

export type Tone = "success" | "warning" | "danger" | "info" | "brand" | "neutral";

/**
 * The only badge. Status colour lives here and on severity rails — never as a
 * raw text colour on a big number. Always carries a text label, so colour is
 * never the only signal.
 */
export default function Pill({
  tone = "neutral",
  title,
  children,
}: {
  tone?: Tone;
  title?: string;
  children: ReactNode;
}) {
  return (
    <span className={`pill pill-${tone}`} title={title}>
      {children}
    </span>
  );
}
