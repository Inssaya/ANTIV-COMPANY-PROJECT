<!-- Built by Yassine Sinif - AI & Data Engineer Intern - Aptiv, Tangier -->
<!-- Development period: 1 July 2026 - 21 August 2026 -->

# Predictive Maintenance Module — How It Works

*A guide to the failure-risk scoring module added to the platform. Two parts:*
*Part A is plain language you can explain to the maintenance team. Part B is the*
*technical detail for you and the IT department. Read Part A first — everything in*
*Part B is just the "how" behind the "what" in Part A.*

---

# PART A — For the maintenance team (plain language)

## 1. What problem does it solve?

Today maintenance is **reactive**: a machine breaks, then we fix it. Unplanned
stops hurt production. We already record every intervention (which machine, when,
what failed, how long it was down). The predictive module **reads that history and
estimates which machines are most likely to fail soon**, so the team can do
preventive work on the riskiest machines *before* they break.

It does **not** replace the technician's judgement. It produces a **prioritized
list** — "look at these machines first this week" — and, for every machine, it
**explains why** it was flagged. The team stays in control.

## 2. What you see on screen

Open **Predictions** in the sidebar (admin view). You get:

- **Four counters** at the top: how many machines are scored, and how many are
  High / Medium / Low risk.
- **A ranked list**, most dangerous machine first, each with a colored band:
  - 🔴 **Red = High risk** — act this week.
  - 🟠 **Orange = Medium risk** — keep watching.
  - 🟢 **Green = Low risk** — healthy, no action needed.
- A **score** (0–100%) = the estimated chance the machine fails **in the next 7
  days**. Higher = more urgent.
- Click any machine to open its **detail card**: its failure history, its average
  time-between-failures (MTBF), how long since it last failed, a small trend
  chart of its risk over time, and — most importantly — **the reasons** it is
  flagged.
- A **"How to read this list"** panel explains the whole idea in two sentences —
  use it when introducing the tool to someone new.

> **Note on the "Engineering tools" box at the bottom.** It is **collapsed by
> default and you never need it.** It holds setup/proof buttons for the engineer
> (generate demo data, run the backtest, train the ML model). The maintenance team
> only uses the ranked list above it. Nothing in that box changes your machines —
> it only changes how the system is calibrated or tested.

## 3. How to read a score (the important part: *why*)

Every score comes with its **top contributing factors**. Typical reasons:

| Factor shown | What it means in the field |
|---|---|
| **Days since last failure vs MTBF** | The machine has run *longer than usual* without a failure → it may be "overdue". |
| **Recent failures (90 days)** | It has broken down several times lately → it's in a bad patch. |
| **Failure pattern (Weibull shape)** | Its failures follow a *wear-out* pattern (they get more likely as it ages) rather than being purely random. |
| **Failure-rate trend** | It is failing *more and more often* over time → it's degrading. |

So a Red machine might read: *"Days since last failure: 34 d vs MTBF 15 d"* — i.e.
it usually fails every ~15 days, it's now been 34 days, so a failure is
statistically overdue. **You can always check the logic yourself** — that's the
whole point. No black box.

## 3b. Recording an intervention — what changed (and why it matters here)

The prediction is only as good as what we record. Two things on the entry screen
matter directly for it:

**1. Type of intervention — Corrective or Preventive.** This is now a explicit
switch on the form (it used to be guessed from the category name):

- 🔧 **Corrective** = the machine **broke down**. This is a *failure*: it feeds
  MTBF and the risk score.
- 🗓️ **Preventive** = **planned** maintenance. **Not** a failure — servicing a
  machine on schedule is not evidence it's about to break, so it is excluded
  from the risk maths.

> Getting this right is the single most important thing the team can do for
> prediction quality. Marking planned work as "corrective" makes a healthy machine
> look like it's failing constantly.

It is **independent of the failure category** (Mechanical, Electrical, …) — a
preventive job can still be categorised for KPI grouping.

**2. Stop time and the night shift.** You only pick the **time** — the system
works out the day. If you pick a time that hasn't happened yet today (e.g. it's
00:30 and you pick 11:30 PM), it understands the machine stopped **last night**
and says so under the picker. A repair that runs past midnight is handled
automatically: the clock keeps running and the finish time lands on the next day.

