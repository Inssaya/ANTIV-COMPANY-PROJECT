<!-- Built by Yassine Sinif - AI & Data Engineer Intern - Aptiv, Tangier -->
<!-- Development period: 1 July 2026 - 21 August 2026 -->

# SYSTEM OVERHAUL: UX/UI REDESIGN REPORT FOR CLAUDE CODE

> **Scope guardrail for the implementing agent:** Do **not** change data models, routes, business logic, calculations (MTTR/MTBF/availability/downtime), or feature behavior. This is a **presentation-layer refactor only** — layout, spacing, typography, color, component structure, and responsiveness. Every existing page, filter, table column, form field, and action must survive the redesign 1:1.

**Product context:** Internal **Predictive Maintenance** web app. Persistent left sidebar + main content shell. Audited pages: Dashboard, Predictions, Assistant, Interventions, Manual entry, Profile.

---

## PART 1: PAGE-BY-PAGE DETAILED AUDIT

### Page 1 — Dashboard

**Navigation & Header**
- The sidebar logo block ("Maintenance") and the header title ("Dashboard") both consume a tall band of vertical space with no shared baseline, so the top ~90px reads as two disconnected zones.
- The header row mixes a large title, a muted subtitle, and two outline action buttons (`KPI report`, `Interventions`) with inconsistent vertical alignment — buttons float slightly high relative to the title's optical center.
- `KPI report` and `Interventions` use a download-glyph-then-label pattern but are styled as plain bordered buttons identical in weight to each other; there is no primary/secondary distinction.

**Layout & Alignment**
- The **filter bar** is a single flat white card holding 6 controls (Period, Week, Group by, Project, Line, Equipment) with uneven field widths and no visual grouping between "time controls" (Period/Week) and "scope controls" (Project/Line/Equipment). The `◄ CW 29 · 2026 ►` stepper is cramped against the Week label.
- The **5 KPI cards** are equal-width but their internal spacing is loose: label, big number, and caption are vertically far apart, wasting card height and weakening the number as the hero element.
- The **KPIs-per-project table** has very tall rows (excess vertical padding) and left-aligned numeric columns (Interventions, Planned H, MTTR, MTBF, etc.), which is a readability flaw — numbers should be right-aligned/tabular for column-scanning.
- Charts (Pareto, failure types) are pushed below the fold with no consistent card header treatment shared with the table above.

**Visual Clutter / Dated feel**
- Three different container radii and shadow depths appear across the filter card, KPI cards, and table — no unified card token.
- Blue (`#2563EB`-ish) is used simultaneously for the active nav item, chart bars, and button accents with no hierarchy, so everything competes.
- Muted caption text under numbers ("selected period", "vs planned time (approx.)") is nearly the same gray as borders → low contrast, feels washed out.

---

### Page 2 — Predictions (Predictive maintenance)

**Navigation & Header**
- Here the primary action (`Recompute now`) **is** a solid blue button — inconsistent with Page 1's outline buttons for equally-important actions. The button system is not standardized across pages.

**Layout & Alignment**
- The 4 status cards (Machines scored / High / Medium / Low risk) repeat the Dashboard KPI-card spacing problem (loose vertical rhythm).
- The **Failure risk table** is well-structured but: the colored left rail (red/orange/green severity spine) is a good idea executed with an abrupt full-height bar; `RISK` pills, `SCORE` progress bars, and text columns have inconsistent vertical alignment within a row.
- `SCORE` mini-bars vary in perceived weight vs. the risk pill color — two encodings (pill + bar + %) for the same variable is redundant.

**Visual Clutter**
- Status colors (High = red, Medium = orange) are applied as raw saturated text colors on the numbers, which clashes with the calmer blue UI and looks alarm-heavy.

---

### Page 3 — Assistant (Chat)

**Layout & Alignment**
- Chat bubbles run nearly edge-to-edge of the content column; the user bubble (solid blue) and assistant bubble (white card) have different corner radii and padding, breaking rhythm.
- The **composer** (input + `Send`) sits in a bordered card but the input and the gray `Send` button have mismatched heights and the Send button is a flat gray that reads as *disabled* even when active.
- The "Based on N data lookups ▾" disclosure is visually detached and low-contrast.

