"""Simulation seed + tag listing API tests (via HTTP)."""

from __future__ import annotations

from tests.conftest import auth_header, register_and_login


async def test_seed_simulation_creates_connection_and_tags(client):
    token = await register_and_login(client, "owner@example.com")
    project_id = (
        await client.post(
            "/api/v1/projects", json={"name": "Demo"}, headers=auth_header(token)
        )
    ).json()["id"]

    resp = await client.post(
        f"/api/v1/projects/{project_id}/seed-simulation", headers=auth_header(token)
    )
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["driver_type"] == "simulation"
    assert body["created"] is True
    names = {t["name"] for t in body["tags"]}
    assert {"portata_in", "livello_vasca", "pompa_carico"} <= names

    # idempotent: a second call reuses the connection
    again = await client.post(
        f"/api/v1/projects/{project_id}/seed-simulation", headers=auth_header(token)
    )
    assert again.status_code == 201
    assert again.json()["created"] is False

    # tags are listable; connection shows up as simulation
    tags = (
        await client.get(
            f"/api/v1/projects/{project_id}/tags", headers=auth_header(token)
        )
    ).json()
    assert len(tags) == 7
    conns = (
        await client.get(
            f"/api/v1/projects/{project_id}/connections", headers=auth_header(token)
        )
    ).json()
    assert any(c["driver_type"] == "simulation" for c in conns)


async def test_write_without_runtime_returns_503(client):
    """In the HTTP test harness the runtime engine is not running."""
    token = await register_and_login(client, "owner2@example.com")
    project_id = (
        await client.post(
            "/api/v1/projects", json={"name": "Demo2"}, headers=auth_header(token)
        )
    ).json()["id"]
    seed = (
        await client.post(
            f"/api/v1/projects/{project_id}/seed-simulation", headers=auth_header(token)
        )
    ).json()
    pompa = next(t for t in seed["tags"] if t["name"] == "pompa_carico")

    resp = await client.post(
        f"/api/v1/projects/{project_id}/tags/{pompa['id']}/write",
        json={"value": True},
        headers=auth_header(token),
    )
    assert resp.status_code == 503


async def test_write_rejected_on_readonly_tag(client):
    token = await register_and_login(client, "owner3@example.com")
    project_id = (
        await client.post(
            "/api/v1/projects", json={"name": "Demo3"}, headers=auth_header(token)
        )
    ).json()["id"]
    seed = (
        await client.post(
            f"/api/v1/projects/{project_id}/seed-simulation", headers=auth_header(token)
        )
    ).json()
    portata = next(t for t in seed["tags"] if t["name"] == "portata_in")

    resp = await client.post(
        f"/api/v1/projects/{project_id}/tags/{portata['id']}/write",
        json={"value": 1.0},
        headers=auth_header(token),
    )
    assert resp.status_code == 403  # read-only tag