**3. In the Interventions list** each row has **Open** (see everything recorded:
times, downtime vs repair time, who worked, parts, corrections history),
**Correct** (fix an entry — audited), and **Delete** (admins only, with a
confirmation — it permanently removes the entry and changes the KPIs). The list
loads **100 rows at a time** with a *Load more* button, so a month with thousands
of interventions still opens instantly.

## 4. The daily/weekly ritual we propose

1. **Every night at 02:00** the system re-scores every machine automatically. In
   the morning the list is fresh.
2. **Once a week**, the team reviews the Red (and top Orange) machines together
   and decides which to service preventively.
3. After a couple of weeks, we compare "what it flagged" against "what actually
   failed" — this is the **shadow pilot** — and adjust the thresholds if needed.

You can also press **"Recompute now"** anytime to re-score immediately (for
example right after entering a batch of interventions).

## 5. Why you can trust it — the "lift" number

We tested the module on **24 months of history** by *rewinding time*: at each past
month we let it score the machines using only what was known then, then checked
who actually failed the following week. The headline result:

> **Lift ≈ 2×** — the machines it flags as High risk fail **about twice as often**
> as an average machine.

In plain terms: if you follow its top-10 list instead of picking machines at
random, you catch roughly twice as many real failures for the same effort. That is
the evidence we present to management.

## 6. About the data (confidentiality)

Everything runs **on the plant network only**. No machine data ever leaves the
site — no cloud, no internet. During development we used **synthetic (fake but
realistic) data** so nothing real was ever exposed. The exact same code then runs
on real data, on-premise. Nightly database backups continue as before.

---

# PART B — For you and IT (technical detail)

## 7. Where it lives in the codebase

Everything new is under `backend/app/predictive/` plus one router and the
frontend. It **reuses the existing tables** (equipment, interventions) and adds
three small ones. It follows the platform's existing pattern:
*pure math is separated from database code* (just like `app/kpi.py` vs
`routers/kpi.py`), so the math is unit-tested and can never silently drift.

```
backend/app/predictive/
├── reliability.py   PURE math: MTBF, MTTR, Weibull fit, P(fail in 7 days). No DB.
├── features.py      PURE: one machine's history + a date → a feature record. No DB.
├── engine.py        DATA: loads interventions, scores every machine, builds factors.
├── generator.py     Synthetic 24-month data generator (seeded, reproducible).
├── generate.py      CLI wrapper: `python -m app.predictive.generate`.
├── backtest.py      Rolling-origin backtest → precision / recall / LIFT.
├── ml.py            Level 2 ML classifier (LogReg / RandomForest) + joblib save/load.
├── service.py       Orchestration: score → persist (used by scheduler + API).
└── scheduler.py     APScheduler nightly cron (02:00 local time).

backend/app/routers/predictions.py      All the HTTP endpoints (admin-only).
backend/alembic/versions/0002_...py     The 3 new tables.
frontend/src/pages/admin/Predictions.tsx        The page.
frontend/src/components/RiskCard.tsx             The ranked list + score bars.
frontend/src/components/MachineRiskDetail.tsx    The click-through detail card.
```

## 8. The two engine levels

The CDC asks for two levels, and the module ships with both. Which one is used is
recorded per prediction (`model_version`) so audits are exact.

### Level 1 — Statistical (always present, the baseline, fully transparent)

This is classical reliability engineering. For each machine:

1. Take the **gaps between consecutive failures** (inter-failure times, in days).
2. Fit a **Weibull distribution** to those gaps (`scipy.stats.weibull_min`). A
   Weibull has two numbers:
   - **shape `k`**: `k≈1` = random failures (constant risk); `k>1` = **wear-out**
     (risk rises as the machine ages) — the interesting case.
   - **scale `λ`**: the characteristic life.
3. Compute the **conditional probability of failing in the next 7 days**, given how
   long the machine has *already* survived since its last failure:

   ```
   P(fail within 7 days | survived t days)  =  1 − S(t+7) / S(t)
   where S(x) = exp( −(x/λ)^k )   is the Weibull survival function
   ```

   That number (0–1) **is the risk score.** It's the honest reliability-theory
   answer to "how overdue is this machine?".
