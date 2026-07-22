import type { ReactNode } from "react";

/**
 * Page-level layout:
 *   Sidebar (fixed 256px, collapsible → 72px) | Main (TopBar + scrolling page)
 * The page column is capped at --content-max and centred.
 */
export default function AppShell({
  sidebar,
  topbar,
  children,
}: {
  sidebar: ReactNode;
  topbar?: ReactNode;
  children: ReactNode;
}) {
  return (
    <div className="app-shell">
      {sidebar}
      <div className="app-main">
        {topbar}
        <main className="page">{children}</main>
      </div>
    </div>
  );
}
