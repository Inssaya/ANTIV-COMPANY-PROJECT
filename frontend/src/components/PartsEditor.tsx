// Built by Yassine Sinif - AI & Data Engineer Intern - Aptiv, Tangier
// Development period: 1 July 2026 - 21 August 2026

import { useState } from "react";
import type { InterventionPart } from "../types";
import { Button, Pill } from "../ui";

export interface PartDraft {
  part_name: string;
  quantity: number;
}

/**
 * Spare-parts consumption editor (free text + quantity). NOT stock management —
 * just a log of what was used, mirroring the Excel "PIECES DE RECHANGE" / "QTY".
 */
export default function PartsEditor({
  parts,
  onChange,
}: {
  parts: PartDraft[];
  onChange: (parts: PartDraft[]) => void;
}) {
  const [name, setName] = useState("");
  const [qty, setQty] = useState("1");

  const add = () => {
    const trimmed = name.trim();
    const q = Number(qty);
    if (!trimmed || !(q > 0)) return;
    onChange([...parts, { part_name: trimmed, quantity: q }]);
    setName("");
    setQty("1");
  };

  const remove = (i: number) => onChange(parts.filter((_, idx) => idx !== i));

  return (
    <div className="stack-sm">
      {parts.length > 0 && (
        <div className="row">
          {parts.map((p, i) => (
            <Pill key={i} tone="neutral">
              {p.part_name} ×{p.quantity}
              <button
                type="button"
                className="pill-remove"
                title={`Remove ${p.part_name}`}
                aria-label={`Remove ${p.part_name}`}
                onClick={() => remove(i)}
              >
                ✕
              </button>
            </Pill>
          ))}
        </div>
      )}
      <div className="parts-add">
        <input
          placeholder="Spare part (e.g. Douille de piker)"
          aria-label="Spare part name"
          value={name}
          onChange={(e) => setName(e.target.value)}
          onKeyDown={(e) => { if (e.key === "Enter") { e.preventDefault(); add(); } }}
        />
        <input
          type="number"
          min="0"
          step="0.5"
          title="Quantity"
          aria-label="Quantity"
          value={qty}
          onChange={(e) => setQty(e.target.value)}
        />
        <Button icon="plus" disabled={!name.trim()} onClick={add}>
          Add
        </Button>
      </div>
    </div>
  );
}

/** Convert the API's InterventionPart[] into editable drafts. */
export function toDrafts(parts: InterventionPart[]): PartDraft[] {
  return parts.map((p) => ({ part_name: p.part_name, quantity: p.quantity }));
}
