# Report review — running notes

Working notes for the two reports in this folder. Findings are recorded as they
come in; nothing is changed until a review pass is complete, so that a fix does
not shift page numbers under an ongoing read.

---

## Status

| Document | Language | Pages | Build | Review |
|---|---|---|---|---|
| `brief/main-en.pdf` | English | 14 | ✅ compiles | not started |
| `brief/main-fr.pdf` | French | 14 | ✅ compiles | not started |
| `detailed/main-en.pdf` | English | 79 | ✅ compiles | **in progress — at page 26** |
| `detailed/main-fr.pdf` | French | — | not written | — |

**Last review session:** 2026-08-02, reached page 26 of the detailed report.

---

## Open findings — detailed report (English)

Not yet actioned. Waiting for the full review pass to finish.

### 1. Figure 2.2 — organisational structure · *accuracy*

Extracted from `RapportStageFInal.pdf` (FIGURE 1.1). It depicts the team
structure inside the company, and that structure cannot be confirmed.

**Proposed action:** remove the figure rather than attempt to correct it.
Neither the reviewer nor the document can verify it, and an unverifiable
organisational claim adds risk without adding engineering value. The chapter
reads fine without it.

### 2. Table 2.1 — rights matrix · *factual error*

The row **"Correct a past intervention"** shows *Technician: No*. This is
wrong — technicians can correct an intervention.

**Proposed action:** correct the cell, then check every other place that leans
on the same claim, because it was stated more than once:

- `detailed/main-en.tex` — Table 2.1 (rights matrix)
- `detailed/main-en.tex` — Appendix A, API reference: `PATCH /interventions/{id}`
  and `GET /interventions/{id}/audit` are both marked **A** (admin-only)
- `detailed/main-en.tex` — Chapter 6, the screens table, which lists correction
  under the administrator's capabilities

Before editing, confirm the real rule against `routers/interventions.py` — in
particular whether a technician may correct **any** intervention or only their
own, since the matrix needs to say which.

### 3. Figure 4.1 — use-case diagram · *extraction defect*

Clipped at the top; the title bars of the left and right boxes are unreadable.

**Cause:** the crop takes vector drawings *below* the running-header floor,
which is set at 12 % of page height. The diagram's title bars sit above that
line and are cut off.

**Proposed action:** raise the floor for this figure (or detect the header band
rather than assuming a fixed fraction) in
`scratchpad/extract_figs.py`, re-extract, and re-check the other extracted
diagrams for the same clipping.

---

## Notes carried from earlier work

Things already decided, recorded so they are not re-litigated:

- **Diagrams stay in French in both language versions.** They are the single
  source artefact; redrawing them per language would create two copies of one
  diagram that could drift apart. The English document says so in a note.
- **Predictive lift figures (≈2.2× / ≈2.4×) are from simulated data**, not the
  plant. Both reports state this explicitly. Do not let a later edit soften it.
- **The performance chapter documents two compounding causes** — an N+1 in the
  application (fixed) and a transatlantic hosting split (documented, not
  fixed). Do not reduce it to one cause.
- **The seeder is opt-in** (`SEED_TEST_DATA`, default false) so a real plant
  never receives 1500 demo interventions.

---

## Build

No TeX installation is required on the machine that reviews these — the PDFs
are committed. To rebuild:

```bash
cd report/brief      # or report/detailed
tectonic -X compile main-en.tex
tectonic -X compile main-fr.tex
```

Layout lives in `preamble.tex`, shared between the two language files, so a
visual change applies to both. Authored diagrams live in `diagrams.tex` and take
their text from `\lbl…` commands defined per language — one drawing, two
languages.

A missing figure renders as a labelled frame instead of breaking the build, so
the documents always compile.
