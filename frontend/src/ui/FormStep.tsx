// Built by Yassine Sinif - AI & Data Engineer Intern - Aptiv, Tangier
// Development period: 1 July 2026 - 21 August 2026

import type { ReactNode } from "react";

/** A numbered step in a stepped form: badge + title, then its fields. */
export default function FormStep({
  index,
  title,
  hint,
  children,
}: {
  index: number;
  title: ReactNode;
  hint?: ReactNode;
  children: ReactNode;
}) {
  return (
    <div className="form-step">
      <div className="form-step-head">
        <span className="form-step-badge" aria-hidden>{index}</span>
        <span className="form-step-title">{title}</span>
      </div>
      {hint && <p className="note">{hint}</p>}
      {children}
    </div>
  );
}
