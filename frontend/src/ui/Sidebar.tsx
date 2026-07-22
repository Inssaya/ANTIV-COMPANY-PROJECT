import { useEffect, useRef, useState } from "react";
import { Link, useLocation } from "react-router-dom";
import { Icon, type IconName } from "./icons";

export interface NavItemDef {
  to: string;
  label: string;
  icon: IconName;
}

export interface NavSection {
  /** Section heading, e.g. "Workspace". */
  label: string;
  items: NavItemDef[];
}

/** One nav link: 40px tall, 20px icon, 8px gap, brand accent when active. */
function NavItem({ item, active, collapsed }: { item: NavItemDef; active: boolean; collapsed: boolean }) {
  return (
    <Link
      to={item.to}
      className={"nav-item" + (active ? " active" : "")}
      aria-current={active ? "page" : undefined}
      data-tip={collapsed ? item.label : undefined}
      title={collapsed ? item.label : undefined}
    >
      <Icon name={item.icon} />
      <span className="nav-label">{item.label}</span>
    </Link>
  );
}

interface SidebarProps {
  sections: NavSection[];
  collapsed: boolean;
  /** Absent when collapse isn't user-controllable at this width (forced rail / drawer). */
  onToggleCollapse?: () => void;
  userName: string;
  userSub: string;
  initials: string;
  onLogout: () => void;
  /** Rendered as an overlay drawer under `md`. */
  drawer?: boolean;
  onNavigate?: () => void;
}

/**
 * App navigation: a sectioned, collapsible rail. Profile and Log out live in
 * the footer user menu rather than taking a nav slot of their own.
 */
export default function Sidebar({
  sections,
  collapsed,
  onToggleCollapse,
  userName,
  userSub,
  initials,
  onLogout,
  drawer = false,
  onNavigate,
}: SidebarProps) {
  const { pathname } = useLocation();
  const [menuOpen, setMenuOpen] = useState(false);
  const footerRef = useRef<HTMLDivElement>(null);

  // Close the user menu on navigation, outside click, or Escape.
  useEffect(() => {
    setMenuOpen(false);
    onNavigate?.();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [pathname]);

  useEffect(() => {
    if (!menuOpen) return;
    const onDown = (e: MouseEvent) => {
      if (!footerRef.current?.contains(e.target as Node)) setMenuOpen(false);
    };
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && setMenuOpen(false);
    document.addEventListener("mousedown", onDown);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("mousedown", onDown);
      document.removeEventListener("keydown", onKey);
    };
  }, [menuOpen]);

  const cls = ["sidebar", collapsed && "collapsed", drawer && "drawer"].filter(Boolean).join(" ");

  return (
    <aside className={cls}>
      <div className="sb-brand">
        <span className="sb-logo" aria-hidden>🔧</span>
        {!collapsed && <span>Maintenance</span>}
      </div>

      <nav className="sb-nav" aria-label="Main">
        {sections.map((s) => (
          <div className="sb-section" key={s.label}>
            <div className="sb-section-label">{s.label}</div>
            <div className="sb-section-items">
              {s.items.map((item) => (
                <NavItem key={item.to} item={item} active={pathname === item.to} collapsed={collapsed} />
              ))}
            </div>
          </div>
        ))}
      </nav>

      <div className="sb-footer" ref={footerRef}>
        {menuOpen && (
          <div className="sb-menu" role="menu">
            <Link className="sb-menu-item" role="menuitem" to="/profile" onClick={() => setMenuOpen(false)}>
              <Icon name="user" size={16} /> Profile
            </Link>
            <div className="sb-menu-sep" />
            <button className="sb-menu-item danger" role="menuitem" onClick={onLogout}>
              <Icon name="logout" size={16} /> Log out
            </button>
          </div>
        )}

        <button
          className="sb-user-btn"
          aria-haspopup="menu"
          aria-expanded={menuOpen}
          data-tip={collapsed ? userName : undefined}
          onClick={() => setMenuOpen((o) => !o)}
        >
          <span className="avatar" aria-hidden>{initials}</span>
          <span className="sb-user-meta">
            <span className="sb-user-name">{userName}</span>
            <span className="sb-user-sub">{userSub}</span>
          </span>
          <span className="sb-user-caret" aria-hidden>
            <Icon name={menuOpen ? "chevronDown" : "chevronUp"} size={16} />
          </span>
        </button>

        {onToggleCollapse && (
          <button
            className="sb-collapse"
            onClick={onToggleCollapse}
            aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
            title={collapsed ? "Expand sidebar" : "Collapse sidebar"}
          >
            <Icon name={collapsed ? "chevronRight" : "chevronLeft"} size={16} />
            {!collapsed && "Collapse"}
          </button>
        )}
      </div>
    </aside>
  );
}
