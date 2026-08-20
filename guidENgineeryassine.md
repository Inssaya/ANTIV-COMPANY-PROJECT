<!-- Built by Yassine Sinif - AI & Data Engineer Intern - Aptiv, Tangier -->
<!-- Development period: 1 July 2026 - 21 August 2026 -->

# Engineer's Architecture Guide

*For the next engineer who inherits this codebase. This explains **how it is built and how the pieces talk to each other** — the machine, not the business. Read this once end-to-end and you'll be able to change anything with confidence.*

**A naming note, so you don't file this as a bug:** the company is **Aptiv**, not "Antiv." The local folder (`projectAntiv`), both GitHub remotes (`ANTIV-COMPANY-PROJECT`, `PROJECT-Antiv-`), and a few in-code references — the browser tab title in `frontend/index.html`, a comment in `frontend/src/styles.css`, and the assistant's system prompt in `backend/app/ai/agent.py` (`"...ANTIV's intervention-tracking platform..."`) — all carry a typo made on day one of the internship that was never caught. It propagated everywhere it was typed by hand from that point on. The written deliverables (this repo's reports, `README.md`'s prose) spell the company correctly as **Aptiv** — that's not an inconsistency with the repo name, it's the repo name that's wrong. Nothing has been renamed to fix this: a folder rename is local and cheap, but the two GitHub remotes have clone URLs, CI hooks and bookmarks pointing at their current names, so that's a deliberate decision for whoever owns the repo next, not something to silently change.

---

## 0. TL;DR — the mental model

```
                        ┌──────────── ONE Docker image (the "app" container) ────────────┐
   Browser / phone      │                                                                 │
   (React SPA)  ──HTTP──▶  FastAPI (Python)  ──SQLAlchemy──▶  PostgreSQL (the "db" container)
        ▲               │        │                                                        │
        │               │        └── also serves the built React files (static/)         │
        └───────────────┘                                                                 │
                        └─────────────────────────────────────────────────────────────────┘
                                                     ▲
                                       "backup" container dumps db → ./backups nightly
```

- **One origin.** The React app is *built into static files* and served by the **same** FastAPI process. So in production there is no separate web server — the browser talks to one place. API lives under `/api/*`; everything else returns the SPA's `index.html`.
- **Three containers**, defined in `docker-compose.yml`: `app` (FastAPI + built frontend), `db` (PostgreSQL 16), `backup` (nightly `pg_dump`).
- **Stateless app, stateful db.** You can destroy and rebuild the `app` container anytime; all data lives in the `pgdata` Docker volume.

---

## 1. Repository layout

