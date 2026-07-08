import { useEffect, useState } from "react";
import { Link, useLocation } from "react-router-dom";

export interface NavLinkDef {
  to: string;
  label: string;
  icon: keyof typeof ICONS;
}

/* Minimal 20px stroke icons — inline so no external assets are needed. */
const ICONS = {
  dashboard: (
    <svg width="19" height="19" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round">
      <rect x="3" y="3" width="7" height="9" rx="1.5" /><rect x="14" y="3" width="7" height="5" rx="1.5" />
      <rect x="14" y="12" width="7" height="9" rx="1.5" /><rect x="3" y="16" width="7" height="5" rx="1.5" />
    </svg>
  ),
  list: (
    <svg width="19" height="19" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round">
      <path d="M8 6h13M8 12h13M8 18h13" /><circle cx="3.5" cy="6" r="1.3" fill="currentColor" stroke="none" />
      <circle cx="3.5" cy="12" r="1.3" fill="currentColor" stroke="none" /><circle cx="3.5" cy="18" r="1.3" fill="currentColor" stroke="none" />
    </svg>
  ),
  settings: (
    <svg width="19" height="19" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round">
      <path d="M4 21v-6M4 9V3M12 21v-9M12 6V3M20 21v-4M20 11V3" />
      <path d="M2 15h4M10 6h4M18 17h4" />
    </svg>
  ),
  user: (
    <svg width="19" height="19" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round">
      <circle cx="12" cy="8" r="4" /><path d="M4 21c0-3.5 3.6-6 8-6s8 2.5 8 6" />
    </svg>
  ),
  wrench: (
    <svg width="19" height="19" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
      <path d="M14.7 6.3a4.5 4.5 0 0 0-6 6L3 18l3 3 5.7-5.7a4.5 4.5 0 0 0 6-6L14 13l-3-3 3.7-3.7z" />
    </svg>
  ),
  clock: (
    <svg width="19" height="19" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round">
      <circle cx="12" cy="12" r="9" /><path d="M12 7v5l3 3" />
    </svg>
  ),
};

function NavLinks({ links }: { links: NavLinkDef[] }) {
  const { pathname } = useLocation();
  return (
    <>
      {links.map((l) => (
        <Link key={l.to} to={l.to} className={"sb-link" + (pathname === l.to ? " active" : "")}>
          {ICONS[l.icon]}
          {l.label}
        </Link>
      ))}
    </>
  );
}

/** App shell navigation: fixed sidebar on desktop, topbar + slide-in drawer under 900px. */
export default function Navbar({
  links,
  userName,
  userSub,
  onLogout,
}: {
  links: NavLinkDef[];
  userName: string;
  userSub: string;
  onLogout: () => void;
}) {
  const [open, setOpen] = useState(false);
  const { pathname } = useLocation();

  // Close the drawer after navigating.
  useEffect(() => {
    setOpen(false);
  }, [pathname]);

  const footer = (
    <div className="sb-footer">
      <div className="sb-user">{userName}</div>
      <div className="sb-user-sub">{userSub}</div>
      <button className="secondary" style={{ width: "100%", minHeight: 38 }} onClick={onLogout}>
        Log out
      </button>
    </div>
  );

  return (
    <>
      {/* Desktop sidebar */}
      <aside className="sidebar">
        <div className="sb-brand">
          <span className="logo">🔧</span> Maintenance
        </div>
        <nav className="sb-nav">
          <NavLinks links={links} />
        </nav>
        {footer}
      </aside>

      {/* Mobile topbar */}
      <header className="topbar">
        <button className="nav-burger" aria-label="Menu" aria-expanded={open} onClick={() => setOpen(true)}>
          ☰
        </button>
        <span className="brand">
          <span className="logo">🔧</span> Maintenance
        </span>
      </header>

      {/* Mobile drawer */}
      {open && (
        <>
          <div className="drawer-backdrop" onClick={() => setOpen(false)} />
          <div className="drawer">
            <div className="sb-brand">
              <span className="logo">🔧</span> Maintenance
              <button className="nav-burger" style={{ marginLeft: "auto" }} aria-label="Close menu" onClick={() => setOpen(false)}>
                ✕
              </button>
            </div>
            <nav className="sb-nav">
              <NavLinks links={links} />
            </nav>
            {footer}
          </div>
        </>
      )}
    </>
  );
}
