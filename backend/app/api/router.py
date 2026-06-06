"""Aggregate API router (versioned under /api/v1)."""

from __future__ import annotations

from fastapi import APIRouter

from app.api import auth, connections, projects, simulation, tags

api_router = APIRouter(prefix="/api/v1")
api_router.include_router(auth.router)
api_router.include_router(projects.router)
api_router.include_router(connections.router)
api_router.include_router(tags.router)
api_router.include_router(simulation.router)
