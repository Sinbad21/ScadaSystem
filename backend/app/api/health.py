"""Health-check endpoints.

- ``/health/live``  — process liveness (always 200 if the app is up).
- ``/health/ready`` — readiness: reports DB and Redis connectivity. Returns 200
  when both are reachable, 503 otherwise (for orchestrators / compose healthcheck).
- ``/health``       — human-friendly summary with component statuses.

No mockup data: each component status reflects a real probe.
"""

from __future__ import annotations

from fastapi import APIRouter, Response, status

from app import __version__
from app.core.database import check_database
from app.core.redis import check_redis

router = APIRouter(prefix="/health", tags=["health"])


@router.get("/live")
async def live() -> dict:
    return {"status": "alive"}


@router.get("/ready")
async def ready(response: Response) -> dict:
    db_ok = await check_database()
    redis_ok = await check_redis()
    ok = db_ok and redis_ok
    if not ok:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return {
        "status": "ready" if ok else "not_ready",
        "components": {
            "database": "up" if db_ok else "down",
            "redis": "up" if redis_ok else "down",
        },
    }


@router.get("")
async def health() -> dict:
    db_ok = await check_database()
    redis_ok = await check_redis()
    return {
        "status": "ok" if (db_ok and redis_ok) else "degraded",
        "version": __version__,
        "components": {
            "database": "up" if db_ok else "down",
            "redis": "up" if redis_ok else "down",
        },
    }
