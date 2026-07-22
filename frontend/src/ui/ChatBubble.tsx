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
