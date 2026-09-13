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
# Asks SQLAlchemy, not pg_isready: it uses the very DATABASE_URL the app will
# use, so a wrong host or bad credentials surface here instead of looking ready.
echo "entrypoint: waiting for the database (up to ${DB_WAIT_TIMEOUT}s)..."
python - "$DB_WAIT_TIMEOUT" <<'PY'
import sys, time
from sqlalchemy import create_engine, text
from app.config import get_settings

deadline = time.monotonic() + float(sys.argv[1])
engine = create_engine(get_settings().database_url, pool_pre_ping=True)
last = None
while True:
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        print("entrypoint: database is up.")
        break
    except Exception as exc:  # not ready yet, or not reachable at all
        last = exc
        if time.monotonic() >= deadline:
            print(f"entrypoint: database still unreachable: {last}", file=sys.stderr)
            sys.exit(1)
        time.sleep(2)
PY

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
