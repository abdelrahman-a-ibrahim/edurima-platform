"""Health endpoints used by Kubernetes probes and uptime monitoring.

- ``GET /healthz`` (liveness): the process is up. Never touches dependencies, so
  a database outage doesn't make Kubernetes restart every pod in a loop.
- ``GET /readyz`` (readiness): dependencies are reachable; while it fails, the
  pod receives no traffic but keeps running.
"""

import asyncio

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from sqlalchemy import text

from edurima.core.db.deps import get_database

router = APIRouter(tags=["health"])

# Fail readiness quickly instead of hanging when a dependency is slow.
_CHECK_TIMEOUT_SECONDS = 2.0


@router.get("/healthz")
async def healthz() -> dict[str, str]:
    """Liveness: return ok as long as the process can serve requests."""
    return {"status": "ok"}


@router.get("/readyz")
async def readyz(request: Request) -> JSONResponse:
    """Readiness: check the database and, when configured, Valkey, with short timeouts."""
    checks: dict[str, str] = {}

    # Database: run a trivial query on the primary.
    try:
        engine = get_database(request).write_engine
        async with asyncio.timeout(_CHECK_TIMEOUT_SECONDS), engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
        checks["database"] = "ok"
    except Exception:  # noqa: BLE001 (any failure means "not ready")
        checks["database"] = "unavailable"

    # Valkey/Redis: only checked when configured (memory store is always "up").
    if request.app.state.settings.redis_url:
        try:
            async with asyncio.timeout(_CHECK_TIMEOUT_SECONDS):
                ok = await request.app.state.store.ping()
            checks["cache"] = "ok" if ok else "unavailable"
        except Exception:  # noqa: BLE001
            checks["cache"] = "unavailable"

    # Ready only if every check passed; 503 tells Kubernetes to stop routing traffic here.
    ready = all(v == "ok" for v in checks.values())
    return JSONResponse(
        {"status": "ok" if ready else "unavailable", "checks": checks},
        status_code=200 if ready else 503,
    )
