<!-- Built by Yassine Sinif - AI & Data Engineer Intern - Aptiv, Tangier -->
<!-- Development period: 1 July 2026 - 21 August 2026 -->

# Report review — running notes

Working notes for the two reports in this folder.

---

## Status

| Document | Language | Pages | Build | Review |
|---|---|---|---|---|
| `brief/main-en.pdf` | English | 14 | ✅ compiles | not started |
| `brief/main-fr.pdf` | French | 14 | ✅ compiles | not started |
| `detailed/main-en.pdf` | English | 85 | ✅ compiles | **final — all findings closed** |
| `detailed/main-fr.pdf` | French | — | not written | pending, not yet requested |

**Last session:** 2026-08-19. The three findings below are closed, plus a new
self-hosting chapter and an account-recovery section were added covering work
done since the last pass. Declared final by the author for this English
edition.

---

## Findings — detailed report (English) — all closed

### 1. Figure 2.2 — organisational structure · *accuracy* — ✅ removed

Was extracted from `RapportStageFInal.pdf` (FIGURE 1.1); depicted the company's
team structure, which could not be verified by either the reviewer or the
document. Removed outright rather than corrected — the surrounding chapter
(context and requirements) reads fine without it.

### 2. Table 2.1 — rights matrix · *factual error* — ✅ fixed

"Correct a past intervention" showed *Technician: No*, which was wrong. The
real rule, confirmed against `routers/interventions.py::correct_intervention`,
is ownership-based rather than role-based: a technician may correct **their
own** interventions (audited); an administrator may correct **any**. The table
now says so explicitly ("Own only" vs "Any"), a new decision box explains why
ownership rather than role is the boundary, and the same fix was applied
everywhere the old claim was repeated: the API reference (`PATCH
/interventions/{id}` and `GET /interventions/{id}/audit` are now marked as
available to any authenticated user, with the ownership rule noted), and the
screens table in the front-end chapter (which did not actually repeat the
error, but was checked).

### 3. Figure 4.1 — use-case diagram · *extraction defect* — ✅ confirmed fixed

Visually re-inspected `13-usecase-technician.png`, `14-usecase-admin.png`,
`15-class-diagram.png` and `12-architecture.png` at full resolution: all four
are complete, with their title bars, actor labels and box borders intact. This
had already been resolved by a later revision of the extractor (the
"settle" iteration that grows the crop box to include intersecting text,
committed before this note was written) — the finding was stale, describing an
earlier extraction attempt whose output had since been replaced on disk.

---

## Work done since the last review pass (this session)

Not part of the original three findings, but landed in the same final pass:

- **New Chapter 12, "Hosting it yourself."** Documents what the platform needs
  to be self-hosted, and is explicit that DNS/mail-routing/firewall changes on
  `aptiv.com` were deliberately **not** made from an internship account —
  those are IT's decision, not a technical gap. Covers:
  - Minimum requirements and first-install steps.
  - Outbound email in detail: the `ENETUNREACH` / errno-101 signature that
    means "this host blocks outbound SMTP" (Render, Heroku, Fly and similar
    all do), the HTTPS-provider alternative, the sender-verification
    difference between providers (Brevo/SendGrid accept a personal address;
    Resend requires a verified domain), and the SPF/DKIM/DMARC trap where a
    corporate domain's own strict DMARC policy silently drops mail sent
    through an unlisted third party — invisible to the application, because
    the rejection happens at the recipient, after the provider already
    reported success. Three options are laid out (internal relay, authenticate
    the company domain, use a dedicated domain), each tagged with who has to
    decide it.
  - Backup storage on a host with no persistent disk, and why on-demand
    backup streams straight to the browser instead of depending on one.
  - A closing checklist for whoever deploys it next.
- **Deployment chapter reframed.** "On-premise — the production proposal" /
  "Hosted copy — for review only" read as if one path were already chosen.
  Both are now presented as tested, with the hosting decision explicitly left
  to IT — the on-premise option is not claimed to be the production topology,
  it's documented as the option with the fewest external dependencies.
- **New §5.x, "Account recovery and verification."** Documents the
  self-service password reset (8-digit emailed code, single-use, 15-minute
  expiry, 5-attempt burn), why unknown addresses are now rejected outright
  rather than answered vaguely (a deliberate trade against the usual
  enumeration-resistance advice, reasoned through in a decision box), email
  verification as a non-gating flag, and why deletion is soft-only (a user is
  referenced by segments and audit entries on *other* people's interventions;
  hard deletion would cascade through someone else's history).
- **Attribution footer** ("Yassine Sinif — Intern") added to every body page,
  via `preamble.tex`, absent from the cover and front matter (which already
  carry full attribution). Verified programmatically across all 85 pages —
  zero body pages missing it, zero front-matter pages wrongly carrying it.
- **Cover date corrected** to the actual internship period, 1 July – 21 August
  2026.
- **A pre-existing broken cross-reference found and fixed**: `Section~\ref{sec:integration-api}`
  in the architecture chapter pointed at a label that was never defined,
  rendering as a literal `??` in the PDF. Retargeted to the API reference
  appendix, which is what the surrounding sentence actually describes. Found
  by scanning the compiled PDF text for literal `??` — LaTeX's own "undefined
  reference" warning uses lowercase and a phrasing that a naive case-sensitive
  grep can miss, which is exactly what happened on the first pass here. Worth
  remembering: always re-check case-insensitively, or just grep the rendered
  output for `??` directly.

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
- **Outbound email is provider-neutral** (`EMAIL_PROVIDER`: smtp / resend /
  brevo / sendgrid), for the same reason the LLM endpoint is configurable —
  moving between them is an environment change, never a code change. SMTP
  fails with errno 101 on most managed hosts; see Chapter 12.
- **The reports correctly spell the company "Aptiv."** If that reads as
  inconsistent with the repository — the local folder is `projectAntiv` and
  both GitHub remotes are named `ANTIV-COMPANY-PROJECT` /
  `PROJECT-Antiv-` — it isn't a document error. "Antiv" was a typo made on day
  one of the internship, never caught, and it's the repo naming that's wrong,
  not the reports. Full explanation at the top of `guidENgineeryassine.md`.
  Do not "fix" the reports to match the repo name.

---

## Build

No TeX installation is required on the machine that reviews these — the PDFs
are committed. To rebuild:

```bash
cd report/brief      # or report/detailed
tectonic -X compile main-en.tex
tectonic -X compile main-fr.tex   # brief only — detailed has no French version yet
```

Layout lives in `preamble.tex`, shared between language files where more than
one exists, so a visual change applies to both. Authored diagrams live in
`diagrams.tex` (brief) and take their text from `\lbl…` commands defined per
language — one drawing, two languages.

A missing figure renders as a labelled frame instead of breaking the build, so
the documents always compile.

**After any edit to the detailed report:** re-check for broken references by
searching the compiled PDF's text for a literal `??`, not just by grepping the
build log for "undefined" — see the entry above for why the log-only check
missed one.

## Open, not yet requested

- `detailed/main-fr.pdf` does not exist. The brief has both languages; the
  detailed report is English-only. Not started because it has not been asked
  for — flagging so it isn't assumed done.