**Visual Clutter**
- Raw markdown artifacts (`**bold**`, `### heading`) appear to render inconsistently inside bubbles — heading vs body sizing inside assistant messages is not typographically controlled.

---

### Page 4 — Interventions (Data table)

**Navigation & Header**
- Subtitle crams status text ("30 loaded (more available)") into descriptive prose instead of a discrete count/pagination affordance.

**Layout & Alignment**
- The **filter card** (Project, Line, Equipment, Technician, From, To) again uses uneven control widths; date inputs (`dd/mm/yyyy`) are visually heavier than the selects.
- The **table** has generous row height but inconsistent column alignment: timestamps, technician, CW (a number, left-aligned), project, line, equipment, type pill, failure, repair time. `CW` and `REPAIR TIME` are numeric/duration and should be tabular-aligned.
- Small inline badges (the "🔧1" parts count, the "👥2" technician count) are cramped against equipment/time text with no spacing token.

**Visual Clutter**
- `TYPE` pills (Corrective/Preventive) use two different pale fills that are hard to distinguish at a glance; no semantic color legend.

---

### Page 5 — Manual entry (Stepped form)

**Layout & Alignment**
- Numbered step badges (1–5) are a nice pattern but the form card is **massively left-weighted**: the content column is narrow while huge empty space sits to its left, wasting ~40% of the viewport. Poor use of real estate.
- Field rows are inconsistent: single full-width selects (Project/Line/Equipment) sit above a tight multi-control row (Date + time + technician + time-range) with different gaps and heights.
- The "Who worked on it" row packs a select + date + two time pickers + arrow into one line with no labels on the sub-fields → ambiguous.

**Visual Clutter**
- Helper text under the row is long-form prose in the same low-contrast gray, easy to miss.

---

### Page 6 — Profile

**Layout & Alignment**
- The blue gradient banner is decorative-only and eats a large block of vertical space while carrying zero information — dated "social profile" trope.
- The 4 detail tiles (Email/Phone/Member since/Role) are fine but float in a huge empty page; the content stops abruptly leaving 60% of the screen blank.

**Visual Clutter**
- The saturated blue gradient conflicts with the otherwise neutral, calm palette used elsewhere.

### Cross-cutting issues (all pages)
1. **No unified button system** (outline vs solid vs gray used interchangeably for same-priority actions).
2. **No card token** — radius, shadow, padding, and border color drift page to page.
3. **Numeric data is left-aligned** in tables (should be tabular/right-aligned).
4. **Low-contrast muted text** for captions and helper copy.
5. **Wasted horizontal/vertical space** on Manual entry and Profile.
6. **Color has no hierarchy** — one blue does nav-active, primary action, and data-viz.

---

## PART 2: THE UNIFIED GLOBAL SOLUTION (THE DESIGN SYSTEM)

Implement as CSS custom properties on `:root` (or Tailwind theme extension). Names below are the canonical tokens the code should reference.

### 1. Color Theory & Palette

Cool-neutral base, one disciplined brand blue, semantic status colors reserved **only** for status.

| Token | HEX | Usage |
|---|---|---|
| `--brand-600` | `#2563EB` | Primary buttons, active nav, key links |
| `--brand-700` | `#1D4ED8` | Primary button hover / pressed |
| `--brand-50` | `#EFF4FF` | Active nav background, subtle brand tint |
| `--bg-app` | `#F7F8FA` | App background (content area) |
| `--bg-surface` | `#FFFFFF` | Cards, tables, sidebar |
| `--bg-subtle` | `#F1F3F5` | Table header row, hover rows, input fill |
| `--border` | `#E5E7EB` | All 1px borders, dividers |
| `--border-strong` | `#D1D5DB` | Input borders, focus-adjacent |
| `--text-primary` | `#111827` | Headings, table values, big numbers |
| `--text-secondary` | `#4B5563` | Body, labels |
| `--text-muted` | `#6B7280` | Captions, helper text (min contrast AA) |
| `--success-600` | `#16A34A` | Low risk / healthy |
| `--success-50` | `#ECFDF3` | Success pill bg |
| `--warning-600` | `#D97706` | Medium risk / watch |
| `--warning-50` | `#FFFAEB` | Warning pill bg |
| `--danger-600` | `#DC2626` | High risk / act now |
| `--danger-50` | `#FEF2F2` | Danger pill bg |
| `--info-600` | `#0891B2` | Neutral/info pills (e.g. Preventive) |

