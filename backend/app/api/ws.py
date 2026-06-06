"""WebSocket endpoint — real-time, read-only push (JSON contracts §9).

Values, alarms and connection state are pushed to clients here. **Writes never
go through this channel** — they use POST /actions (authenticated + audited).
Auth is via JWT (query param or first ``auth`` message) with project scope;
invalid → close 4401, no permission → 4403, malformed → 4400, server error 1011.
"""

from __future__ import annotations

import asyncio
import time
import uuid
from contextlib import suppress

import jwt
from fastapi import APIRouter, Depends, WebSocket, WebSocketDisconnect

from app.api.deps import get_session_factory, get_user_role
from app.core.security import decode_token
from app.models.user import User
from app.runtime.engine import get_runtime

router = APIRouter()


def _now_ms() -> int:
    return int(time.time() * 1000)


class _ClientState:
    def __init__(self) -> None:
        self.tags: set[str] = set()
        self.channels: set[str] = set()  # alarms | connections


async def _resolve_user(session_factory, token: str | None) -> User | None:  # noqa: ANN001
    if not token:
        return None
    try:
        payload = decode_token(token)
        user_id = uuid.UUID(str(payload.get("sub")))
    except (jwt.PyJWTError, ValueError, TypeError):
        return None
    async with session_factory() as session:
        user = await session.get(User, user_id)
        return user if user and user.is_active else None


async def _has_access(session_factory, user: User, project_id: uuid.UUID) -> bool:  # noqa: ANN001
    async with session_factory() as session:
        role = await get_user_role(session, user, project_id)
        return role is not None


@router.websocket("/ws")
async def ws_endpoint(
    websocket: WebSocket,
    session_factory=Depends(get_session_factory),  # noqa: ANN001
) -> None:
    await websocket.accept()

    token = websocket.query_params.get("token")
    if not token:
        # Fall back to a first-message handshake: {"op":"auth","token":"..."}
        try:
            first = await websocket.receive_json()
        except Exception:
            await websocket.close(code=4400)
            return
        if first.get("op") == "auth":
            token = first.get("token")

    user = await _resolve_user(session_factory, token)
    if user is None:
        await websocket.close(code=4401)
        return

    project_param = websocket.query_params.get("project_id")
    if not project_param:
        await websocket.close(code=4400)
        return
    try:
        project_id = uuid.UUID(project_param)
    except ValueError:
        await websocket.close(code=4400)
        return

    if not await _has_access(session_factory, user, project_id):
        await websocket.close(code=4403)
        return

    runtime = get_runtime()
    if runtime is None:
        await websocket.close(code=1011)
        return

    await websocket.send_json({"type": "ready", "server_ts": _now_ms()})

    state = _ClientState()
    cache = runtime.storage.cache
    pid = str(project_id)

    async with runtime.storage.bus.subscribe(f"project:{pid}") as events:
        forwarder = asyncio.create_task(_forward(websocket, events, state))
        try:
            while True:
                msg = await websocket.receive_json()
                await _handle_op(websocket, cache, pid, state, msg)
        except WebSocketDisconnect:
            pass
        except Exception:
            with suppress(Exception):
                await websocket.close(code=1011)
        finally:
            forwarder.cancel()
            with suppress(asyncio.CancelledError):
                await forwarder


async def _forward(websocket: WebSocket, events, state: _ClientState) -> None:  # noqa: ANN001
    async for event in events:
        etype = event.get("type")
        if etype == "value" and event.get("tag_id") in state.tags:
            await websocket.send_json(event)
        elif etype == "connection" and "connections" in state.channels:
            await websocket.send_json(event)
        elif etype == "alarm" and "alarms" in state.channels:
            await websocket.send_json(event)


async def _handle_op(websocket: WebSocket, cache, pid: str, state: _ClientState, msg: dict) -> None:  # noqa: ANN001
    op = msg.get("op")
    if op == "ping":
        await websocket.send_json({"type": "pong", "server_ts": _now_ms()})
        return
    if op == "subscribe":
        channel = msg.get("channel")
        if channel == "tags":
            tag_ids = [str(t) for t in msg.get("tag_ids", [])]
            state.tags.update(tag_ids)
            await websocket.send_json(
                {"type": "ack", "op": "subscribe", "channel": "tags", "count": len(tag_ids)}
            )
            values = await cache.get_values(pid, tag_ids)
            await websocket.send_json(
                {
                    "type": "snapshot",
                    "channel": "tags",
                    "items": [{"tag_id": tid, **payload} for tid, payload in values.items()],
                }
            )
        elif channel == "connections":
            state.channels.add("connections")
            states = await cache.get_connection_states(pid)
            await websocket.send_json(
                {"type": "ack", "op": "subscribe", "channel": "connections", "count": len(states)}
            )
            await websocket.send_json(
                {
                    "type": "snapshot",
                    "channel": "connections",
                    "items": [{"connection_id": cid, "state": st} for cid, st in states.items()],
                }
            )
        elif channel == "alarms":
            state.channels.add("alarms")
            # Alarm evaluation lands in the next Phase 2 slice; ack with empty state.
            await websocket.send_json(
                {"type": "ack", "op": "subscribe", "channel": "alarms", "count": 0}
            )
            await websocket.send_json({"type": "snapshot", "channel": "alarms", "items": []})
        else:
            await websocket.send_json(
                {"type": "error", "code": "bad_subscription", "message": "unknown channel"}
            )
        return
    if op == "unsubscribe":
        if msg.get("channel") == "tags":
            for tid in msg.get("tag_ids", []):
                state.tags.discard(str(tid))
        else:
            state.channels.discard(msg.get("channel"))
        return
    await websocket.send_json(
        {"type": "error", "code": "bad_message", "message": f"unknown op: {op}"}
    )
