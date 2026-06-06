"""FastAPI application entrypoint (Phase 0).

Wires the health-check endpoints and the versioned API (auth + projects with
per-project RBAC). PLC drivers, the runtime engine and WebSocket arrive in later
phases — this is the scaffold they plug into.
"""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app import __version__
from app.api import health, ws
from app.api.router import api_router
from app.core.config import settings
from app.core.database import SessionLocal
from app.core.redis import close_redis
from app.runtime.engine import RuntimeEngine, get_runtime, set_runtime
from app.runtime.storage import build_storage

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Start the runtime engine (connection manager): it connects enabled
    # PlcConnections, subscribes/polls, and pushes values to the cache + bus.
    if settings.runtime_autostart:
        storage = await build_storage(SessionLocal)
        engine = RuntimeEngine(storage, SessionLocal)
        set_runtime(engine)
        try:
            await engine.start()
            logger.info("runtime engine started")
        except Exception:
            logger.exception("runtime engine failed to start")
    yield
    engine = get_runtime()
    if engine is not None:
        await engine.stop()
        set_runtime(None)
    await close_redis()


app = FastAPI(
    title="SCADA Platform API",
    version=__version__,
    description="Web SCADA platform — backend (Phase 0: scaffolding & data model).",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(health.router)
app.include_router(api_router)
app.include_router(ws.router)


@app.get("/", tags=["meta"])
async def root() -> dict:
    return {
        "name": "SCADA Platform API",
        "version": __version__,
        "phase": 0,
        "docs": "/docs",
        "health": "/health",
    }


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=settings.debug)
