// Built by Yassine Sinif - AI & Data Engineer Intern - Aptiv, Tangier
// Development period: 1 July 2026 - 21 August 2026

import { useEffect, useRef } from "react";
import Button from "./Button";

/**
 * Chat composer. The input auto-grows from 44px, and Send is a real primary
 * button matched to its height — an enabled Send is never greyed out.
 */
export default function Composer({
  value,
  onChange,
  onSend,
  busy = false,
  placeholder,
}: {
  value: string;
  onChange: (v: string) => void;
  onSend: () => void;
  busy?: boolean;
  placeholder?: string;
}) {
  const ref = useRef<HTMLTextAreaElement>(null);

  // Auto-grow: reset first so the box shrinks back when text is deleted.
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    el.style.height = "auto";
    el.style.height = `${el.scrollHeight}px`;
  }, [value]);

  const canSend = !busy && value.trim().length > 0;

  return (
    <div className="composer">
      <textarea
        ref={ref}
        rows={1}
        value={value}
        placeholder={placeholder}
        aria-label="Message"
        onChange={(e) => onChange(e.target.value)}
        onKeyDown={(e) => {
          if (e.key === "Enter" && !e.shiftKey) {
            e.preventDefault();
            if (canSend) onSend();
          }
        }}
      />
      <Button variant="primary" icon="send" onClick={onSend} disabled={!canSend}>
        {busy ? "Sending…" : "Send"}
      </Button>
    </div>
  );
}
