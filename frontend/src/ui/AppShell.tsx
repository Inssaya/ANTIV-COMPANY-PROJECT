import type { ReactNode } from "react";

/**
 * Page-level layout:
 *   Sidebar (fixed 256px, collapsible → 72px) | Main (TopBar + scrolling page)
 * The page column is capped at --content-max and centred. Data-dense pages pass
 * `wide` to relax the cap to --content-max-wide so tables and charts breathe.
 */
export default function AppShell({
  sidebar,
  topbar,
  wide = false,
  children,
}: {
  sidebar: ReactNode;
  topbar?: ReactNode;
  wide?: boolean;
  children: ReactNode;
}) {
  return (
    <div className="app-shell">
      {sidebar}
      <div className="app-main">
        {topbar}
        <main className={wide ? "page wide" : "page"}>{children}</main>
      </div>
    </div>
  );
}
