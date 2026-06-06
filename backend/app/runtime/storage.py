"""Storage abstraction for the runtime (live cache · event bus · historian).

The engine is written against these interfaces, never against Redis/Timescale
directly, so the *same* engine runs on the server stack (Redis + TimescaleDB)
and, in Phase 6, inside the local ``.exe`` (in-memory + SQLite). Tests inject
the in-memory implementations — no Redis required.
"""

from __future__ import annotations

import asyncio
import json
import logging
import uuid
from abc import ABC, abstractmethod
from collections import defaultdict
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import datetime, timezone

logging.getLogger(__name__)


# --- Live value cache -------------------------------------------------------
class LiveCache(ABC):
    @abstractmethod
    async def set_value(self, project_id: str, tag_id: str, payload: dict) -> None: ...

    @abstractmethod
    async def get_values(self, project_id: str, tag_ids: list[str]) -> dict[str, dict]: ...

    @abstractmethod
    async def set_connection_state(self, project_id: str, conn_id: str, state: str) -> None: ...

    @abstractmethod
    async def get_connection_states(self, project_id: str) -> dict[str, str]: ...


class InMemoryLiveCache(LiveCache):
    def __init__(self) -> None:
        self._values: dict[str, dict[str, dict]] = defaultdict(dict)
        self._conns: dict[str, dict[str, str]] = defaultdict(dict)

    async def set_value(self, project_id: str, tag_id: str, payload: dict) -> None:
        self._values[project_id][tag_id] = payload

    async def get_values(self, project_id: str, tag_ids: list[str]) -> dict[str, dict]:
        store = self._values.get(project_id, {})
        return {tid: store[tid] for tid in tag_ids if tid in store}

    async def set_connection_state(self, project_id: str, conn_id: str, state: str) -> None:
        self._conns[project_id][conn_id] = state

    async def get_connection_states(self, project_id: str) -> dict[str, str]:
        return dict(self._conns.get(project_id, {}))


class RedisLiveCache(LiveCache):
    def __init__(self, client) -> None:  # noqa: ANN001
        self._r = client

    async def set_value(self, project_id: str, tag_id: str, payload: dict) -> None:
        await self._r.set(f"live:{project_id}:{tag_id}", json.dumps(payload))

    async def get_values(self, project_id: str, tag_ids: list[str]) -> dict[str, dict]:
        if not tag_ids:
            return {}
        keys = [f"live:{project_id}:{tid}" for tid in tag_ids]
        raw = await self._r.mget(keys)
        out: dict[str, dict] = {}
        for tid, value in zip(tag_ids, raw):
            if value is not None:
                out[tid] = json.loads(value)
        return out

    async def set_connection_state(self, project_id: str, conn_id: str, state: str) -> None:
        await self._r.hset(f"conns:{project_id}", conn_id, state)

    async def get_connection_states(self, project_id: str) -> dict[str, str]:
        return await self._r.hgetall(f"conns:{project_id}")


# --- Event bus (pub/sub fan-out) -------------------------------------------
class EventBus(ABC):
    @abstractmethod
    async def publish(self, channel: str, message: dict) -> None: ...

    @abstractmethod
    @asynccontextmanager
    async def subscribe(self, channel: str) -> AsyncIterator[AsyncIterator[dict]]:
        yield  # pragma: no cover


class InMemoryEventBus(EventBus):
    """Single-process fan-out — used in tests and the local runtime."""

    def __init__(self) -> None:
        self._subs: dict[str, set[asyncio.Queue]] = defaultdict(set)

    async def publish(self, channel: str, message: dict) -> None:
        for queue in list(self._subs.get(channel, ())):
            queue.put_nowait(message)

    @asynccontextmanager
    async def subscribe(self, channel: str) -> AsyncIterator[AsyncIterator[dict]]:
        queue: asyncio.Queue = asyncio.Queue()
        self._subs[channel].add(queue)

        async def _iter() -> AsyncIterator[dict]:
            while True:
                yield await queue.get()

        try:
            yield _iter()
        finally:
            self._subs[channel].discard(queue)


class RedisEventBus(EventBus):
    def __init__(self, client) -> None:  # noqa: ANN001
        self._r = client

    async def publish(self, channel: str, message: dict) -> None:
        await self._r.publish(channel, json.dumps(message))

    @asynccontextmanager
    async def subscribe(self, channel: str) -> AsyncIterator[AsyncIterator[dict]]:
        pubsub = self._r.pubsub()
        await pubsub.subscribe(channel)

        async def _iter() -> AsyncIterator[dict]:
            async for msg in pubsub.listen():
                if msg.get("type") == "message":
                    yield json.loads(msg["data"])

        try:
            yield _iter()
        finally:
            await pubsub.unsubscribe(channel)
            await pubsub.aclose()


# --- Historian (time-series writes) ----------------------------------------
class Historian(ABC):
    @abstractmethod
    async def record(
        self, tag_id: str, data_type: str, value: object, quality: str, ts: float
    ) -> None: ...


class NullHistorian(Historian):
    async def record(self, *args, **kwargs) -> None:  # noqa: D401
        return None


class SqlHistorian(Historian):
    """Writes to the ``tag_values`` table (a TimescaleDB hypertable on the server,
    a plain table on SQLite). Best-effort: a historian hiccup must never break
    the live path."""

    def __init__(self, session_factory) -> None:  # noqa: ANN001
        self._session_factory = session_factory

    async def record(
        self, tag_id: str, data_type: str, value: object, quality: str, ts: float
    ) -> None:
        from app.models.tag_value import TagValue as TagValueRow

        row = TagValueRow(
            time=datetime.fromtimestamp(ts, tz=timezone.utc),
            tag_id=uuid.UUID(tag_id) if isinstance(tag_id, str) else tag_id,
            quality=quality,
        )
        if data_type == "bool":
            row.value_bool = bool(value)
        elif data_type == "string":
            row.value_string = None if value is None else str(value)
        else:
            row.value_numeric = None if value is None else float(value)

        try:
            async with self._session_factory() as session:
                session.add(row)
                await session.commit()
        except Exception:
            logging.getLogger(__name__).exception("historian write failed (dropped)")


# --- Bundle -----------------------------------------------------------------
class Storage:
    def __init__(self, cache: LiveCache, bus: EventBus, historian: Historian) -> None:
        self.cache = cache
        self.bus = bus
        self.historian = historian


async def build_storage(session_factory) -> Storage:  # noqa: ANN001
    """Build the production storage: Redis (cache + bus) + SQL historian.

    Falls back to in-memory cache/bus if Redis is unreachable, so the app still
    starts (degraded) — the same path the local ``.exe`` runtime uses.
    """
    from app.core.redis import get_redis

    historian = SqlHistorian(session_factory)
    try:
        client = get_redis()
        await client.ping()
        return Storage(RedisLiveCache(client), RedisEventBus(client), historian)
    except Exception:
        logging.getLogger(__name__).warning(
            "Redis unavailable; using in-memory live cache/bus"
        )
        return Storage(InMemoryLiveCache(), InMemoryEventBus(), historian)