**Rules:**
- Data-viz (chart bars) uses `--brand-600` for the primary series and `--text-muted` (or a `--brand-200` `#BFD3FF`) for secondary series — **not** the same blue as buttons at full strength competing side by side.
- Status colors appear **only** on pills and severity rails, never as raw text color on large numbers. Use the `-600` text on the `-50` fill for pills.
- Kill the Profile gradient; replace with a flat `--bg-surface` header + `--brand-50` avatar ring.

### 2. Typography Scale

Font stack: `Inter, system-ui, -apple-system, "Segoe UI", sans-serif`. Enable `font-feature-settings: "tnum" 1` (tabular numbers) globally for tables/metrics.

| Role | Size / Line-height | Weight | Token |
|---|---|---|---|
| Page title (H1) | 24px / 32px | 700 | `--text-2xl` |
| Section / card title (H2) | 18px / 26px | 600 | `--text-lg` |
| Subsection (H3) | 15px / 22px | 600 | `--text-md` |
| Metric number (hero) | 30px / 36px | 700, `tnum` | `--text-metric` |
| Body | 14px / 22px | 400 | `--text-base` |
| Table cell | 14px / 20px | 400 (values 500) | `--text-base` |
| Label / column header | 12px / 16px, `letter-spacing:.04em`, uppercase | 600 | `--text-xs-caps` |
| Caption / helper | 13px / 18px | 400, color `--text-muted` | `--text-sm` |

**Rules:** exactly one H1 per page (the page title). Card titles are H2. Kpi captions use `--text-sm`. Uppercase micro-labels use `--text-xs-caps` (this matches the existing `PROJECT / INTERVENTIONS` table headers — keep that, standardize it).

### 3. Spacing & Layout Grid

Strict **4px base scale**. All margins, paddings, gaps reference these tokens:

```
--space-1: 4px    --space-2: 8px    --space-3: 12px
--space-4: 16px   --space-5: 20px   --space-6: 24px
--space-8: 32px   --space-10: 40px  --space-12: 48px
```

**Radii**
```
--radius-sm: 6px    (inputs, pills → pills use 9999px)
--radius-md: 10px   (cards, tables, buttons)
--radius-pill: 9999px (status pills, filter chips)
```

**Elevation (one shadow, one card)**
```
--shadow-card: 0 1px 2px rgba(16,24,40,.06), 0 1px 3px rgba(16,24,40,.04);
--card: bg --bg-surface, border 1px --border, radius --radius-md,
        padding --space-6, shadow --shadow-card;
```

**Layout shell**
- Sidebar: fixed `256px` width, `--bg-surface`, right border `--border`.
- Content: `--bg-app`, max content width `1200px`, page padding `--space-8` (32px) top/sides on desktop, `--space-4` on mobile.
- Vertical rhythm between major blocks (header → filter → cards → table): `--space-6` (24px).
- Card grids use CSS Grid with `gap: var(--space-4)`.

---

## PART 3: STRUCTURAL NAVIGATION REWRITE

### The New Pattern — Refined collapsible left sidebar + slim utility top bar

The existing left sidebar is the correct pattern for an internal tool; the fix is **tightening and organizing it**, not replacing it.

1. **Slim the sidebar to 256px** with `--space-2` vertical padding between items, 40px item height, 20px icons, 8px icon→label gap. Active item = `--brand-50` bg, `--brand-600` text + 3px left accent bar in `--brand-600`.
2. **Add a collapse toggle** (icon-only 72px rail ↔ 256px expanded), state persisted. Collapsed shows icons + tooltips.
3. **Group the nav into sections** with `--text-xs-caps` section dividers (see IA below).
4. **Introduce a slim top utility bar (56px)** inside the content area for page-level context: breadcrumb/page title on the left, global actions (page primary action, search, notifications) on the right. This removes the current oversized per-page header band and unifies where actions live.
5. **Pin the user block** (Administrator / Log out) to the sidebar footer, condensed to a single avatar + name row with a kebab/overflow for Log out — reclaims the current bulky two-line + full-width button footer.

### Information Architecture (re-categorized)

