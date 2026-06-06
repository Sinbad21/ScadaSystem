"""Runtime engine + WebSocket integration tests (Fase 2).

Uses in-memory storage and the test SQLite DB — no Redis. Proves the full path:
SimulationDriver → engine → live cache + event bus, plus the write/closed-loop
and the WebSocket protocol (snapshot, value forwarding, subscribe/ping, auth).
"""

from __future__ import annotations

import asyncio
import uuid

import pytest

from app.api.ws import (
    _ClientState,
    _forward,
    _handle_op,
    _has_access,
    _resolve_user,
)
from app.core.security import create_access_token
from app.models.connection import PlcConnection
from app.models.enums import DataType, DriverType, Role, TagAccess, TagSource
from app.models.project import Project, ProjectMembership
from app.models.tag import Tag
from app.models.user import User
from app.runtime.engine import RuntimeEngine
from app.runtime.storage import (
    InMemoryEventBus,
    InMemoryLiveCache,
    NullHistorian,
    SqlHistorian,
    Storage,
)

SIM_CONFIG = {
    "scan_interval_ms": 100,
    "tags": {
        "portata_in": {"generator": {"type": "sine", "min": 0, "max": 250, "period_s": 10}},
        "pompa_carico": {"generator": {"type": "manual", "initial": False}},
    },
    "process_model": {
        "rules": [
            {
                "tag": "livello_vasca",
                "model": "integrator",
                "rate_up": 50.0,
                "when_up": "{pompa_carico}",
                "rate_down": 0.0,
                "when_down": "false",
                "min": 0,
                "max": 100,
            }
        ]
    },
}


async def _make_sim_project(sessionmaker):  # noqa: ANN001
    async with sessionmaker() as s:
        user = User(email=f"u{uuid.uuid4().hex}@x.com", password_hash="x")
        s.add(user)
        await s.flush()
        project = Project(name="Sim", owner_id=user.id)
        s.add(project)
        await s.flush()
        s.add(ProjectMembership(user_id=user.id, project_id=project.id, role=Role.admin))
        conn = PlcConnection(
            project_id=project.id,
            name="sim",
            driver_type=DriverType.simulation,
            config_json=SIM_CONFIG,
            enabled=True,
        )
        s.add(conn)
        await s.flush()
        tags = {
            "portata_in": Tag(
                project_id=project.id, plc_connection_id=conn.id, name="portata_in",
                address="portata_in", data_type=DataType.real, access=TagAccess.read,
                source=TagSource.plc,
            ),
            "pompa_carico": Tag(
                project_id=project.id, plc_connection_id=conn.id, name="pompa_carico",
                address="pompa_carico", data_type=DataType.bool, access=TagAccess.readwrite,
                source=TagSource.plc,
            ),
            "livello_vasca": Tag(
                project_id=project.id, plc_connection_id=conn.id, name="livello_vasca",
                address="livello_vasca", data_type=DataType.real, access=TagAccess.read,
                source=TagSource.plc,
            ),
        }
        s.add_all(list(tags.values()))
        await s.commit()
        return {
            "project_id": str(project.id),
            "user_id": user.id,
            "tag_ids": {k: str(v.id) for k, v in tags.items()},
        }


def _engine(sessionmaker):  # noqa: ANN001
    storage = Storage(InMemoryLiveCache(), InMemoryEventBus(), NullHistorian())
    return RuntimeEngine(storage, sessionmaker)


async def test_engine_publishes_values_to_cache(sessionmaker):
    info = await _make_sim_project(sessionmaker)
    engine = _engine(sessionmaker)
    await engine.reconcile()
    try:
        await asyncio.sleep(0.35)
        values = await engine.storage.cache.get_values(
            info["project_id"], list(info["tag_ids"].values())
        )
        assert info["tag_ids"]["portata_in"] in values
        # connection state recorded as connected
        states = await engine.storage.cache.get_connection_states(info["project_id"])
        assert "connected" in states.values()
    finally:
        await engine.stop()