```
projectAntiv/
├── docker-compose.yml       # orchestration: 3 services, volumes, backup cron
├── Dockerfile               # 2-stage build: (1) build React, (2) Python image that serves it
├── .env / .env.example      # ALL secrets & config (never commit real .env)
├── backups/                 # nightly DB dumps land here (host folder, mounted into containers)
│
├── backend/                 # the Python side
│   ├── requirements.txt     # pinned Python deps
│   ├── alembic.ini          # migration tool config
│   ├── alembic/
│   │   ├── env.py           # tells alembic how to reach the DB + find the models' metadata
│   │   └── versions/
│   │       └── 0001_initial_schema.py   # THE schema (one consolidated migration)
│   ├── app/
│   │   ├── main.py          # FastAPI entrypoint: mounts routers, serves static, KPI refresh loop
│   │   ├── config.py        # Settings loaded from env (pydantic-settings)
│   │   ├── database.py      # SQLAlchemy engine + session + get_db() dependency
│   │   ├── models.py        # ORM tables (the single source of truth for DB structure)
│   │   ├── schemas.py       # Pydantic request/response shapes (the API contract)
│   │   ├── deps.py          # FastAPI dependencies: current user, admin guard, db session
│   │   ├── security.py      # password hashing (bcrypt) + JWT create/decode
│   │   ├── seed.py          # creates the first admin user on startup
│   │   ├── kpi.py           # PURE KPI math (no DB) — unit-tested formulas
│   │   ├── audit.py         # helper to record intervention corrections
│   │   └── routers/         # one file per feature area = the HTTP endpoints
│   │       ├── auth.py            # POST /api/auth/login, GET /api/auth/me
│   │       ├── users.py           # admin CRUD of users (+ photo serve)
│   │       ├── profile.py         # own profile: stats, self-edit, avatar upload
│   │       ├── catalogue.py       # projects / lines / equipment CRUD
│   │       ├── interventions.py   # start/finish/handover/takeover/manual/list/correct (+ audit, segments, parts)
│   │       ├── failure_types.py   # admin-managed failure categories
│   │       ├── kpi.py             # summary / pareto / trend / failure-types / parts / parts-by-equipment + targets
│   │       ├── export.py          # Excel (.xlsx) exports
│   │       ├── imports.py         # Excel/CSV import + full data wipe
│   │       └── data.py            # import/export TRACE + backups listing
│   └── tests/               # pytest (SQLite in-memory) — auth, chronometer, kpi, failure types, imports
│
└── frontend/                # the React side (TypeScript + Vite)
    ├── package.json         # JS deps + scripts (dev / build)
    ├── vite.config.ts       # dev server proxies /api → :8000
    └── src/
        ├── main.tsx         # React root; imports styles.css
        ├── App.tsx          # router + role-based shell (which pages exist per role)
        ├── styles.css       # the ENTIRE design system (tokens + components, no framework)
        ├── api.ts           # typed fetch wrapper (adds JWT, handles 401, download helper)
        ├── auth.tsx         # AuthProvider/useAuth: holds the logged-in user + token
        ├── types.ts         # TS interfaces mirroring backend schemas.py
        ├── util.ts          # formatting + ISO-week helpers
        ├── components/       # reusable pieces: Navbar, Modal, CascadeFilter, Chronometer, AuthImage, PartsEditor, TakeoverBanner
        └── pages/            # one component per screen; pages/admin/* are admin-only
                              #   Intervention (live), ManualEntry (bulk/manual), History, Profile, admin/*
```

**Rule of thumb for "where do I change X":**
- New/changed **data field** → `models.py` + a migration + `schemas.py` + `types.ts` + the page.
- New **API endpoint** → a file in `routers/` + register in `main.py` + call it from a page via `api.ts`.
- New **screen** → a file in `pages/` + a route in `App.tsx` (+ a nav link).
- **Look & feel** → `styles.css` (design tokens are CSS variables at the top).

---

## 2. The backend, layer by layer

The backend is a classic layered FastAPI app. A request flows **top to bottom**:

```
HTTP request
   │
   ▼
routers/*.py     ← URL + HTTP verb, parse query/body, call helpers, return a schema
   │  depends on
   ▼
deps.py          ← inject: db session, current user (from JWT), admin-only guard
   │  uses
   ▼
models.py        ← SQLAlchemy ORM query/insert against PostgreSQL
   │  validated & serialized by
   ▼
schemas.py       ← Pydantic converts ORM objects → JSON (response_model)
   │
   ▼
HTTP response (JSON)
```

### 2.1 Entry point — `main.py`
- Creates the `FastAPI()` app.
- `app.include_router(...)` for every file in `routers/` — this is what turns those files into live endpoints. **If you add a router file, you must add one `include_router` line here.**
- Mounts the built frontend: `/assets` serves the JS/CSS bundles; the catch-all `GET /{full_path}` returns `index.html` for any non-API path (so client-side routing works on refresh). `index.html` is served with `Cache-Control: no-cache` so a redeploy is never masked by a stale cache.
- Runs a background task (`_kpi_refresh_loop`) that refreshes the `kpi_weekly` materialized view every `KPI_REFRESH_MINUTES`.

