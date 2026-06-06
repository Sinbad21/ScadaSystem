"""FastAPI application entrypoint (Phase 0).

Wires the health-check endpoints and the versioned API (auth + projects with
per-project RBAC). PLC drivers, the runtime engine and WebSocket arrive in later
phases — this is the scaffold they plug into.
"""

from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app import __version__
from app.api import health
from app.api.router import api_router
from app.core.config import settings
from app.core.redis import close_redis


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Phase 0: nothing to warm up. The runtime engine (Phase 2) will start the
    # PLC connection manager here.
    yield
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
