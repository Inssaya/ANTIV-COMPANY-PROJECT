# Built by Yassine Sinif - AI & Data Engineer Intern - Aptiv, Tangier
# Development period: 1 July 2026 - 21 August 2026

"""FastAPI entrypoint: API under /api, built React app served as static files."""
import asyncio
import contextlib
import logging
import os

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text

from ._meta import BANNER
from .config import get_settings
from .database import engine
from .predictive.scheduler import shutdown_scheduler, start_scheduler
from .routers import (
    assistant,
    auth,
    catalogue,
    data,
    export,
    failure_types,
    imports,
    interventions,
    kpi,
    predictions,
    profile,
    reports,
    users,
)

logger = logging.getLogger("uvicorn.error")


def refresh_kpi_view() -> None:
    # CONCURRENTLY keeps dashboards readable during the refresh (needs the
    # unique index created in migration 0002).
    with engine.connect() as conn:
        conn.execute(text("REFRESH MATERIALIZED VIEW CONCURRENTLY kpi_weekly"))
        conn.commit()


async def _kpi_refresh_loop() -> None:
    interval = max(1, get_settings().kpi_refresh_minutes) * 60
    while True:
        try:
            await asyncio.to_thread(refresh_kpi_view)
        except Exception:  # keep the loop alive; dashboards fall back to stale data
            logger.exception("kpi_weekly refresh failed")
        await asyncio.sleep(interval)


@contextlib.asynccontextmanager
async def lifespan(_: FastAPI):
    logger.info("%s", BANNER)
    task = asyncio.create_task(_kpi_refresh_loop())
    # Nightly predictive-maintenance risk scoring (APScheduler, off-peak cron).
    start_scheduler()
    yield
    shutdown_scheduler()
    task.cancel()


app = FastAPI(
    title="Maintenance Intervention Platform",
    docs_url="/api/docs",
    openapi_url="/api/openapi.json",
    lifespan=lifespan,
)

app.include_router(auth.router)
app.include_router(users.router)
app.include_router(catalogue.router)
app.include_router(interventions.router)
app.include_router(profile.router)
app.include_router(kpi.router)
app.include_router(export.router)
app.include_router(imports.router)
app.include_router(failure_types.router)
app.include_router(data.router)
app.include_router(predictions.router)
app.include_router(assistant.router)
app.include_router(reports.router)


@app.get("/api/health")
def health() -> dict:
    return {"status": "ok"}


# ---- Serve the built React app (single origin: no separate frontend server) ----
STATIC_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "static")

if os.path.isdir(STATIC_DIR):
    app.mount("/assets", StaticFiles(directory=os.path.join(STATIC_DIR, "assets")), name="assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    def spa(full_path: str) -> FileResponse:
        # Client-side routing: any non-API path falls back to index.html.
        candidate = os.path.join(STATIC_DIR, full_path)
        if full_path and os.path.isfile(candidate):
            return FileResponse(candidate)
        # index.html must never be cached: it points at the hashed JS/CSS bundles,
        # and a stale copy makes browsers keep showing an old UI after deploys.
        return FileResponse(os.path.join(STATIC_DIR, "index.html"), headers={"Cache-Control": "no-cache"})
