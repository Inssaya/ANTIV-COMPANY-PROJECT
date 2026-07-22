import { Fragment, useEffect, useRef, useState, type ReactNode } from "react";
import { Icon } from "./icons";

/**
 * Slim (56px) glass utility bar inside the content area: where you are on the
 * left, global actions on the right. It carries the breadcrumb, not the page
 * title — the H1 lives in the page's own PageHeader, so a page has exactly one.
 *
 * It auto-hides on scroll: scrolling down slides it out of the way so the page
 * takes the whole screen; the first upward scroll brings it straight back. A
 * small threshold near the top keeps it always visible there, and any menu open
 * on mobile pins it in place.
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
  const [hidden, setHidden] = useState(false);
  const [scrolled, setScrolled] = useState(false);
  const lastY = useRef(0);

  useEffect(() => {
    // Reveal on every route change (breadcrumb identity is a fine proxy).
    setHidden(false);
    lastY.current = window.scrollY;
  }, [trail.join("›")]);

  useEffect(() => {
    const REVEAL_ZONE = 8; // always shown within this many px of the top
    const DELTA = 6; // ignore sub-pixel jitter
    let ticking = false;

    const update = () => {
      const y = window.scrollY;
      setScrolled(y > 2);
      const diff = y - lastY.current;
      if (Math.abs(diff) > DELTA) {
        // Down past the bar's own height → hide; up (or near top) → show.
        setHidden(diff > 0 && y > 56 + REVEAL_ZONE);
        lastY.current = y;
      } else if (y <= REVEAL_ZONE) {
        setHidden(false);
      }
      ticking = false;
    };

    const onScroll = () => {
      if (!ticking) {
        window.requestAnimationFrame(update);
        ticking = true;
      }
    };

    window.addEventListener("scroll", onScroll, { passive: true });
    return () => window.removeEventListener("scroll", onScroll);
  }, []);

  const cls = ["topbar", hidden && "is-hidden", scrolled && "is-scrolled"]
    .filter(Boolean)
    .join(" ");

  return (
    <header className={cls}>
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
