// Built by Yassine Sinif - AI & Data Engineer Intern - Aptiv, Tangier
// Development period: 1 July 2026 - 21 August 2026

import { useEffect, type ReactNode } from "react";
import Button from "./Button";

/**
 * Right-side sliding panel over a dimmed overlay. Used for tasks too large for a
 * centered modal (a full multi-step form) but that should keep the list behind
 * them in view. Escape and the backdrop both close it.
 */
export default function Drawer({
  open,
  title,
  subtitle,
  width = 720,
  onClose,
  children,
}: {
  open: boolean;
  title?: ReactNode;
  subtitle?: ReactNode;
  width?: number;
  onClose: () => void;
  children: ReactNode;
}) {
  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [open, onClose]);

  if (!open) return null;

  return (
    <div className="drawer-overlay" role="dialog" aria-modal="true">
      <div className="drawer-scrim" onClick={onClose} />
      <div className="drawer-panel" style={{ maxWidth: width }}>
        <div className="drawer-head">
          <div className="card-head-text">
            {title && <h2>{title}</h2>}
            {subtitle && <p className="card-sub">{subtitle}</p>}
          </div>
          <Button variant="ghost" size="sm" icon="close" iconOnly aria-label="Close" onClick={onClose} />
        </div>
        <div className="drawer-body">{children}</div>
      </div>
    </div>
  );
}
