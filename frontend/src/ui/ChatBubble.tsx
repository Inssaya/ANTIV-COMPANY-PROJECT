// Built by Yassine Sinif - AI & Data Engineer Intern - Aptiv, Tangier
// Development period: 1 July 2026 - 21 August 2026

import type { ReactNode } from "react";

/** One conversation turn. Both roles share the radius scale; only fill differs. */
export default function ChatBubble({
  role,
  children,
}: {
  role: "user" | "assistant";
  children: ReactNode;
}) {
  return <div className={`bubble bubble-${role}`}>{children}</div>;
}