async def test_engine_write_drives_closed_loop(sessionmaker):
    info = await _make_sim_project(sessionmaker)
    engine = _engine(sessionmaker)
    await engine.reconcile()
    try:
        await asyncio.sleep(0.2)
        # Start the pump via the write path → level integrates up.
        await engine.write(info["tag_ids"]["pompa_carico"], True)
        await asyncio.sleep(0.5)
        values = await engine.storage.cache.get_values(
            info["project_id"], [info["tag_ids"]["livello_vasca"]]
        )
        livello = values[info["tag_ids"]["livello_vasca"]]["value"]
        assert livello > 0
    finally:
        await engine.stop()


async def test_websocket_forwarding_end_to_end(sessionmaker):
    info = await _make_sim_project(sessionmaker)
    engine = _engine(sessionmaker)
    await engine.reconcile()

    class FakeWS:
        def __init__(self):
            self.sent: list[dict] = []

        async def send_json(self, data):
            self.sent.append(data)

    fake = FakeWS()
    state = _ClientState()
    state.tags = set(info["tag_ids"].values())
    pid = info["project_id"]
    try:
        async with engine.storage.bus.subscribe(f"project:{pid}") as events:
            task = asyncio.create_task(_forward(fake, events, state))
            await asyncio.sleep(0.4)  # let the sim tick + publish
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass
        value_msgs = [m for m in fake.sent if m.get("type") == "value"]
        assert value_msgs, "no value messages forwarded"
        assert value_msgs[0]["tag_id"] in state.tags
    finally:
        await engine.stop()


async def test_ws_handle_op_subscribe_snapshot_and_ping(sessionmaker):
    info = await _make_sim_project(sessionmaker)
    cache = InMemoryLiveCache()
    pid = info["project_id"]
    portata_id = info["tag_ids"]["portata_in"]
    await cache.set_value(pid, portata_id, {"value": 42.0, "quality": "good", "ts": 1})

    class FakeWS:
        def __init__(self):
            self.sent: list[dict] = []

        async def send_json(self, data):
            self.sent.append(data)

    fake = FakeWS()
    state = _ClientState()

    await _handle_op(
        fake, cache, pid, state,
        {"op": "subscribe", "channel": "tags", "tag_ids": [portata_id]},
    )
    assert portata_id in state.tags
    types = [m["type"] for m in fake.sent]
    assert "ack" in types and "snapshot" in types
    snapshot = next(m for m in fake.sent if m["type"] == "snapshot")
    assert snapshot["items"][0]["tag_id"] == portata_id
    assert snapshot["items"][0]["value"] == 42.0

    fake.sent.clear()
    await _handle_op(fake, cache, pid, state, {"op": "ping"})
    assert fake.sent[0]["type"] == "pong"

    fake.sent.clear()
    await _handle_op(fake, cache, pid, state, {"op": "frobnicate"})
    assert fake.sent[0]["type"] == "error"


async def test_sql_historian_records_value(sessionmaker):
    """The historian must accept a string tag_id and persist a tag_values row."""
    from sqlalchemy import func, select

    from app.models.tag_value import TagValue as TagValueRow

    info = await _make_sim_project(sessionmaker)
    historian = SqlHistorian(sessionmaker)
    await historian.record(info["tag_ids"]["portata_in"], "real", 12.34, "good", 1_700_000_000.0)

    async with sessionmaker() as s:
        count = await s.scalar(select(func.count()).select_from(TagValueRow))
    assert count == 1


async def test_ws_auth_helpers(sessionmaker):
    info = await _make_sim_project(sessionmaker)
    token = create_access_token(info["user_id"])

    user = await _resolve_user(sessionmaker, token)
    assert user is not None and user.id == info["user_id"]
    assert await _resolve_user(sessionmaker, "not-a-token") is None

    assert await _has_access(sessionmaker, user, uuid.UUID(info["project_id"])) is True
    # a fresh project the user is not a member of → no access
    async with sessionmaker() as s:
        other = Project(name="Other", owner_id=info["user_id"])
        s.add(other)
        await s.flush()
        other_id = other.id
        await s.commit()
    assert await _has_access(sessionmaker, user, other_id) is False
