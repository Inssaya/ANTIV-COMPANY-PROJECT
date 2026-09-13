#!/bin/sh
# Built by Yassine Sinif - AI & Data Engineer Intern - Aptiv, Tangier
# Development period: 1 July 2026 - 21 August 2026
#
# Container startup: migrate, seed, serve.
#
# This used to be a one-line `alembic upgrade head && python -m app.seed &&
# uvicorn ...` in the Dockerfile. The `&&` chain made the container exit 1 the
# moment Postgres was not *already* accepting connections, and the platform
# reported it as "Exited with status 1". That race is normal, not exceptional:
#
#   - a managed host (Render/Fly/Railway) restarts the app and its database
#     together, and the database is the slower of the two;
#   - `depends_on: condition: service_healthy` in docker-compose only gates the
#     initial `compose up` — after a host reboot with `restart: unless-stopped`
#     this container races Postgres exactly like the backup service does;
#   - a managed database that was suspended needs a few seconds to wake.
#
# So: wait for the database to answer, and retry the migration a few times,
# before giving up. Retrying is safe — `alembic upgrade head` and `app.seed`
# are both idempotent.
set -e

DB_WAIT_TIMEOUT="${DB_WAIT_TIMEOUT:-90}"      # seconds to wait for the first connection
MIGRATE_RETRIES="${MIGRATE_RETRIES:-5}"       # attempts at `alembic upgrade head`

# ---- 1. Wait until the database accepts connections -------------------------
# See app/dbwait.py. It goes through SQLAlchemy and the app's own DATABASE_URL
# rather than pg_isready, so a wrong host, user or database surfaces here at
# deploy time; and it separates "not up yet" (retry until DB_WAIT_TIMEOUT) from
# "this will never work" (stop at once and print what to fix).
python -m app.dbwait "$DB_WAIT_TIMEOUT"

# ---- 2. Migrate, retrying transient failures --------------------------------
attempt=1
until alembic upgrade head; do
    if [ "$attempt" -ge "$MIGRATE_RETRIES" ]; then
        echo "entrypoint: migrations failed after ${attempt} attempts, giving up." >&2
        exit 1
    fi
    echo "entrypoint: migration attempt ${attempt} failed, retrying in 5s..." >&2
    attempt=$((attempt + 1))
    sleep 5
done

# ---- 3. Seed (never fatal) --------------------------------------------------
# Creating the initial admin is a convenience, not a precondition for serving.
# A hiccup here must not take the whole service down: log it and start anyway.
python -m app.seed || echo "entrypoint: seeding failed, starting the API anyway." >&2

# ---- 4. Serve ---------------------------------------------------------------
# exec, so uvicorn becomes PID 1 and receives the platform's SIGTERM directly
# (a clean shutdown instead of a 10s kill). Honour $PORT when the platform
# injects one (Render, Fly); fall back to 8000 for local docker-compose.
exec uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-8000}"
