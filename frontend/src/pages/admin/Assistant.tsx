// Built by Yassine Sinif - AI & Data Engineer Intern - Aptiv, Tangier
// Development period: 1 July 2026 - 21 August 2026

import { useEffect, useRef, useState } from "react";
import { api } from "../../api";
import type { AssistantReply, AssistantStatus, ToolTraceEntry } from "../../types";
import { Button, Card, ChatBubble, Composer, EmptyState, Markdown, PageHeader } from "../../ui";
import { useI18n } from "../../i18n";
import { Icon } from "../../ui/icons";

/**
 * AI maintenance assistant. The dashboard answers WHAT; this answers WHY.
 * Every number in an answer comes from a platform tool call — the trace under
 * each answer shows exactly which data it consulted, so answers are auditable.
 * The conversation lives in sessionStorage only (nothing stored server-side).
 */

interface ChatMsg {
  role: "user" | "assistant";
  content: string;
  trace?: ToolTraceEntry[];
}

const STORE_KEY = "assistant-chat-v1";

const SUGGESTIONS = [
  "Why was downtime high last week?",
  "Which machines are most at risk of failing, and why?",
  "What usually goes wrong with our worst machine?",
  "Quelles sont les pannes récurrentes ce mois-ci ?",
];

// Friendly labels for the tool trace.
const TOOL_LABELS: Record<string, string> = {
  get_kpi_summary: "KPI summary",
  get_weekly_trend: "weekly trend",
  compare_periods: "period comparison",
  get_pareto: "downtime Pareto",
  get_failure_type_breakdown: "failure types",
  get_parts_usage: "parts usage",
  get_parts_by_equipment: "parts by machine",
  find_equipment: "machine lookup",
  get_machine_profile: "machine profile",
  list_interventions: "interventions list",
  get_intervention_detail: "intervention detail",
  find_similar_cases: "similar past cases",
  cluster_failure_modes: "failure-mode clusters",
  analyze_failure_details: "failure detail analysis",
  get_current_risks: "current risk scores",
  get_technician_stats: "technician stats",
};

function Trace({ trace }: { trace: ToolTraceEntry[] }) {
  const [open, setOpen] = useState(false);
  if (!trace.length) return null;
  return (
    <div>
      <button className="trace-toggle" aria-expanded={open} onClick={() => setOpen((o) => !o)}>
        <Icon name="search" size={14} />
        Based on {trace.length} data lookup{trace.length > 1 ? "s" : ""}
        <Icon name={open ? "chevronUp" : "chevronDown"} size={14} />
      </button>
      {open && (
        <ul className="trace-list">
          {trace.map((t, i) => (
            <li key={i}>
              {t.ok ? "✓" : "✗"} {TOOL_LABELS[t.tool] ?? t.tool}
              {Object.keys(t.arguments).length > 0 && (
                <> — {Object.entries(t.arguments).map(([k, v]) => `${k}: ${String(v)}`).join(", ")}</>
              )}{" "}
              ({t.duration_ms} ms)
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

export default function Assistant() {
  const { t } = useI18n();
  const [status, setStatus] = useState<AssistantStatus | null>(null);
  const [messages, setMessages] = useState<ChatMsg[]>(() => {
    try {
      return JSON.parse(sessionStorage.getItem(STORE_KEY) || "[]");
    } catch {
      return [];
    }
  });
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const bottomRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    api.get<AssistantStatus>("/api/assistant/status").then(setStatus).catch(() => {});
  }, []);

  useEffect(() => {
    sessionStorage.setItem(STORE_KEY, JSON.stringify(messages.slice(-30)));
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, busy]);

  const send = async (text: string) => {
    const question = text.trim();
    if (!question || busy) return;
    setError("");
    setInput("");
    const history = [...messages, { role: "user" as const, content: question }];
    setMessages(history);
    setBusy(true);
    try {
      const r = await api.post<AssistantReply>("/api/assistant/chat", {
        // Send only role+content — the API doesn't need traces back.
        messages: history.slice(-12).map(({ role, content }) => ({ role, content })),
      });
      setMessages([...history, { role: "assistant", content: r.reply, trace: r.trace }]);
    } catch (e) {
      setError(e instanceof Error ? e.message : "The assistant is unavailable");
      setMessages(history); // keep the user's question in the thread
    } finally {
      setBusy(false);
    }
  };

  if (status && !status.configured) {
    return (
      <div className="chat-column">
        <Card>
          <EmptyState
            icon={<Icon name="chat" size={30} />}
            title={t("assist.notConfigured")}
            hint={
              <>
                Set <code>GROQ_API_KEY</code> in the server's <code>.env</code> file and restart the application.
                All dashboards and reports keep working without it.
              </>
            }
          />
        </Card>
      </div>
    );
  }

  return (
    <div className="chat-column">
      <PageHeader
        subtitle={t("assist.subtitle")}
        actions={
          messages.length > 0 && (
            <Button
              onClick={() => {
                setMessages([]);
                sessionStorage.removeItem(STORE_KEY);
              }}
            >
              {t("assist.newConversation")}
            </Button>
          )
        }
      />

      <div className="chat-thread">
        {messages.length === 0 && (
          <Card title="What can it do?">
            <div className="stack">
              <p className="muted">
                It reads the same data as the dashboard — KPIs, past interventions, spare parts, risk scores —
                plus it can <strong className="strong">find similar past cases</strong> and{" "}
                <strong className="strong">group recurring failure modes</strong> to suggest likely causes. Try one:
              </p>
              <div className="suggestions">
                {SUGGESTIONS.map((s) => (
                  <Button key={s} size="sm" onClick={() => send(s)} disabled={busy}>
                    {s}
                  </Button>
                ))}
              </div>
            </div>
          </Card>
        )}

        {messages.map((m, i) => (
          <ChatBubble key={i} role={m.role}>
            <Markdown>{m.content}</Markdown>
            {m.role === "assistant" && m.trace && <Trace trace={m.trace} />}
          </ChatBubble>
        ))}

        {busy && (
          <ChatBubble role="assistant">
            <p className="muted">
              Analyzing — consulting the intervention data<span className="dots">…</span>
            </p>
            <p className="muted">
              The assistant runs real data lookups; complex questions can take up to ~30 seconds.
            </p>
          </ChatBubble>
        )}
        {error && <div className="error">{error}</div>}
        <div ref={bottomRef} />
      </div>

      <Composer
        value={input}
        onChange={setInput}
        onSend={() => send(input)}
        busy={busy}
        placeholder={t("assist.placeholder")}
      />
    </div>
  );
}