```
── WORKSPACE ──────────────
  Dashboard          (overview / KPIs)
  Predictions        (predictive maintenance)
  Assistant          (AI chat)

── OPERATIONS ─────────────
  Interventions      (audited log)
  Manual entry       (record intervention)
  Reports            (exports)

── ADMIN ──────────────────
  Management         (config / masters)

── (sidebar footer) ───────
  [avatar] Administrator  ▸ Profile · Log out
```

- **Primary links:** Dashboard, Predictions, Assistant, Interventions, Manual entry (daily work).
- **Secondary utilities:** Reports, Management.
- **User settings:** Profile + Log out collapse into the footer user menu (frees a full nav slot and de-clutters).

---

## PART 4: FRONTEND IMPLEMENTATION GUIDE FOR CLAUDE CODE

> Assumes a component framework (React/Vue/Svelte) + either Tailwind or CSS Modules. Token names from Part 2 are the source of truth. Do not hardcode hex/px values in components — reference tokens.

### 1. Component Structure (build/refactor these reusable primitives first)

| Component | Props / Variants | Replaces |
|---|---|---|
| `AppShell` | `sidebar`, `topbar`, `children` | Page-level flex layout |
| `Sidebar` | `collapsed`, `sections[]`, `activeRoute` | Current sidebar |
| `NavItem` | `icon`, `label`, `active`, `href` | Nav links |
| `TopBar` | `title`, `breadcrumb`, `actions[]` | Oversized page headers |
| `PageHeader` | `title`, `subtitle`, `actions` | Per-page title blocks |
| `Button` | `variant: primary \| secondary \| ghost \| danger`, `size: sm \| md`, `icon` | All buttons (fixes inconsistency) |
| `Card` | `title?`, `actions?`, `padding` | All white containers |
| `StatCard` | `label`, `value`, `caption`, `trend?`, `status?` | KPI cards (Dashboard/Predictions) |
| `FilterBar` | `groups[]` (grouped controls) | Filter cards |
| `Select` / `DateInput` / `TimeInput` | shared height 40px, `--radius-sm` | Form + filter controls |
| `DataTable` | `columns[]` (with `align`, `type`), `rows`, `sortable`, `pagination` | Interventions / KPI / Predictions tables |
| `Pill` | `tone: success \| warning \| danger \| info \| neutral` | Risk + type badges |
| `ProgressBar` | `value`, `tone` | Prediction score bars |
| `SeverityRail` | `level` | Prediction row left rail |
| `ChatBubble` | `role: user \| assistant`, `children` | Assistant messages |
| `Composer` | `onSend`, `disabled` | Assistant input |
| `FormStep` | `index`, `title`, `children` | Manual entry steps |
| `EmptyState` | `icon`, `title`, `hint` | Fill blank pages |

**Standardize buttons now:** `primary` = solid `--brand-600`; `secondary` = white + `--border`; `ghost` = transparent; `danger` = `--danger-600`. Every page uses exactly one `primary` action.

### 2. Layout Blueprint (page-by-page reconstruct)

**Global shell**
```
AppShell = flex row
  ├─ Sidebar (fixed 256px, collapsible → 72px)
  └─ Main (flex-1, min-width:0)
       ├─ TopBar (sticky, 56px)
       └─ Page (max-width 1200px, margin-inline auto, padding 32px)
```

**Page 1 — Dashboard**
- `PageHeader` (title + subtitle left, `secondary` KPI report / Interventions actions right, vertically centered).
- `FilterBar` with **two labeled groups**: `Time` (Period, Week-stepper) | `Scope` (Group by, Project, Line, Equipment). Controls in a CSS grid `grid-template-columns: repeat(auto-fit, minmax(160px,1fr)); gap:16px`.
- `StatCard` row: `grid-template-columns: repeat(5, 1fr); gap:16px`. Tighten card internals: label (`--text-xs-caps`) → value (`--text-metric`, mt `--space-1`) → caption (`--text-sm`, mt `--space-1`).
- KPIs-per-project `DataTable`: numeric columns `align:right` + `tnum`; row height 44px; header row `--bg-subtle`.
- Charts row: two equal `Card`s `grid-template-columns: 1fr 1fr; gap:16px`, each with a `Card` title matching the table.

