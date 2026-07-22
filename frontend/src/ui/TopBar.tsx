import { Fragment, type ReactNode } from "react";
import { Icon } from "./icons";

/**
 * Slim (56px) utility bar inside the content area: where you are on the left,
 * global actions on the right. It carries the breadcrumb, not the page title —
 * the H1 lives in the page's own PageHeader, so a page has exactly one.
 */
export default function TopBar({
  breadcrumb,
  title,
  actions,
  onOpenMenu,
}: {
  /** Trail above the page, e.g. ["Workspace", "Dashboard"]. */
  breadcrumb?: string[];
  /** Optional label when a page has no breadcrumb of its own. */
  title?: string;
  actions?: ReactNode;
  /** Opens the drawer under `md`. */
  onOpenMenu?: () => void;
}) {
  const trail = breadcrumb ?? (title ? [title] : []);

  return (
    <header className="topbar">
      {onOpenMenu && (
        <button className="burger" aria-label="Open menu" onClick={onOpenMenu}>
          <Icon name="menu" />
        </button>
      )}

      <div className="topbar-lead">
        <nav className="breadcrumb" aria-label="Breadcrumb">
          {trail.map((crumb, i) => (
            <Fragment key={crumb}>
              {i > 0 && <span className="crumb-sep" aria-hidden>/</span>}
              <span className={i === trail.length - 1 ? "crumb-current" : undefined}>{crumb}</span>
            </Fragment>
          ))}
        </nav>
      </div>

      {actions && <div className="topbar-actions">{actions}</div>}
    </header>
  );
}
