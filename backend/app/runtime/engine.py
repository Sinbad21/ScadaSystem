"""Runtime engine — the connection manager that keeps data alive (Fase 2).

For every enabled ``PlcConnection`` it builds a driver (via ``DriverFactory``),
connects, and either subscribes (OPC UA / simulation) or polls (S7 / Modbus).
For each value it: applies raw→EU scaling, writes the live cache, records to the
historian (with per-tag deadband), and publishes on the event bus for the
WebSocket fan-out. Connection state changes are published too.

Written against the storage interfaces, so the same engine runs on the server
(Redis + TimescaleDB) and in the local ``.exe`` (in-memory + SQLite).
"""

from __future__ import annotations

import asyncio
import logging
import time
from dataclasses import dataclass, field

from sqlalchemy import select

from app.core.scaling import apply_scaling, invert_scaling
from app.drivers import TagSpec, TagValue, create_driver
from app.drivers.base import BaseDriver
from app.models.connection import PlcConnection
from app.models.enums import TagAccess, TagSource
from app.models.tag import Tag
from app.runtime.storage import Storage

logger = logging.getLogger(__name__)


@dataclass
class _TagInfo:
    id: str
    name: str
    address: str | None
    data_type: str
    access: str
    source: str
    scaling_type: str
    scaling_json: dict | None
    deadband: float | None


@dataclass
class _Handle:
    driver: BaseDriver
    project_id: str
    tagmap: dict[str, _TagInfo]  # tag name -> info
    poll_task: asyncio.Task | None = None
    last_hist: dict[str, float] = field(default_factory=dict)


