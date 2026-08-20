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
# Apply migrations, seed the initial admin, then start the API server.
# Honour $PORT when the platform injects one (Render, Fly, etc.); fall back to
# 8000 for local docker-compose.
CMD ["sh", "-c", "alembic upgrade head && python -m app.seed && uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
