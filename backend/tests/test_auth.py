"""Authentication tests: register / login / me."""

from __future__ import annotations

from tests.conftest import auth_header, register_and_login


async def test_register_first_user_is_superadmin(client):
    resp = await client.post(
        "/api/v1/auth/register",
        json={"email": "boss@example.com", "password": "supersecret123"},
    )
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["email"] == "boss@example.com"
    assert body["is_superadmin"] is True


async def test_register_duplicate_email_conflicts(client):
    payload = {"email": "dup@example.com", "password": "supersecret123"}
    first = await client.post("/api/v1/auth/register", json=payload)
    assert first.status_code == 201
    second = await client.post("/api/v1/auth/register", json=payload)
    assert second.status_code == 409


async def test_register_rejects_short_password(client):
    resp = await client.post(
        "/api/v1/auth/register",
        json={"email": "weak@example.com", "password": "short"},
    )
    assert resp.status_code == 422


async def test_login_and_me(client):
    token = await register_and_login(client, "user@example.com")
    resp = await client.get("/api/v1/auth/me", headers=auth_header(token))
    assert resp.status_code == 200
    assert resp.json()["email"] == "user@example.com"


async def test_login_wrong_password(client):
    await client.post(
        "/api/v1/auth/register",
        json={"email": "real@example.com", "password": "supersecret123"},
    )
    resp = await client.post(
        "/api/v1/auth/login",
        data={"username": "real@example.com", "password": "wrongpassword"},
    )
    assert resp.status_code == 401


async def test_me_requires_auth(client):
    resp = await client.get("/api/v1/auth/me")
    assert resp.status_code == 401


async def test_me_rejects_garbage_token(client):
    resp = await client.get("/api/v1/auth/me", headers=auth_header("not-a-jwt"))
    assert resp.status_code == 401
