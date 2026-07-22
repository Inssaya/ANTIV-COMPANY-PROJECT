import type { ReactNode } from "react";
import { Link, useLocation } from "react-router-dom";
import { Icon, type IconName } from "../../ui";

/** The three management sections, shared by the hub cards and the rail. */
export const MGMT_SECTIONS: {
  to: string;
  key: string;
  label: string;
  icon: IconName;
  emoji: string;
  blurb: string;
}[] = [
  { to: "/management/plant", key: "plant", label: "Plant", icon: "wrench", emoji: "🏭",
    blurb: "Projects, lines, machines — with their KPI targets and failure types." },
  { to: "/management/users", key: "users", label: "Users", icon: "user", emoji: "👥",
    blurb: "Accounts, roles and access." },
  { to: "/management/data", key: "data", label: "Data", icon: "doc", emoji: "💾",
    blurb: "Import the workbook, and the trace of every import, export and backup." },
];

/**
 * A management section page: a slim icon rail on the left to jump between the
 * three sections, and the section's own content on the right. Replaces the old
 * six-tab strip — the rail is 4px of chrome, not a heavy segmented bar.
 */
export default function ManagementSection({ children }: { children: ReactNode }) {
  const { pathname } = useLocation();

  return (
    <div className="mgmt-layout">
      <nav className="mgmt-rail" aria-label="Management sections">
        {MGMT_SECTIONS.map((s) => (
          <Link
            key={s.key}
            to={s.to}
            className={"mgmt-rail-item" + (pathname === s.to ? " active" : "")}
            aria-current={pathname === s.to ? "page" : undefined}
            data-tip={s.label}
            title={s.label}
          >
            <Icon name={s.icon} />
            <span className="mgmt-rail-label">{s.label}</span>
          </Link>
        ))}
      </nav>
      <div className="mgmt-content">{children}</div>
    </div>
  );
}
