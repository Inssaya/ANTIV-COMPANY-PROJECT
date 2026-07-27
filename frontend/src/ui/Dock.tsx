import { useEffect, useRef, useState } from "react";
import { Link, useLocation } from "react-router-dom";
import { Icon, type IconName } from "./icons";
import Logo from "./Logo";
import { useTheme } from "./theme";

export interface DockItemDef {
  to: string;
  label: string;
  icon: IconName;
  /** Extra paths that light this item up (e.g. /risk under Dashboard). */
  match?: string[];
}

/**
 * THE DOCK — the app's only navigation object. One floating glass console at
 * the bottom of the screen: brand mark, destinations, and the operator (avatar
 * menu with Profile / theme / Log out). There are no other chrome bars; pages
 * own their titles. On mobile the dock becomes the bottom tab bar.
 */
export default function Dock({
  items,
  userName,
  userSub,
  initials,
  onLogout,
}: {
  items: DockItemDef[];
  userName: string;
  userSub: string;
  initials: string;
  onLogout: () => void;
}) {
  const { pathname } = useLocation();
  const { theme, toggle } = useTheme();
  const [menuOpen, setMenuOpen] = useState(false);
  const userRef = useRef<HTMLDivElement>(null);

  // Close the menu on navigation, outside click, or Escape.
  useEffect(() => setMenuOpen(false), [pathname]);
  useEffect(() => {
    if (!menuOpen) return;
    const onDown = (e: MouseEvent) => {
      if (!userRef.current?.contains(e.target as Node)) setMenuOpen(false);
    };
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && setMenuOpen(false);
    document.addEventListener("mousedown", onDown);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("mousedown", onDown);
      document.removeEventListener("keydown", onKey);
    };
  }, [menuOpen]);

  const isActive = (item: DockItemDef) =>
    pathname === item.to ||
    item.match?.some((m) => (m.endsWith("*") ? pathname.startsWith(m.slice(0, -1)) : pathname === m));

  return (
    <div className="dock-wrap">
      <nav className="dock" aria-label="Main">
        <span className="dock-brand">
          <Logo size={14} />
        </span>
        <span className="dock-sep" aria-hidden />

        {items.map((item) => {
          const active = isActive(item);
          return (
            <Link
              key={item.to}
              to={item.to}
              className={"dock-item" + (active ? " active" : "")}
              aria-current={active ? "page" : undefined}
            >
              <Icon name={item.icon} size={20} />
              <span>{item.label}</span>
            </Link>
          );
        })}

        <span className="dock-sep" aria-hidden />

        <div className="dock-user" ref={userRef}>
          {menuOpen && (
            <div className="dock-menu" role="menu">
              <div className="dock-menu-id">
                <span className="dock-menu-name">{userName}</span>
                <span className="dock-menu-sub">{userSub}</span>
              </div>
              <Link className="dock-menu-item" role="menuitem" to="/profile">
                <Icon name="user" size={16} /> Profile
              </Link>
              <button className="dock-menu-item" role="menuitem" onClick={toggle}>
                <Icon name={theme === "dark" ? "sun" : "moon"} size={16} />
                {theme === "dark" ? "Light mode" : "Dark mode"}
              </button>
              <button className="dock-menu-item danger" role="menuitem" onClick={onLogout}>
                <Icon name="logout" size={16} /> Log out
              </button>
            </div>
          )}
          <button
            className="dock-user-btn"
            aria-haspopup="menu"
            aria-expanded={menuOpen}
            aria-label={`Account — ${userName}`}
            onClick={() => setMenuOpen((o) => !o)}
          >
            {initials}
          </button>
        </div>
      </nav>
    </div>
  );
}
