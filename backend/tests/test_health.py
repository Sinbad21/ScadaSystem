"""Health endpoint tests."""

from __future__ import annotations

import app.api.health as health_module


async def test_live(client):
    resp = await client.get("/health/live")
    assert resp.status_code == 200
    assert resp.json() == {"status": "alive"}


async def test_root(client):
    resp = await client.get("/")
    assert resp.status_code == 200
    body = resp.json()
    assert body["phase"] == 0
    assert body["health"] == "/health"


async def test_health_reports_component_structure(client):
    resp = await client.get("/health")
    assert resp.status_code == 200
    body = resp.json()
    assert "components" in body
    assert set(body["components"]) == {"database", "redis"}


async def test_ready_ok_when_components_up(client, monkeypatch):
    async def _ok() -> bool:
        return True

    monkeypatch.setattr(health_module, "check_database", _ok)
    monkeypatch.setattr(health_module, "check_redis", _ok)

    resp = await client.get("/health/ready")
    assert resp.status_code == 200
    assert resp.json()["status"] == "ready"


async def test_ready_503_when_db_down(client, monkeypatch):
    async def _ok() -> bool:
        return True

    async def _down() -> bool:
        return False

    monkeypatch.setattr(health_module, "check_database", _down)
    monkeypatch.setattr(health_module, "check_redis", _ok)

    resp = await client.get("/health/ready")
    assert resp.status_code == 503
    assert resp.json()["components"]["database"] == "down"
