// Built by Yassine Sinif - AI & Data Engineer Intern - Aptiv, Tangier
// Development period: 1 July 2026 - 21 August 2026

import { useEffect, type ReactNode } from "react";
import Button from "./Button";

/**
 * Centered dialog over a dimmed overlay, built on the standard Card.
 * Escape closes it when `onClose` is given.
 */
export default function Modal({
  children,
  maxWidth = 440,
  title,
  subtitle,
  onClose,
}: {
  children: ReactNode;
  maxWidth?: number;
  title?: ReactNode;
  subtitle?: ReactNode;
  onClose?: () => void;
}) {
  useEffect(() => {
    if (!onClose) return;
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [onClose]);

  return (
    <div className="modal-overlay" role="dialog" aria-modal="true">
      <div className="card modal" style={{ maxWidth }}>
        {(title || onClose) && (
          <div className="modal-head">
            <div className="card-head-text">
              {title && <h2>{title}</h2>}
              {subtitle && <p className="card-sub">{subtitle}</p>}
            </div>
            {onClose && (
              <Button variant="ghost" size="sm" icon="close" iconOnly aria-label="Close" onClick={onClose} />
            )}
          </div>
        )}
        {children}
      </div>
    </div>
  );
}
