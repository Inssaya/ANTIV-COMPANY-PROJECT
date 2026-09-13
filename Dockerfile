# Built by Yassine Sinif - AI & Data Engineer Intern - Aptiv, Tangier
# Development period: 1 July 2026 - 21 August 2026

# ---- Stage 1: build the React frontend ----
FROM node:20-alpine AS frontend
WORKDIR /frontend
COPY frontend/package.json frontend/package-lock.json* ./
RUN npm install
COPY frontend/ ./
RUN npm run build

# ---- Stage 2: Python backend serving API + built frontend ----
FROM python:3.11-slim
WORKDIR /srv

# postgresql-client provides pg_dump, which the "Back up now" button in the
# admin Data page shells out to. Without it, on-demand backups are unavailable
# and only the nightly `backup` service can produce a dump.
RUN apt-get update \
    && apt-get install --no-install-recommends -y postgresql-client \
    && rm -rf /var/lib/apt/lists/*

COPY backend/requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY backend/ ./
COPY --from=frontend /frontend/dist ./static

# Serialized ML models (Predictive Maintenance, Level 2) live here; mounted from
# the host in docker-compose so trained models survive a container rebuild.
RUN mkdir -p /models

EXPOSE 8000
# Wait for the database, apply migrations, seed the initial admin, then serve.
# See backend/docker-entrypoint.sh: the previous inline `&&` chain exited 1 —
# taking the whole container with it — whenever Postgres was a few seconds
# slower to come up than the app.
RUN chmod +x ./docker-entrypoint.sh
CMD ["./docker-entrypoint.sh"]