**Page 2 — Predictions**
- `PageHeader` with a single `primary` `Recompute now` action.
- 4× `StatCard`, `repeat(4,1fr)`. Risk counts use `status` prop → colored `Pill`, not raw colored numbers.
- `DataTable` with `SeverityRail` as a 4px left cell border per row; `Pill` for RISK; `ProgressBar` for SCORE (remove the redundant %—keep bar + tooltip, or keep % and drop the pill's redundancy). Numeric cols right-aligned.

**Page 3 — Assistant**
- Center a `680px` max-width conversation column. `ChatBubble` variants: user = `--brand-600` bg / white text / `--radius-md` with tail; assistant = `--bg-surface` + `--border`. Render markdown through a controlled renderer mapping `##`/`**` to H3/`strong` at the Part-2 type scale.
- `Composer` sticky at bottom of the column: input `flex-1` 44px min-height auto-grow, `primary` Send button matched height. Never gray-out an enabled Send.

**Page 4 — Interventions**
- `PageHeader` (title + count as a `Pill`/badge, not prose). `FilterBar` grid as Dashboard; date inputs share the 40px Select height.
- `DataTable`: `CW` and `REPAIR TIME` right-aligned + `tnum`; `TYPE` → `Pill tone=info/neutral`; inline part/tech counts wrapped in a `flex gap-1` badge cluster. Add sticky header + zebra hover (`--bg-subtle`).

**Page 5 — Manual entry**
- **Center the form**, `max-width: 720px`, `margin-inline:auto` (kills the wasted left space). Optionally a 2-col shell: form (720px) + right rail summary/help card on ≥1024px.
- Each step = `FormStep` with numbered badge. Use a responsive field grid: full-width selects stack; the "Who worked on it" row becomes a labeled sub-grid `grid-template-columns: 1fr 140px 120px 24px 120px` with visible micro-labels (Technician / Date / From / → / To).
- Helper text → `--text-sm` in a subtle `--bg-subtle` note block, not loose prose.

**Page 6 — Profile**
- Remove gradient banner. `Card` header: avatar (ring `--brand-50`), name (H1-in-card), role `Pill`.
- 4 detail tiles in `grid-template-columns: repeat(auto-fit, minmax(200px,1fr)); gap:16px`.
- Fill the empty page with a second `Card`: "Preferences / Security" or an `EmptyState` — do not leave 60% blank. (Confirm content with product owner before inventing fields; placeholder section is acceptable.)

### 3. Clean Code Instructions

- **CSS variables first:** declare all Part-2 tokens on `:root`. If Tailwind, map them in `theme.extend` (colors, spacing, borderRadius, boxShadow, fontSize) so classes stay semantic (`bg-surface`, `text-muted`, `rounded-md`).
- **Layout:** Flexbox for the app shell and toolbars; **CSS Grid** for all card rows, filter bars, table-less multi-column areas (`repeat(auto-fit, minmax(...))` for responsiveness). Use `gap` — never margins between siblings — so drag/reorder and responsive reflow stay clean.
- **Responsiveness:** breakpoints `sm 640 / md 768 / lg 1024 / xl 1280`. Sidebar auto-collapses to icon rail < `lg`, becomes an overlay drawer < `md`. StatCard grids drop `5→3→2→1` cols; DataTables get horizontal scroll containers < `md` with the first column sticky.
- **Numbers:** apply `font-variant-numeric: tabular-nums` on all metric/table numeric cells; right-align them via a `Column.align` prop, not per-cell classes.
- **A11y:** all interactive controls ≥ 40px hit height; focus-visible ring `2px --brand-600` at `2px` offset; pill colors paired with a text label (never color-only); contrast ≥ WCAG AA (that's why `--text-muted` is `#6B7280`, not lighter).
- **No inline hex/px** in components — token references only. One `Card`, one `Button`, one `Pill`, one `DataTable`; every page composes these. This is what makes the redesign maintainable and consistent across the six pages.
- **Migration order:** (1) tokens → (2) `Button`/`Card`/`Pill`/`DataTable` primitives → (3) `AppShell`+`Sidebar`+`TopBar` → (4) refactor pages in order Dashboard → Interventions → Predictions → Manual entry → Assistant → Profile. Ship page-by-page; behavior must remain byte-for-byte identical.
