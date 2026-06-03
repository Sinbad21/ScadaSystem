"""Per-project RBAC tests (ProjectMembership is the source of truth)."""

from __future__ import annotations

from tests.conftest import auth_header, register_and_login


async def _make_users(client):
    # First user becomes superadmin; the rest are plain accounts.
    admin_token = await register_and_login(client, "admin@example.com")
    owner_token = await register_and_login(client, "owner@example.com")
    other_token = await register_and_login(client, "other@example.com")
    return admin_token, owner_token, other_token


async def test_creator_becomes_admin_and_can_read(client):
    _, owner_token, _ = await _make_users(client)
    resp = await client.post(
        "/api/v1/projects",
        json={"name": "Depuratore Nord"},
        headers=auth_header(owner_token),
    )
    assert resp.status_code == 201, resp.text
    project_id = resp.json()["id"]

    read = await client.get(
        f"/api/v1/projects/{project_id}", headers=auth_header(owner_token)
    )
    assert read.status_code == 200
    assert read.json()["name"] == "Depuratore Nord"


async def test_non_member_forbidden(client):
    _, owner_token, other_token = await _make_users(client)
    project_id = (
        await client.post(
            "/api/v1/projects",
            json={"name": "Sito A"},
            headers=auth_header(owner_token),
        )
    ).json()["id"]

    resp = await client.get(
        f"/api/v1/projects/{project_id}", headers=auth_header(other_token)
    )
    assert resp.status_code == 403


async def test_superadmin_can_read_any_project(client):
    admin_token, owner_token, _ = await _make_users(client)
    project_id = (
        await client.post(
            "/api/v1/projects",
            json={"name": "Sito B"},
            headers=auth_header(owner_token),
        )
    ).json()["id"]

    resp = await client.get(
        f"/api/v1/projects/{project_id}", headers=auth_header(admin_token)
    )
    assert resp.status_code == 200


async def test_admin_can_add_member_then_member_can_read(client):
    _, owner_token, other_token = await _make_users(client)
    project_id = (
        await client.post(
            "/api/v1/projects",
            json={"name": "Sito C"},
            headers=auth_header(owner_token),
        )
    ).json()["id"]

    # owner (admin) adds 'other' as viewer
    add = await client.post(
        f"/api/v1/projects/{project_id}/members",
        json={"email": "other@example.com", "role": "viewer"},
        headers=auth_header(owner_token),
    )
    assert add.status_code == 201, add.text
    assert add.json()["role"] == "viewer"

    # now 'other' can read
    read = await client.get(
        f"/api/v1/projects/{project_id}", headers=auth_header(other_token)
    )
    assert read.status_code == 200


async def test_viewer_cannot_add_member(client):
    _, owner_token, other_token = await _make_users(client)
    project_id = (
        await client.post(
            "/api/v1/projects",
            json={"name": "Sito D"},
            headers=auth_header(owner_token),
        )
    ).json()["id"]
    await client.post(
        f"/api/v1/projects/{project_id}/members",
        json={"email": "other@example.com", "role": "viewer"},
        headers=auth_header(owner_token),
    )

    # viewer 'other' tries to add a member → forbidden (needs admin)
    resp = await client.post(
        f"/api/v1/projects/{project_id}/members",
        json={"email": "admin@example.com", "role": "operator"},
        headers=auth_header(other_token),
    )
    assert resp.status_code == 403


async def test_list_my_projects_scoped_to_membership(client):
    _, owner_token, other_token = await _make_users(client)
    await client.post(
        "/api/v1/projects",
        json={"name": "Mine"},
        headers=auth_header(owner_token),
    )
    # 'other' has no memberships → empty list
    resp = await client.get("/api/v1/projects", headers=auth_header(other_token))
    assert resp.status_code == 200
    assert resp.json() == []
