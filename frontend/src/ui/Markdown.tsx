// Built by Yassine Sinif - AI & Data Engineer Intern - Aptiv, Tangier
// Development period: 1 July 2026 - 21 August 2026

import type { ReactNode } from "react";

/**
 * Controlled markdown renderer for assistant answers.
 *
 * The model emits light markdown (`###` headings, `**bold**`, bullet lists).
 * Rendering it raw leaks `**` artifacts into the bubble; rendering it through a
 * full markdown library would let model output decide its own typography. This
 * maps a fixed, small subset onto the Part-2 type scale and drops everything
 * else to plain text. It builds React elements — never HTML strings — so model
 * output can't inject markup.
 */

/** Inline: `**bold**`, `*italic*`, `` `code` ``. */
function inline(text: string, keyPrefix: string): ReactNode[] {
  const out: ReactNode[] = [];
  const re = /(\*\*[^*]+\*\*|`[^`]+`|\*[^*\n]+\*)/g;
  let last = 0;
  let m: RegExpExecArray | null;
  let i = 0;

  while ((m = re.exec(text)) !== null) {
    if (m.index > last) out.push(text.slice(last, m.index));
    const tok = m[0];
    const key = `${keyPrefix}-i${i++}`;
    if (tok.startsWith("**")) out.push(<strong key={key}>{tok.slice(2, -2)}</strong>);
    else if (tok.startsWith("`")) out.push(<code key={key}>{tok.slice(1, -1)}</code>);
    else out.push(<em key={key}>{tok.slice(1, -1)}</em>);
    last = m.index + tok.length;
  }
  if (last < text.length) out.push(text.slice(last));
  return out;
}

type Block =
  | { kind: "h"; text: string }
  | { kind: "p"; text: string }
  | { kind: "ul"; items: string[] }
  | { kind: "ol"; items: string[] };

function parse(src: string): Block[] {
  const blocks: Block[] = [];
  const lines = src.replace(/\r\n/g, "\n").split("\n");
  let para: string[] = [];

  const flushPara = () => {
    if (para.length) {
      blocks.push({ kind: "p", text: para.join(" ") });
      para = [];
    }
  };

  for (let i = 0; i < lines.length; i++) {
    const line = lines[i];
    const trimmed = line.trim();

    if (!trimmed) {
      flushPara();
      continue;
    }

    // Headings: every level renders as H3 — an assistant answer never outranks
    // the page title or a card title.
    const heading = /^#{1,6}\s+(.*)$/.exec(trimmed);
    if (heading) {
      flushPara();
      blocks.push({ kind: "h", text: heading[1] });
      continue;
    }

    const bullet = /^[-*+]\s+(.*)$/.exec(trimmed);
    if (bullet) {
      flushPara();
      const items = [bullet[1]];
      while (i + 1 < lines.length) {
        const next = /^[-*+]\s+(.*)$/.exec(lines[i + 1].trim());
        if (!next) break;
        items.push(next[1]);
        i++;
      }
      blocks.push({ kind: "ul", items });
      continue;
    }

    const ordered = /^\d+[.)]\s+(.*)$/.exec(trimmed);
    if (ordered) {
      flushPara();
      const items = [ordered[1]];
      while (i + 1 < lines.length) {
        const next = /^\d+[.)]\s+(.*)$/.exec(lines[i + 1].trim());
        if (!next) break;
        items.push(next[1]);
        i++;
      }
      blocks.push({ kind: "ol", items });
      continue;
    }

    para.push(trimmed);
  }
  flushPara();
  return blocks;
}

export default function Markdown({ children }: { children: string }) {
  const blocks = parse(children);
  return (
    <div className="md">
      {blocks.map((b, i) => {
        const key = `b${i}`;
        if (b.kind === "h") return <h3 key={key}>{inline(b.text, key)}</h3>;
        if (b.kind === "p") return <p key={key}>{inline(b.text, key)}</p>;
        const items = b.items.map((it, j) => <li key={`${key}-${j}`}>{inline(it, `${key}-${j}`)}</li>);
        return b.kind === "ul" ? <ul key={key}>{items}</ul> : <ol key={key}>{items}</ol>;
      })}
    </div>
  );
}
