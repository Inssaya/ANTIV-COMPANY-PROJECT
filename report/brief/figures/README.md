<!-- Built by Yassine Sinif - AI & Data Engineer Intern - Aptiv, Tangier -->
<!-- Development period: 1 July 2026 - 21 August 2026 -->

# Figures for the brief

Two sources: screenshots copied from `Desktop\SCreanShot` (renamed — LaTeX
dislikes spaces, and one original had one), and diagrams extracted from the
detailed internship report.

## Screenshots

| In the report | File | Original name |
|---|---|---|
| §3.1 technician | `01-repair-tech.jpeg` | `RepairPage-techACC-white-theme.jpeg` |
| §3.1 technician | `02-mobile-profile.jpeg` | `ProfileTECHNISIANVIEW-MobileVIEW -BLACKTHEM.jpeg` |
| §3.2 supervisor | `03-dashboard-kpis.png` | `dashboard1.png` |
| §3.2 supervisor | `04-dashboard-charts.png` | `dashboard2.png` |
| §3.2 supervisor | `05-intervention-list.png` | `ListOfIntervention-BlackTheme.png` |
| §3.5 administration | `06-correction-audit.png` | `COrrectionPageOfIntervention-white-theme.png` |
| §3.3 failure risk | `07-risk-list.png` | `FailurRisk-blacktheme-...png` |
| §3.3 failure risk | `08-risk-detail.png` | `RISK-DETAILED-white-theme.png` |
| §3.4 assistance | `09-assistant.png` | `ASSIST.png` |
| §3.4 assistance | `10-weekly-report-pdf.png` | `reportPdf-exemple.png` |
| §3.5 administration | `11-data-import.png` | `dataMangmentPage.png` |

## Diagrams — extracted from `RapportStageFInal.pdf`

| In the report | File | Source |
|---|---|---|
| §5.3 architecture | `12-architecture.png` | p.56, FIGURE 3.5 |
| §5.1 use cases | `13-usecase-technician.png` | p.50, FIGURE 3.1 |
| §5.1 use cases | `14-usecase-admin.png` | p.51, FIGURE 3.2 |
| §5.2 data model | `15-class-diagram.png` | p.83, FIGURE 4.2 |

These figures are **vector** in the source PDF (it embeds no raster images at
all), so each was rendered at 300 DPI from the bounding box of the vector
drawings sitting above its caption.

Two traps were hit doing this, worth knowing if the extraction is ever rerun
(`scratchpad/extract_figs.py`):

1. Merging *all* nearby text into the bounding box pulled in the source
   document's running header ("Chapitre 3 — EMSI Aptiv Tanger") and a paragraph
   of body text, which then appeared inside the figure.
2. Using the vector bounds alone clipped the actor labels ("Administrateur",
   "Technicien"), which straddle the edge of the drawing.

The working rule is: vector drawings only, plus text blocks that strictly
*intersect* that box, iterated until stable.

The diagrams are kept **in French in both language versions** — they are the
same artefacts the detailed report is built on, and redrawing them in English
would create two versions of one diagram that could drift apart. A note in the
English document says so.

## Not used

Held back to keep the brief short; good candidates for the detailed report:

`LoginPage.png` · `ManualEntry-blacktheme.png` · `DurringREpairPage-blackTHEME.jpeg` ·
`ManagePage-Sub-Plant-white.theme.png` · `ManageUSERS.png` · `Edit-machin-whiteplan.png` ·
`failurTypeTheme-white.png` · `weeklyrepportPAGE.png` · `EXEMPLEreport-webPage-whitetheme.png`

## Notes

- Every image is bounded on **both** axes with `keepaspectratio`, so a portrait
  phone capture cannot stretch the layout beside a landscape one.
- A missing file renders as a labelled frame rather than breaking the build.
- To add: `\figslot{file}{caption}{0.33}` (full width) or
  `\figpair{left}{right}{caption}` (side by side).
- The `·APTIV·` wordmark on the cover is set in type, matching `ui/Logo.tsx` —
  the application has no logo image file anywhere. Drop an official asset here
  and swap the `\aptivmark` macro if one becomes available.