### 2.2 Config & secrets — `config.py` + `.env`
`Settings` (pydantic-settings) reads env vars: `DATABASE_URL`, `JWT_SECRET`, `JWT_EXPIRE`, `ADMIN_*`, `APP_PORT`, `LOCAL_TIMEZONE`, `KPI_REFRESH_MINUTES`. `get_settings()` is `@lru_cache`d (read once). **Nothing is hard-coded** — change behaviour via `.env`, never the code.

### 2.3 Database access — `database.py` + `deps.py`
- `database.py` builds the SQLAlchemy `engine` (connection pool) and `SessionLocal`. `get_db()` yields a session per request and closes it after.
- `deps.py` is the **dependency-injection layer**:
  - `CurrentUser` — decodes the JWT `Authorization: Bearer` header → loads the `User`. Rejects if missing/expired/inactive.
  - `AdminUser` — same but 403s non-admins. **This one line is the entire authorization model** for admin endpoints.
  - `DbSession` — the request-scoped DB session.
  Any endpoint that takes `admin: AdminUser` is automatically admin-only; `user: CurrentUser` is any logged-in user.

### 2.4 The data model — `models.py` (the heart)
SQLAlchemy 2.0 typed models. The entity graph:

```
Project 1───* Line 1───* Equipment 1───* Intervention *───1 User (opening technician)
                                              │                *───1 User (active technician, nullable)
                                              ├──* InterventionSegment *──1 User  (per-tech work stretch)
                                              ├──* InterventionPart              (spare parts consumed)
                                              └──* InterventionAudit  (who changed what, when)

FailureType   (category names; interventions store the name as a string, not an FK)
KpiTarget     (targets per scope: global / project / line / equipment)
DataOperation (trace of every import/export; optional FK to the acting user)
```

Key design decisions baked into the models — **understand these or you'll fight them**:
- **Downtime and repair time are never stored.** They're Python `@property`s computed from timestamps: `downtime = end - stop` (one continuous breakdown → one failure for MTBF), `repair = Σ segment durations` (real hands-on time, **excludes** hand-over pauses), `pause = gaps between segments`. Single source of truth = the timestamps + segments. Imported interventions have no segments, so repair falls back to `end - start`.
- **Shift hand-over via segments.** An intervention has 1+ `InterventionSegment`s, each a single technician's continuous work stretch. "Hand over" closes the open segment and sets `active_technician_id = NULL` (the intervention now shows in `GET /waiting`, the takeover bell). "Take over" opens a new segment for the taker. `technician_id` = who opened it; `active_technician_id` = who's on it right now.
- **Spare parts are a usage log, not stock.** `InterventionPart` = free-text `part_name` + `quantity` per intervention. Analytics only (`GET /api/kpi/parts`); no stock levels. Designed to later link to a real stock system.
- **Soft-delete on Equipment** (`is_active`) so historical interventions never dangle. Equipment also carries machine identity: `serial_no` (globally unique when present), `manufacturer`, `model`, `notes`.
- **Equipment is scoped to its line** (`unique(line_id, name)`) — same machine name under two lines = two rows.
- **One OPEN segment per technician**, enforced by a *partial unique index* at the DB level (`uq_segments_one_open_per_tech`, `WHERE ended_at IS NULL`), so a technician can never be working two repairs at once and two concurrent requests can't both open one. (This replaced the old "one in-progress intervention per technician" rule, since a tech who hands over is free to take another.)
- **User.photo** is stored as bytes in-row but never sent in JSON — a separate endpoint streams it (keeps payloads small). `has_photo` is a boolean property.

### 2.5 The API contract — `schemas.py`
Pydantic models with `from_attributes=True` so they read straight off ORM objects. `response_model=XxxOut` on an endpoint is what filters/serializes the output. **`schemas.py` and `frontend/src/types.ts` must stay in sync** — they're the same contract in two languages.