class RuntimeEngine:
    def __init__(self, storage: Storage, session_factory, reconcile_interval_s: float = 15.0):  # noqa: ANN001
        self._storage = storage
        self._session_factory = session_factory
        self._handles: dict[str, _Handle] = {}
        self._tag_index: dict[str, tuple[str, _TagInfo]] = {}  # tag_id -> (conn_id, info)
        self._reconcile_interval = reconcile_interval_s
        self._supervisor: asyncio.Task | None = None
        self._lock = asyncio.Lock()

    @property
    def storage(self) -> Storage:
        return self._storage

    # --- lifecycle -------------------------------------------------------
    async def start(self) -> None:
        await self.reconcile()
        self._supervisor = asyncio.create_task(self._supervise())

    async def stop(self) -> None:
        if self._supervisor is not None:
            self._supervisor.cancel()
            try:
                await self._supervisor
            except asyncio.CancelledError:
                pass
            self._supervisor = None
        for conn_id in list(self._handles):
            await self._stop_connection(conn_id)

    async def _supervise(self) -> None:
        try:
            while True:
                await asyncio.sleep(self._reconcile_interval)
                await self.reconcile()
        except asyncio.CancelledError:
            raise
        except Exception:  # pragma: no cover - defensive
            logger.exception("runtime supervisor error")

    # --- reconcile -------------------------------------------------------
    async def reconcile(self) -> None:
        """Load enabled connections from the DB and start any not yet running."""
        async with self._lock:
            async with self._session_factory() as session:
                conns = (
                    await session.execute(
                        select(PlcConnection).where(PlcConnection.enabled.is_(True))
                    )
                ).scalars().all()
                wanted = {str(c.id) for c in conns}
                # Stop connections that are gone/disabled.
                for conn_id in list(self._handles):
                    if conn_id not in wanted:
                        await self._stop_connection(conn_id)
                # Start new ones.
                for conn in conns:
                    if str(conn.id) in self._handles:
                        continue
                    tags = (
                        await session.execute(
                            select(Tag).where(Tag.plc_connection_id == conn.id)
                        )
                    ).scalars().all()
                    await self._start_connection(conn, tags)

    async def _start_connection(self, conn: PlcConnection, tags: list[Tag]) -> None:
        conn_id = str(conn.id)
        project_id = str(conn.project_id)
        tagmap: dict[str, _TagInfo] = {}
        for t in tags:
            info = _TagInfo(
                id=str(t.id),
                name=t.name,
                address=t.address,
                data_type=t.data_type.value,
                access=t.access.value,
                source=t.source.value,
                scaling_type=t.scaling_type.value,
                scaling_json=t.scaling_json,
                deadband=t.deadband,
            )
            tagmap[t.name] = info
            self._tag_index[info.id] = (conn_id, info)

        try:
            driver = create_driver(conn.driver_type.value, conn.config_json or {})
        except Exception as exc:
            logger.warning("cannot build driver for %s: %s", conn.name, exc)
            return

        handle = _Handle(driver=driver, project_id=project_id, tagmap=tagmap)
        self._handles[conn_id] = handle

        try:
            await driver.connect()
        except Exception as exc:
            logger.warning("connection %s failed to connect: %s", conn.name, exc)
            await self._set_state(project_id, conn_id, "disconnected")
            # leave handle in place; supervisor will retry on next reconcile
            del self._handles[conn_id]
            return

        await self._set_state(project_id, conn_id, "connected")

        # readable tags: not write-only, not calculated (expression)
        readable = [
            self._spec(info)
            for info in tagmap.values()
            if info.access in (TagAccess.read.value, TagAccess.readwrite.value)
            and info.source == TagSource.plc.value
        ]

        if driver.supports_subscription:
            await driver.subscribe(readable, self._make_on_change(handle))
        else:
            handle.poll_task = asyncio.create_task(
                self._poll_loop(conn_id, handle, readable, conn.poll_interval_ms)
            )

    async def _stop_connection(self, conn_id: str) -> None:
        handle = self._handles.pop(conn_id, None)
        if handle is None:
            return
        if handle.poll_task is not None:
            handle.poll_task.cancel()
            try:
                await handle.poll_task
            except asyncio.CancelledError:
                pass
        try:
            await handle.driver.disconnect()
        except Exception:
            pass
        await self._set_state(handle.project_id, conn_id, "disconnected")

    # --- value path ------------------------------------------------------
    def _make_on_change(self, handle: _Handle):
        async def _on_change(name: str, tv: TagValue) -> None:
            info = handle.tagmap.get(name)
            if info is None:
                return
            await self._process_value(handle, info, tv)

        return _on_change

    async def _poll_loop(
        self, conn_id: str, handle: _Handle, specs: list[TagSpec], interval_ms: int
    ) -> None:
        interval = max(interval_ms, 50) / 1000.0
        try:
            while True:
                try:
                    values = await handle.driver.read_tags(specs)
                    for name, tv in values.items():
                        info = handle.tagmap.get(name)
                        if info is not None:
                            await self._process_value(handle, info, tv)
                except Exception:
                    logger.exception("poll cycle failed for %s", conn_id)
                await asyncio.sleep(interval)
        except asyncio.CancelledError:
            raise

    async def _process_value(self, handle: _Handle, info: _TagInfo, tv: TagValue) -> None:
        eu = apply_scaling(info.scaling_type, info.scaling_json, tv.value)
        ts_ms = int(tv.timestamp * 1000)
        quality = tv.quality.value
        payload = {"value": eu, "quality": quality, "ts": ts_ms}

        await self._storage.cache.set_value(handle.project_id, info.id, payload)

        if self._passes_deadband(handle, info, eu):
            await self._storage.historian.record(
                info.id, info.data_type, eu, quality, tv.timestamp
            )

        await self._storage.bus.publish(
            f"project:{handle.project_id}",
            {"type": "value", "tag_id": info.id, "value": eu, "quality": quality, "ts": ts_ms},
        )

    def _passes_deadband(self, handle: _Handle, info: _TagInfo, eu: object) -> bool:
        if not isinstance(eu, (int, float)) or isinstance(eu, bool) or not info.deadband:
            handle.last_hist.pop(info.id, None)
            return True
        last = handle.last_hist.get(info.id)
        if last is not None and abs(eu - last) < info.deadband:
            return False
        handle.last_hist[info.id] = eu
        return True

    async def _set_state(self, project_id: str, conn_id: str, state: str) -> None:
        await self._storage.cache.set_connection_state(project_id, conn_id, state)
        await self._storage.bus.publish(
            f"project:{project_id}",
            {"type": "connection", "connection_id": conn_id, "state": state, "ts": int(time.time() * 1000)},
        )

    @staticmethod
    def _spec(info: _TagInfo) -> TagSpec:
        return {"name": info.name, "address": info.address or info.name, "data_type": info.data_type}

    # --- writes ----------------------------------------------------------
    async def write(self, tag_id: str, value: object) -> None:
        """Write an EU value to a tag (inverse scaling applied) via its driver."""
        entry = self._tag_index.get(str(tag_id))
        if entry is None:
            raise KeyError("tag is not served by a running connection")
        conn_id, info = entry
        handle = self._handles.get(conn_id)
        if handle is None:
            raise KeyError("connection is not running")
        raw = invert_scaling(info.scaling_type, info.scaling_json, value)
        await handle.driver.write_tag(self._spec(info), raw)


# --- module singleton (set by the app lifespan; injected in tests) ---------
_engine: RuntimeEngine | None = None


def get_runtime() -> RuntimeEngine | None:
    return _engine


def set_runtime(engine: RuntimeEngine | None) -> None:
    global _engine
    _engine = engine