4. Machines with too little history to fit a Weibull fall back to an
   **exponential** model built from the fleet's median MTBF (cold-start) — so even
   a brand-new machine gets a sensible baseline instead of a broken score.

Level 1 is a **complete, shippable product on its own** — no machine learning
required. It is the fallback "champion" if ML doesn't prove itself.

### Level 2 — Machine Learning (only used if it's actually better)

1. Build a **weekly training table**: one row per machine per week, with features
   as-of that week (see §9) and a label = *did it fail in the next 7 days?* (0/1).
   24 months of data ≈ 4,000–5,000 rows.
2. Train a **Logistic Regression** baseline and a **RandomForest**, both with
   `class_weight='balanced'` (failures are rare — the class imbalance problem).
   Pick whichever scores better by cross-validated ROC-AUC.
3. Save it with **joblib** to the mounted `./models` volume, and register a row in
   `model_versions`.
4. **Champion/Challenger rule (FR-10):** run the *same backtest* on L1 and L2. The
   ML model becomes "champion" (the one used nightly) **only if its lift beats
   L1's lift**. Otherwise L1 stays champion — the module still works. This is
   automatic and reversible.

The ML score comes with explainability too: the model's **feature importances**
tell the team which factors drove the score.

## 9. The features (the inputs, shared by all levels)

Computed in `features.py` so Level 1, the backtest and the ML model **always see
the same inputs** (they can never disagree). For a machine, as of a date:

- `mtbf_days` — average gap between failures.
- `days_since_last_failure` — how long since the last one.
- `failures_30d / 90d / 180d` — recent failure counts.
- `weibull_shape` — the wear-out indicator.
- `hazard_ratio` — current failure hazard ÷ its own average (>1 = "overdue now").
- `trend_ratio` — failures in the last 90 days ÷ the 90 days before (>1 = degrading).
- `l1_score` — the Level 1 probability itself (also fed to the ML model).

**No future leakage:** when scoring "as of" a date, only failures *strictly before*
that date are visible. This is what makes the backtest honest.

### What counts as a "failure"? — the intervention *kind*

Every intervention now carries a first-class **kind**: **corrective** (an unplanned
breakdown = a real failure) or **preventive** (planned/scheduled maintenance = not a
failure). This is a dedicated field, chosen on the entry form with a Corrective /
Preventive toggle — it is **independent** of the failure category (Mechanical,
Electrical, …).

The predictive engine counts **only corrective** interventions as failures (MTBF,
Weibull, risk score, backtest). Preventive work is excluded — servicing a machine on
schedule is not evidence it is about to break. This replaced the old fragile
convention of inferring "planned" from `failure_type == 'Preventive'`. Existing rows
were backfilled (migration `0003`): anything whose category was 'Preventive' became
`kind = preventive`, everything else `corrective`. It shows as a badge in History and
as a "Kind" column in the Excel export, and can be filtered
(`GET /api/interventions?kind=corrective`).

## 10. How the score becomes a color (thresholds)

`prediction_config` holds two thresholds (defaults: Red ≥ 0.66, Orange ≥ 0.33) and
the horizon (default 7 days). They are **editable** (`PUT /api/predictions/config`)
so the team can tune alert volume vs precision after the pilot. Change them in one
place; every score re-bands accordingly.

## 11. Backtesting & the "lift" number (the credibility argument)

`backtest.py` does a **rolling-origin** simulation:

```
for each month D across the whole history:
    build features using ONLY failures before D   (no cheating)
    score every machine
    the top-K scored machines = the "flagged" set
    reveal the truth: did each machine fail in [D, D+7 days)?
```

Metrics aggregated over all the months:

- **base_rate** — overall fraction of (machine, week) cases that failed.
- **precision@K** — of the flagged machines, how many actually failed.
- **recall** — of the real failures, how many we flagged.
- **lift = precision@K ÷ base_rate** — the headline. **Target ≥ 2×.** On the clean
  24-month synthetic set: **L1 ≈ 2.18×, L2 ≈ 2.36×** (both pass).