### 2.6 Security — `security.py`
- Passwords: bcrypt via passlib (`hash_password` / `verify_password`).
- Tokens: JWT signed with `JWT_SECRET`, subject = user id, `exp` from `JWT_EXPIRE` (720 min = 12h so a technician isn't logged out mid-shift). No refresh tokens — long-lived by design for the shop floor.

### 2.7 KPI engine — `kpi.py` (pure) vs `routers/kpi.py` (data)
This split is deliberate and worth copying elsewhere:
- **`app/kpi.py`** = pure functions, **no database**. `compute_kpis(n, repair_s, downtime_s, operating_h)` returns MTTR/MTBF/availability/downtime-rate. Because it's pure, it's exhaustively unit-tested (`tests/test_kpi.py`) and never breaks silently.
  - Formulas: `MTTR = Σrepair/n`, `MTBF = operating/n`, `Availability% = MTBF/(MTBF+MTTR)`, `DowntimeRate = Σdowntime/operating`. Availability is vs **planned** shift time (`n_shift × h_shift × days`) — an approximation, by design.
- **`routers/kpi.py`** = the "data" layer: pulls interventions for a period + scope, groups them, and calls `compute_kpis`. It also resolves **targets** (most-specific scope wins: equipment > line > project > global).
- **`kpi_weekly`** is a *materialized view* (defined in the migration) precomputing weekly per-equipment aggregates. Only the **trend** endpoint reads it (speed); everything else queries raw interventions so it can honour any `date_from/date_to` range. The view is refreshed by the background loop and after each import.

### 2.8 Period handling (important for the dashboard)
`routers/kpi.py::_resolve_period` accepts **either** `year`+`cw` (a single ISO week) **or** `date_from`+`date_to` (any range). This is why the dashboard's Week/Month/Custom selector is purely a frontend concern — the backend already speaks date ranges. Exports (`export.py`) accept the same params.

### 2.9 Import/export & the trace — `imports.py`, `export.py`, `data.py`
- `imports.py` reads **any** `.xlsx` or `.csv` the site actually keeps, and reports exactly what it understood. Two data shapes, found by their headers, in any sheet, in any column order:
  - **catalogue** — needs `PROJECT` + a machine column (`Équipement`/`Machine`/`Ligne`); `Ligne`, `N.SHIFT`, `H.SHIFT` are optional (defaults 3 × 7.67 h).
  - **history** — needs `Date` + machine + `Heure fin`; everything else (`PROJECT`, `CW`, `Type`, `Heure l'arrêt`, `Heure début`, description, action, matricule, spare part, qty) is optional.
  - Tolerances that exist because real workbooks need them: the header is searched in the **first 15 rows** (title/logo rows above it are normal), header text is matched **unaccented and unpunctuated** (`_norm`: "Heure l'arrêt" == "HEURE D ARRET"), **merged cells are forward-filled** down a block, dates/times are read from cells, Excel serials or text (`8h30`, `0830`, `12/03/2025`), and CSV **delimiter + encoding are sniffed** (a French Excel `;`/CP1252 export works as-is). Format is decided by the file's magic bytes, not its extension.
  - Nothing fails silently: every refused row produces a `RowProblem` (sheet, row number, column, offending value, reason), a row saved by a fallback is reported as `repaired`, and `ImportDiagnostics` lists **every sheet** with its detected header row, mapped columns, ignored columns and why it was skipped. `POST /api/import/check` runs the whole import in a transaction it then rolls back — the dry run an admin should press first.
  - Also: auto-creates technicians by matricule, dedupes on (machine, stop instant), re-uploading a corrected catalogue **updates** the shift values, and (`wipe-data`) can factory-reset everything except the acting admin.
- `export.py` builds `.xlsx` with openpyxl (interventions + KPI report).
- `data.py` is the **trace**: `record_operation(...)` is called from imports/exports to log *what happened* (not the files). It also lists/downloads/deletes the nightly backups from the mounted `./backups`. Philosophy: **the app stores records, not files** — keeps it fast.

### 2.10 Migrations — `alembic/`
- The schema is **one consolidated migration** (`0001_initial_schema.py`). It creates every table + the materialized view + seeds default failure types.
- `alembic/env.py` imports `Base.metadata` from the models and the `DATABASE_URL` from settings, so `alembic upgrade head` (run automatically at container start — see the `Dockerfile` CMD) always brings a fresh DB to the current schema.
- **When you change `models.py`**, you must add a matching migration. During early dev this project just edits the single migration and recreates the DB (`docker compose down -v`). In production you'd instead `alembic revision --autogenerate -m "..."` and ship an incremental migration.

---

## 3. The frontend, layer by layer

Plain React 18 + TypeScript + Vite. **No CSS framework, no state library, no data-fetching library** — kept intentionally small.

### 3.1 Boot & routing — `main.tsx` → `App.tsx`
- `main.tsx` mounts `<App/>` and imports the global `styles.css`.
- `App.tsx` wraps everything in `<AuthProvider>` + `<BrowserRouter>`. The `Shell` component:
  - shows `<Login/>` if not authenticated,
  - builds the **nav links per role** (admin vs technician),
  - defines the `<Routes>` — **admin and technician literally get different route tables** (an admin has no "record intervention" page; a technician has no admin pages). Old URLs `<Navigate>` to their new homes.

### 3.2 Auth state — `auth.tsx`
`AuthProvider` holds `{ user, login, logout, refresh }`. On load it restores the session from the stored JWT (`/api/auth/me`). `useAuth()` is how any component knows who's logged in and their role. `refresh()` re-fetches the user (used after editing your own profile).

### 3.3 The network layer — `api.ts`
A thin typed `fetch` wrapper. It:
- attaches the `Authorization: Bearer <token>` header automatically,
- on a `401` clears the token and fires an `auth-expired` event (which logs the user out),
- exposes `api.get/post/patch/put/delete` and a `download()` helper for Excel/blobs.
**Every server call in the app goes through here** — one place to change headers, error handling, etc.

### 3.4 Types — `types.ts`
TypeScript mirrors of the Pydantic schemas. Keep them in lockstep with `schemas.py`.

### 3.5 Pages vs components
- `pages/` = one screen each. `pages/admin/*` are admin-only (also guarded by the router). `Management.tsx` is a tabbed shell that hosts Targets/Catalogue/FailureTypes/Users/Import/Files as tabs (so the nav stays at 4 items).
- `components/` = reusable:
  - `Navbar.tsx` — the sidebar (desktop) + hamburger drawer (mobile). Icons are inline SVG.
  - `Modal.tsx` — the shared dialog wrapper.
  - `CascadeFilter.tsx` — the Project→Line→Equipment dropdown trio **and** the `WeekPicker`, reused by Dashboard and History.
  - `Chronometer.tsx` — **server-authoritative** timer: it displays `now − start_time`, nothing is counted in JS. So a reload/crash/dead battery can never skew it.
  - `AuthImage.tsx` — `<img>` for endpoints behind bearer auth (fetches the blob with the token, renders via object URL). Needed because a plain `<img src>` can't send an auth header.

### 3.6 Styling — `styles.css`
The **entire** design system, no dependencies:
- Design tokens are CSS custom properties in `:root` (colours, radius, shadow). Change the brand in one place.
- Utility/component classes: `.card`, `.stat`, `.badge`, `.filter-row` (flex, one line on desktop / wraps on mobile), `.sidebar`, `.topbar`, `.modal-overlay`, `.tabs`, etc.
- Mobile-first: 44px touch targets, 16px inputs (stops iOS zoom), tables scroll inside their card.

---

## 4. End-to-end request examples (follow the data)

**A technician finishes a repair:**
```
Intervention.tsx  ──POST /api/interventions/{id}/finish──▶  routers/interventions.py
    (api.post)                                                  │ sets end_time, status=finished
                                                                │ ORM commit (models.py)
    ◀── JSON (schemas.InterventionOut) ─────────────────────────┘
Chronometer stops; form resets. KPIs will reflect it after the next kpi_weekly refresh
(and immediately for date-range queries, which read raw interventions).
```

**Admin opens the dashboard for a month:**
```
Dashboard.tsx builds date_from/date_to ──GET /api/kpi/summary?date_from=..&date_to=..&group_by=project──▶
routers/kpi.py: _resolve_period → _finished_interventions (raw query) → group → kpi.compute_kpis → apply targets
◀── list[KpiRow] ── rendered as stat tiles + table + charts (Recharts)
```

**Admin imports the Excel:**
```
Import.tsx (multipart) ──POST /api/import/check──▶ imports.py   (dry run: same code, rolled back)
Import.tsx (multipart) ──POST /api/import/file───▶ imports.py
    sniffs xlsx|csv → scans each sheet's first 15 rows for a header → classifies catalogue / history
    → validates rows (dates, times, 24h cap) → creates projects/lines/equipment/technicians
    → inserts interventions (dedup) → REFRESH kpi_weekly → record_operation() trace
◀── WorkbookReport: counts + per-row problems (sheet/row/column/value/reason) + diagnostics per sheet
```

---

## 5. Build & deploy pipeline (how the image is made)

`Dockerfile` is a **2-stage build**:
1. **Stage `frontend`** (node:20): `npm install` → `npm run build` → produces `frontend/dist` (static JS/CSS/html).
2. **Stage 2** (python:3.11-slim): install `requirements.txt`, copy `backend/`, and copy the built `dist` into `./static`. Final `CMD`:
   ```
   alembic upgrade head && python -m app.seed && uvicorn app.main:app --host 0.0.0.0 --port 8000
   ```
   i.e. **migrate → seed admin → serve**. Every container start is self-healing.

`docker-compose.yml` wires it: `db` (with healthcheck), `app` (depends on db healthy, publishes `APP_PORT:8000`, mounts `./backups`), `backup` (a `while true; pg_dump; sleep 86400` loop keeping 14 dumps).

See **[yassineRV.md](yassineRV.md)** for the exact commands (run, rebuild, reset, deploy on a new machine).

---

## 6. Testing

`backend/tests/` runs on **pytest against SQLite in-memory** (`conftest.py` overrides `get_db`), so tests are fast and need no Postgres:
- `test_kpi.py` — the pure formulas (the most important safety net).
- `test_chronometer.py` — intervention state transitions (start → finish, one-in-progress rule).
- `test_auth.py`, `test_failure_types.py` — auth flow and category management.
Run: `docker compose exec app pytest`. **When you touch KPI math or intervention state, add/adjust a test here first.**

There are no frontend unit tests — the frontend is verified by building (TypeScript catches most errors) and manual/visual checks.

---

## 7. Conventions & gotchas (save yourself hours)

- **Timestamps are UTC everywhere** on the wire (timestamptz). The frontend renders local time (`util.ts`). Never store local time.
- **The API contract is duplicated** in `schemas.py` (Python) and `types.ts` (TS). Change both.
- **Adding a router file does nothing** until you `include_router` it in `main.py`.
- **A protected image** needs `AuthImage`, not `<img src>` — the token can't ride on a plain image request.
- **KPI table looks stale?** The `kpi_weekly` view refreshes on a timer/after imports; date-range queries are always live.
- **DB schema change** = models.py + migration + (in dev) `docker compose down -v` to recreate. Losing data? Export first.
- **`localhost` hangs on Windows** but `127.0.0.1` works → Docker Desktop IPv6 quirk; restart Docker Desktop.
- **Secrets** live only in `.env` (git-ignored). `.env.example` documents the shape. Rotating `JWT_SECRET` logs everyone out (that's fine).
- **One in-progress intervention per technician** is a DB constraint, not just app logic — don't remove the partial index thinking the app check is enough.

---

## 8. If I had to extend it tomorrow… (worked example)

*Add a "spare part reference" field to an intervention:*
1. `models.py`: add `part_ref: Mapped[str | None]` to `Intervention`.
2. Migration: add the column (or, in dev, edit `0001` and recreate the DB).
3. `schemas.py`: add `part_ref` to `InterventionOut` (and the start/finish/patch inputs).
4. `types.ts`: add `part_ref: string | null` to `Intervention`.
5. `routers/interventions.py`: accept & persist it (and log it in the audit if corrected).
6. `Intervention.tsx` / `History.tsx`: add the input / column.
7. `docker compose up -d --build`, hard-refresh, done.

That 7-step shape — **model → migration → schema → type → router → page → rebuild** — is the rhythm of almost every change in this codebase. Learn it once and the whole system is yours.

---

## 9. Configuring `.env` on a fresh clone (first thing after cloning)

The repo ships `.env.example` but **not** `.env` — the real `.env` holds secrets and is git-ignored. On a new machine you create it yourself; **you invent the passwords**, they just have to be internally consistent.

```powershell
copy .env.example .env
```

Then fill it in. What each field is and how to choose it:

| Field | What to put |
|---|---|
| `POSTGRES_USER` | Leave `maintenance` (internal only). |
| `POSTGRES_PASSWORD` | **Invent a strong password.** DB password, used only inside Docker — nobody types it. |
| `POSTGRES_DB` | Leave `maintenance`. |
| `DATABASE_URL` | ⚠️ **Contains the same password again — must match `POSTGRES_PASSWORD` exactly.** Format: `postgresql+psycopg2://maintenance:SAME_PASSWORD@db:5432/maintenance` |
| `JWT_SECRET` | Long random hex string (signs login tokens). Generate one (below). |
| `JWT_EXPIRE` | `720` (minutes = 12h shift). |
| `ADMIN_EMAIL` | Your first admin login, e.g. `admin@local`. |
| `ADMIN_PASSWORD` | The password you'll type to log in the first time. |
| `ADMIN_FULL_NAME` | Anything, e.g. `Administrator`. |
| `APP_PORT` | `80` (opens at `http://<ip>` with no port). |
| `LOCAL_TIMEZONE` | `Africa/Casablanca`. |
| `KPI_REFRESH_MINUTES` | `15`. |

**The two rules that break deployments if ignored:**
1. **`POSTGRES_PASSWORD` and the password inside `DATABASE_URL` must be identical** — otherwise the app can't connect to the DB.
2. **`ADMIN_PASSWORD` only takes effect on the very first start with an empty database.** After that, change it from the Users page — editing `.env` later does nothing (the admin already exists in the DB).

**Generate the JWT secret** (PowerShell):
```powershell
-join ((1..64) | ForEach-Object { '{0:x}' -f (Get-Random -Max 16) })
```
(or on Linux/Mac: `python -c "import secrets; print(secrets.token_hex(32))"`)

**Ready-to-edit example** (change only the two passwords + the secret):
```env
POSTGRES_USER=maintenance
POSTGRES_PASSWORD=MyStr0ngDbPass_2026
POSTGRES_DB=maintenance
DATABASE_URL=postgresql+psycopg2://maintenance:MyStr0ngDbPass_2026@db:5432/maintenance
JWT_SECRET=3f9c1a7e8b2d4f6a0c5e9d1b7a3f8c2e6d4b9a1f7c3e5d8b2a6f4c9e1d7b3a5f
JWT_EXPIRE=720
ADMIN_EMAIL=admin@local
ADMIN_PASSWORD=Admin_2026
ADMIN_FULL_NAME=Administrator
APP_PORT=80
LOCAL_TIMEZONE=Africa/Casablanca
KPI_REFRESH_MINUTES=15
```
Note `MyStr0ngDbPass_2026` appears **twice** — that's rule #1.

Then `docker compose up -d --build`. The database is created with that password and the admin from `ADMIN_EMAIL`/`ADMIN_PASSWORD`. A fresh clone starts with an **empty database** (no equipment/interventions) — re-import the Excel on the new machine, or restore a backup from `./backups` (restore command is in [yassineRV.md](yassineRV.md)).
