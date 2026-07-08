import type { ReactNode } from "react";

/** Centered dialog over a dimmed overlay. Content goes inside a standard .card. */
export default function Modal({ children, maxWidth = 440 }: { children: ReactNode; maxWidth?: number }) {
  return (
    <div className="modal-overlay">
      <div className="card" style={{ maxWidth, width: "100%", margin: 16 }}>
        {children}
      </div>
    </div>
  );
}
