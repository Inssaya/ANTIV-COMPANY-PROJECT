import type { ReactNode } from "react";

interface ToolbarProps {
  /** All ignored — pages have no titles, no context strips. */
  kicker?: ReactNode;
  title?: ReactNode;
  subtitle?: ReactNode;
  badge?: ReactNode;
  /** The only thing that renders: top-level actions, floated right. */
  actions?: ReactNode;
}

/**
 * Pages have NO titles and NO context strips — the dock names the destination
 * and content starts immediately. When a page has top-level actions they float
 * right here; otherwise this renders nothing at all.
 */
export default function PageHeader({ actions }: ToolbarProps) {
  if (!actions) return null;
  return <div className="toolbar">{actions}</div>;
}
