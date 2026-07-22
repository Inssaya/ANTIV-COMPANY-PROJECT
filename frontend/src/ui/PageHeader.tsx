import type { ReactNode } from "react";

interface PageHeaderProps {
  /** The page's single H1. */
  title: ReactNode;
  subtitle?: ReactNode;
  /** Discrete affordances that belong beside the title (a count Pill, say). */
  badge?: ReactNode;
  actions?: ReactNode;
}

/** Page title block: title + subtitle left, actions right, optically centred. */
export default function PageHeader({ title, subtitle, badge, actions }: PageHeaderProps) {
  return (
    <header className="page-header">
      <div className="page-header-text">
        <div className="page-header-title">
          <h1>{title}</h1>
          {badge}
        </div>
        {subtitle && <p className="page-header-sub">{subtitle}</p>}
      </div>
      {actions && <div className="page-header-actions">{actions}</div>}
    </header>
  );
}
