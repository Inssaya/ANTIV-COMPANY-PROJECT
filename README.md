<!-- Built by Yassine Sinif - AI & Data Engineer Intern - Aptiv, Tangier -->
<!-- Development period: 1 July 2026 - 21 August 2026 -->

# Maintenance Intervention Tracking & KPI Platform

Centralized, multi-user web app for a wire-harness plant maintenance department:
technicians log machine breakdowns ("interventions") from any phone/PC on the
plant LAN; supervisors get all KPIs (MTTR, MTBF, availability, downtime rate,
Pareto, trends) computed automatically.

**Stack:** FastAPI + SQLAlchemy 2 + Alembic + PostgreSQL 16 · React 18 + TypeScript + Vite + Recharts ·
JWT auth with role-based access (technician / admin) · Docker Compose (single origin: FastAPI serves the built React app).

---

## 1. Quick start

```bash
cp .env.example .env        # then EDIT .env: passwords + JWT secret
docker compose up -d --build
```

On Windows you can use `.\up.ps1` instead of the last line — same build and
start, but it prints the maintainer/support banner when it finishes (see
section 12). Any extra arguments are passed straight through to
`docker compose up`.

Open `http://localhost` (or the port you set in `APP_PORT`). Log in with the
admin credentials from `.env` (`ADMIN_EMAIL` / `ADMIN_PASSWORD`) — the admin
user is created automatically on first startup. API docs: `/api/docs`.

Generate a strong JWT secret with:

```bash
python -c "import secrets; print(secrets.token_hex(32))"
```

## 2. Reaching it from the plant LAN

The whole system runs on one Host PC. Technicians open a browser and go to:

```
http://<host-pc-ip>      
  (e.g. http://192.168.1.50, with APP_PORT=80)
```

- Find the host IP with `ipconfig` (Windows). Give the Host PC a **static IP**
  (or a DHCP reservation) so the address never changes.
- Optional friendly name (`http://maintenance`): add an entry to your local
  DNS server or router, e.g. `maintenance → 192.168.1.50`. Without a DNS
  server you can distribute a `hosts`-file entry
  (`C:\Windows\System32\drivers\etc\hosts`): `192.168.1.50 maintenance`.
- The app is designed for the local network only — do **not** expose it to
  the internet.

## 3. Start automatically when the Host PC boots (Windows)

1. Install Docker Desktop and enable **Settings → General → Start Docker
   Desktop when you sign in to your computer**.
2. Both services use `restart: unless-stopped`, so once you've run
   `docker compose up -d` they relaunch automatically whenever Docker starts —
   no manual `uvicorn`/`npm` commands, ever.
3. (Recommended) Enable Windows auto-login or keep the PC signed in, so Docker
   Desktop starts without human interaction after a power cut.

## 4. Configuration (`.env`)

| Variable | Meaning |
|---|---|
| `POSTGRES_USER/PASSWORD/DB` | database credentials (used by the `db` container) |
| `DATABASE_URL` | SQLAlchemy URL the app uses (`postgresql+psycopg2://…@db:5432/…`) |
| `JWT_SECRET` | secret for signing tokens — set a long random hex string |
| `JWT_EXPIRE` | token lifetime in **minutes** (default 720 = 12 h, so technicians are never logged out mid-shift) |
| `ADMIN_EMAIL/PASSWORD/FULL_NAME` | initial admin (created only if no admin exists) |
| `APP_PORT` | host port to publish (80 → `http://<ip>/`) |
| `LOCAL_TIMEZONE` | IANA zone (e.g. `Africa/Casablanca`) used for calendar-week/date derivation and Excel exports |
| `KPI_REFRESH_MINUTES` | refresh interval of the weekly-KPI materialized view |

All timestamps are **stored in UTC** and displayed in local time.

## 5. Roles

- **Technician** — records interventions, sees own profile stats & history,
  corrects own entries (every change is audited). Cannot touch the catalogue
  or users.
- **Admin** — manages catalogue (projects / lines / equipment incl. shifts),
  users, KPI targets; sees all dashboards; exports Excel; bulk-imports the
  equipment catalogue. All permissions are enforced **server-side**.

## 6. The chronometer (how repair timing works)

- Pressing **Start Repair** immediately persists `start_time` (server clock)
  and `status = in_progress` in PostgreSQL — never only in the browser.
