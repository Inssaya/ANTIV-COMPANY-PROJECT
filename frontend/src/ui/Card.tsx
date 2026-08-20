// Built by Yassine Sinif - AI & Data Engineer Intern - Aptiv, Tangier
// Development period: 1 July 2026 - 21 August 2026

import type { ReactNode } from "react";

interface CardProps {
  /** Card title — rendered as the H2 in the page's heading hierarchy. */
  title?: ReactNode;
  subtitle?: ReactNode;
  actions?: ReactNode;
  padding?: "none" | "sm" | "md";
  /** Flat variant for nested blocks (no shadow, subtle fill). */
  flush?: boolean;
  className?: string;
  children?: ReactNode;
}

/** The only white container: one radius, one border, one shadow, one padding scale. */
export default function Card({
  title,
  subtitle,
  actions,
  padding = "md",
  flush = false,
  className,
  children,
}: CardProps) {
  const cls = [
    "card",
    padding === "none" && "pad-none",
    padding === "sm" && "pad-sm",
    flush && "flush",
    className,
  ]
    .filter(Boolean)
    .join(" ");

  return (
    <section className={cls}>
      {(title || actions) && (
        <div className="card-head">
          <div className="card-head-text">
            {title && <h2>{title}</h2>}
            {subtitle && <p className="card-sub">{subtitle}</p>}
          </div>
          {actions && <div className="card-head-actions">{actions}</div>}
        </div>
      )}
      {children}
    </section>
  );
}