> Note: lift depends heavily on the data's structure. On a messy or very short
> history the number is lower — that's expected, and it's exactly why thresholds
> are **recalibrated on real data before the pilot** (never trust the synthetic
> figure as final).

## 12. The nightly job & the tables

- **APScheduler** runs `service.run_scoring` every night at **02:00** (local
  timezone from `.env`). It's started in `main.py`'s lifespan next to the existing
  KPI refresh loop, and wrapped so a failure logs but never crashes the app.
- Three new tables (migration `0002`):
  - **`predictions`** — one row per machine per run: score, level, the reliability
    figures *snapshotted at scoring time*, and the top factors as JSON. This
    snapshot is why the list loads in **~15 ms** (it's a pure read; nothing is
    recomputed on request — NFR-03 < 500 ms).
  - **`model_versions`** — every registered model (L1 is virtual; L2 points at a
    joblib file), which one is champion, and its metrics. This is the FR-06 audit
    trail.
  - **`prediction_config`** — the single-row thresholds/horizon + champion pointer.

## 13. The API (all admin-only, reuse existing auth)

| Method & path | What it does |
|---|---|
| `GET /api/predictions` | The ranked list of the latest run (fast, pure read). |
| `GET /api/predictions/machine/{id}` | One machine's detail: score, factors, failure history, score trend. |
| `POST /api/predictions/recompute` | Score now (the "Recompute now" button). |
| `POST /api/predictions/backtest` | Run the rolling backtest → lift report. |
| `POST /api/predictions/train` | Train L2 + champion/challenger promotion. |
| `POST /api/predictions/generate-synthetic` | Generate demo data (refuses if real data exists unless `force`). |
| `GET / PUT /api/predictions/config` | Read / change thresholds & horizon. |
| `GET /api/predictions/models` | The model registry. |

Related intervention endpoints touched by this work (not admin-only unless noted):

| Method & path | What it does |
|---|---|
| `GET /api/interventions?limit=100&offset=0` | **Paginated** history (default 100/page, max 500). Also filterable by `kind=corrective\|preventive`. |
| `DELETE /api/interventions/{id}` | **Admin only.** Permanently deletes an intervention (segments/parts/audit removed too). |

## 14. How to run & demo it (step by step)

Everything is inside the existing Docker setup — no new services.

```powershell
# 1. Rebuild after pulling this code (installs the ML libraries the first time)
cd c:\Users\yassi\projectAntiv
docker compose up -d --build      # if the DB schema is new, add: docker compose down -v first

# 2. Open the app and log in as admin
#    http://127.0.0.1   → sidebar → "Predictions"

# 3. First-time demo on synthetic data:
#    - Click "Generate synthetic data"  (creates ~40 machines, 24 months of history)
#    - Click "Recompute now"            (scores them — the ranked list appears)
#    - Click "Run backtest"             (shows the lift ≈ 2×, the evidence)
#    - Click "Train / challenge Level 2"(trains ML, promotes it if it beats L1)
#    - Click any machine                (see its factors, history, trend)
```

Or from the command line inside the container:

```powershell
docker compose exec app python -m app.predictive.generate --months 24 --seed 42
docker compose exec app pytest        # 68 tests, incl. the reliability math
```

## 15. What was deliberately left out (per the CDC)

- **Security hardening** (rate limiting, IP banning, audit logging) — the CDC
  defers this to a dedicated phase after functional validation. The module reuses
  the platform's existing login/roles only.
- **Real-time sensor/IoT ingestion** — the module works on batch intervention
  history only.
- **AI assistant over reports (RAG)** and **spare-parts stock optimization** —
  listed as future extensions.

## 16. One-paragraph summary to memorize

> *Every night the system reads each machine's failure history, fits a reliability
> model (Weibull) to estimate the chance it fails in the next 7 days, and ranks all
> machines Red/Orange/Green with the reasons shown. A machine-learning model is used
> instead only when it provably beats the statistical one (measured by "lift" in a
> backtest). Everything runs on the plant network; the maintenance team uses the
> ranked list to prioritize preventive work, and can verify every score's logic.*