- The on-screen timer is always rendered as `now − start_time`.
- If the technician logs out, closes the browser or the phone dies, the app
  re-queries the open intervention on next load and the chronometer resumes
  from the stored `start_time`.
- A technician can have **at most one** in-progress intervention (enforced by
  a partial unique index in the database, so concurrent requests can't race).
- **Finish** asks for confirmation, then stores `end_time` (server clock).
- `downtime = end_time − stop_time` and `repair_time = end_time − start_time`
  are always **computed**, never stored or typed by hand.

## 7. KPI formulas

```
operating_time  = n_shift × h_shift × days-in-period   (planned hours)
MTTR            = Σ repair_time ÷ number of interventions
MTBF            = operating_time ÷ number of failures
Availability %  = MTBF ÷ (MTBF + MTTR)
Downtime rate   = Σ downtime ÷ operating_time
```

- `n_shift × h_shift` is the planned production time per machine **per day**;
  the selected period (a calendar week = 7 days, or a date range) scales it.
- **Availability is measured against planned (shift-based) time, not
  sensor-measured runtime — it is an approximation** (also noted in the UI).
- Weekly KPI inputs are precomputed in the `kpi_weekly` **materialized view**,
  refreshed in the background every `KPI_REFRESH_MINUTES`; the raw
  `interventions` table remains the source of truth.
- Targets are set per **equipment / line / project / global**; the most
  specific scope wins, and dashboard values show green/red against them.
- Failure **types** are managed by the admin (menu → *Failure types*): a short
  category list used only for KPI grouping. Renaming a type updates existing
  interventions; a type already used by an intervention can only be
  deactivated, never deleted. The technician's *problem description (cause)*
  and *action taken* are separate free-text fields and are never constrained
  by this list. Defaults are seeded by migration 0003.

## 8. Equipment CSV bulk-import (admin → Import)

Simple UTF-8 CSV with a header row:

```csv
project,line,equipment,n_shift,h_shift
VW270,Line 1,CRIMPMATIC 07,3,7.67
VW270,Line 1,SCHLEUNIGER 9500,3,7.67
```

- Missing projects/lines are created automatically.
- Duplicates (same line + equipment name) are skipped and counted.
- Invalid rows are reported with their row number; valid rows still import.
- Equipment is scoped to its line: the same machine name under two different
  lines is two distinct records.

## 9. Backups & restore

The `backup` service runs `pg_dump` **every 24 h** into `./backups/` on the
host (gzip, 14 most recent kept). Restore:

```bash
gunzip -c backups/maintenance-YYYYMMDD-HHMMSS.sql.gz \
  | docker compose exec -T db psql -U $POSTGRES_USER $POSTGRES_DB
```

Database files live in the named Docker volume `pgdata`, so `docker compose
down` (without `-v`) never deletes data.

## 10. Development

```bash
# Backend (needs a local PostgreSQL or the compose db)
cd backend
pip install -r requirements.txt
alembic upgrade head && python -m app.seed
uvicorn app.main:app --reload            # http://localhost:8000

# Frontend dev server (proxies /api to :8000)
cd frontend
npm install
npm run dev                              # http://localhost:5173

# Tests (KPI formulas + chronometer state transitions; run on in-memory SQLite)
cd backend && python -m pytest
```

## 11. Repository layout

```
docker-compose.yml     db (PostgreSQL 16) + app (FastAPI serving built React) + nightly backup
Dockerfile             multi-stage: node build → python image
backend/
  app/                 FastAPI app: models, schemas, security, routers, KPI engine
  alembic/             migrations (0001 schema, 0002 kpi_weekly materialized view)
  tests/               pytest suite
frontend/
  src/pages/           Profile · Intervention (chronometer) · History · admin/*
```

---

## 12. Authorship & support

**Built by Yassine Sinif** — AI & Data Engineer
AI/Data Software Engineer Intern — **Aptiv, Tangier (Morocco)**
Development period: **1 July 2026 – 21 August 2026**

Designed and developed end to end: PostgreSQL schema and migrations, FastAPI
backend (auth, RBAC, KPI engine, imports/exports, weekly reports), React +
TypeScript console, the predictive-maintenance risk module, and the AI
assistant layer.

Feel free to reach out for questions, handover, or support on any part of this
system:

| | |
|---|---|
| Email | yassinsinif4@gmail.com |
| Phone | +212 623842535 |
| Website | https://yassine-sinif.vercel.app/ |

The same details are declared in code at `backend/app/_meta.py` and logged once
on application startup.
