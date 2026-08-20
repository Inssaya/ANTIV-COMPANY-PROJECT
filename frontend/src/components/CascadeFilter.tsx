// Built by Yassine Sinif - AI & Data Engineer Intern - Aptiv, Tangier
// Development period: 1 July 2026 - 21 August 2026

import { useCached } from "../cache";
import type { Equipment, Line, Project } from "../types";
import { useI18n } from "../i18n";
import { Field, Select } from "../ui";
import { Icon } from "../ui/icons";
import { isoWeek, isoWeekMonday } from "../util";

export interface Scope {
  projectId: string;
  lineId: string;
  equipmentId: string;
}

export const EMPTY_SCOPE: Scope = { projectId: "", lineId: "", equipmentId: "" };

/**
 * Shared cascading Project → Line → Equipment filter. Renders three labelled
 * selects meant to sit inside a FilterBar's "Scope" group.
 * Changing project clears line+equipment; changing line clears equipment.
 */
export default function CascadeFilter({
  value,
  onChange,
  includeInactiveEquipment = false,
}: {
  value: Scope;
  onChange: (v: Scope) => void;
  includeInactiveEquipment?: boolean;
}) {
  const { t } = useI18n();
  // Cached: these three lists are re-requested by every page that mounts a
  // filter bar, and they are the same lists every time.
  const [projects] = useCached<Project[]>("/api/catalogue/projects", []);
  const [lines] = useCached<Line[]>("/api/catalogue/lines", []);
  const [equipment] = useCached<Equipment[]>(
    `/api/catalogue/equipment${includeInactiveEquipment ? "?include_inactive=true" : ""}`,
    [],
  );

  const filteredLines = value.projectId ? lines.filter((l) => l.project_id === Number(value.projectId)) : lines;
  const filteredEquipment = value.lineId ? equipment.filter((e) => e.line_id === Number(value.lineId)) : equipment;

  return (
    <>
      <Select
        label={t("common.project")}
        value={value.projectId}
        onChange={(e) => onChange({ projectId: e.target.value, lineId: "", equipmentId: "" })}
      >
        <option value="">{t("common.all")}</option>
        {projects.map((p) => (
          <option key={p.id} value={p.id}>{p.name}</option>
        ))}
      </Select>
      <Select
        label={t("common.line")}
        value={value.lineId}
        onChange={(e) => onChange({ ...value, lineId: e.target.value, equipmentId: "" })}
      >
        <option value="">{t("common.all")}</option>
        {filteredLines.map((l) => (
          <option key={l.id} value={l.id}>{l.name}</option>
        ))}
      </Select>
      <Select
        label={t("common.equipment")}
        value={value.equipmentId}
        onChange={(e) => onChange({ ...value, equipmentId: e.target.value })}
      >
        <option value="">{t("common.all")}</option>
        {filteredEquipment.map((eq) => (
          <option key={eq.id} value={eq.id}>{eq.name}</option>
        ))}
      </Select>
    </>
  );
}

/** Touch-friendly ISO-week stepper: ◀ CW n · year ▶, sharing the control height. */
export function WeekPicker({
  year,
  cw,
  onChange,
}: {
  year: number;
  cw: number;
  onChange: (v: { year: number; cw: number }) => void;
}) {
  const step = (deltaDays: number) => {
    const monday = isoWeekMonday(year, cw);
    monday.setUTCDate(monday.getUTCDate() + deltaDays);
    onChange(isoWeek(monday));
  };

  return (
    <Field label="Week">
      <div className="week-stepper">
        <button className="week-step-btn" aria-label="Previous week" onClick={() => step(-7)}>
          <Icon name="chevronLeft" size={16} />
        </button>
        <span className="week-stepper-value">CW {cw} · {year}</span>
        <button className="week-step-btn" aria-label="Next week" onClick={() => step(7)}>
          <Icon name="chevronRight" size={16} />
        </button>
      </div>
    </Field>
  );
}
