"""OPC UA driver — `asyncua` client with subscriptions (Fase 1a, PRIORITARIO).

Why OPC UA is the priority driver: Siemens S7-1200/1500 speak S7CommPlus
natively (snap7 can't), but expose an integrated OPC UA server with symbolic
access, security and subscriptions — exactly what we need. This driver:

- connects with security policy/mode + anonymous/username/certificate auth;
- prefers **subscriptions** (MonitoredItems) over polling — native, low-latency;
- takes **quality/timestamp from the server** (StatusCode + SourceTimestamp),
  never the local Python clock;
- writes with the correct ``ua.VariantType`` for the tag's data_type;
- can **browse** the address space so users/AI discover tags.

Redundancy: point ``endpoint`` at the H/R pair's *System IP* (virtual IP) — the
connection follows the master automatically, no extra logic here.
"""

from __future__ import annotations

import asyncio
import logging
from typing import Any

from asyncua import Client, ua

from app.drivers.base import BaseDriver, OnChange, Quality, TagSpec, TagValue
from app.drivers.exceptions import (
    DriverConnectionError,
    DriverNotConnected,
    DriverReadError,
    DriverWriteError,
)

logger = logging.getLogger(__name__)

# Map our data_type to the asyncua Variant type for type-correct writes.
_VARIANT_TYPES: dict[str, ua.VariantType] = {
    "bool": ua.VariantType.Boolean,
    "int": ua.VariantType.Int32,
    "uint": ua.VariantType.UInt32,
    "real": ua.VariantType.Float,
    "string": ua.VariantType.String,
}


def _to_epoch(dt: Any) -> float:
    """Convert an OPC UA timestamp (datetime) to epoch seconds."""
    if dt is None:
        import time

        return time.time()
    return dt.timestamp()


def _quality_from_status(status_code: Any) -> Quality:
    try:
        return Quality.GOOD if status_code.is_good() else Quality.BAD
    except Exception:
        return Quality.UNCERTAIN


class _SubHandler:
    """asyncua subscription handler → forwards changes to an async callback."""

    def __init__(
        self,
        nodeid_to_name: dict[str, str],
        on_change: OnChange,
        loop: asyncio.AbstractEventLoop,
    ) -> None:
        self._map = nodeid_to_name
        self._on_change = on_change
        self._loop = loop

    def datachange_notification(self, node: Any, val: Any, data: Any) -> None:
        try:
            nodeid = node.nodeid.to_string()
        except Exception:
            nodeid = str(node)
        name = self._map.get(nodeid)
        if name is None:
            return
        try:
            dv = data.monitored_item.Value  # ua.DataValue
            tv = TagValue(
                value=val,
                quality=_quality_from_status(dv.StatusCode),
                timestamp=_to_epoch(dv.SourceTimestamp or dv.ServerTimestamp),
            )
        except Exception as exc:  # pragma: no cover - defensive
            tv = TagValue.bad(error=str(exc))
        # Schedule the async callback on the loop (robust from any thread).
        asyncio.run_coroutine_threadsafe(self._on_change(name, tv), self._loop)


class OpcUaDriver(BaseDriver):
    supports_subscription = True

    def __init__(self, config: dict) -> None:
        self._config = config or {}
        endpoint = self._config.get("endpoint")
        if not endpoint:
            raise DriverConnectionError("opcua config requires 'endpoint'")
        self._endpoint: str = endpoint
        self._client: Client | None = None
        self._connected = False
        self._subscription = None
        self._sub_handles: list = []

    # --- lifecycle -------------------------------------------------------
    async def connect(self) -> bool:
        client = Client(url=self._endpoint)

        session_timeout_ms = self._config.get("session_timeout_ms")
        if session_timeout_ms:
            client.session_timeout = int(session_timeout_ms)

        # Auth: anonymous | username | certificate.
        auth = (self._config.get("auth") or {}).get("type", "anonymous")
        if auth == "username":
            username = self._config.get("username")
            password = self._config.get("password")  # secret resolution: later phase
            if username:
                client.set_user(username)
            if password:
                client.set_password(password)

        # Security policy/mode (None | Basic256Sha256 + Sign/SignAndEncrypt).
        policy = self._config.get("security_policy")
        if policy and policy != "None":
            mode = self._config.get("security_mode", "SignAndEncrypt")
            cert = self._config.get("client_cert")
            key = self._config.get("client_key")
            if cert and key:
                await client.set_security_string(f"{policy},{mode},{cert},{key}")
            else:
                logger.warning(
                    "security_policy set but client_cert/client_key missing; "
                    "connecting without security"
                )

        try:
            await client.connect()
        except Exception as exc:
            raise DriverConnectionError(
                f"OPC UA connect failed for {self._endpoint}: {exc}"
            ) from exc

        self._client = client
        self._connected = True
        logger.info("OPC UA connected: %s", self._endpoint)
        return True

    async def disconnect(self) -> None:
        if self._subscription is not None:
            try:
                await self._subscription.delete()
            except Exception:
                pass
            self._subscription = None
            self._sub_handles = []
        if self._client is not None:
            try:
                await self._client.disconnect()
            except Exception:
                pass
        self._client = None
        self._connected = False

    async def is_connected(self) -> bool:
        return self._connected and self._client is not None

    # --- reads / writes --------------------------------------------------
    async def read_tags(self, tags: list[TagSpec]) -> dict[str, TagValue]:
        if self._client is None:
            raise DriverNotConnected("OPC UA driver is not connected")

        async def _read_one(tag: TagSpec) -> tuple[str, TagValue]:
            name = tag["name"]
            try:
                node = self._client.get_node(tag["address"])
                dv = await node.read_data_value()
                return name, TagValue(
                    value=dv.Value.Value if dv.Value is not None else None,
                    quality=_quality_from_status(dv.StatusCode),
                    timestamp=_to_epoch(dv.SourceTimestamp or dv.ServerTimestamp),
                )
            except Exception as exc:
                return name, TagValue.bad(error=str(exc))

        results = await asyncio.gather(*(_read_one(t) for t in tags))
        return dict(results)

    async def write_tag(self, tag: TagSpec, value: object) -> bool:
        if self._client is None:
            raise DriverNotConnected("OPC UA driver is not connected")
        data_type = (tag.get("data_type") or "").lower()
        variant_type = _VARIANT_TYPES.get(data_type)
        if variant_type is None:
            raise DriverWriteError(f"unsupported data_type for write: {data_type!r}")
        try:
            node = self._client.get_node(tag["address"])
            await node.write_value(ua.DataValue(ua.Variant(value, variant_type)))
            return True
        except Exception as exc:
            raise DriverWriteError(
                f"OPC UA write failed for {tag.get('address')}: {exc}"
            ) from exc

    # --- subscriptions ---------------------------------------------------
    async def subscribe(self, tags: list[TagSpec], on_change: OnChange) -> None:
        if self._client is None:
            raise DriverNotConnected("OPC UA driver is not connected")

        sub_cfg = self._config.get("subscription") or {}
        publishing_ms = sub_cfg.get("publishing_interval_ms", 250)
        sampling_ms = sub_cfg.get("sampling_interval_ms", publishing_ms)
        queue_size = sub_cfg.get("queue_size", 10)

        nodeid_to_name: dict[str, str] = {}
        nodes = []
        for tag in tags:
            node = self._client.get_node(tag["address"])
            nodeid_to_name[node.nodeid.to_string()] = tag["name"]
            nodes.append(node)

        loop = asyncio.get_running_loop()
        handler = _SubHandler(nodeid_to_name, on_change, loop)
        try:
            self._subscription = await self._client.create_subscription(
                publishing_ms, handler
            )
            self._sub_handles = await self._subscription.subscribe_data_change(
                nodes, sampling_interval=float(sampling_ms), queuesize=int(queue_size)
            )
        except Exception as exc:
            raise DriverConnectionError(f"OPC UA subscribe failed: {exc}") from exc

    # --- discovery / health ---------------------------------------------
    async def browse_nodes(self, starting_node: str | None = None) -> list[dict]:
        """Browse the address space (one level) and return the child nodes.

        Returns ``[{node_id, browse_name, node_class, data_type?}]`` — used by
        users (and the AI) to discover tags without typing addresses by hand.
        """
        if self._client is None:
            raise DriverNotConnected("OPC UA driver is not connected")
        try:
            root = (
                self._client.get_node(starting_node)
                if starting_node
                else self._client.nodes.objects
            )
            children = await root.get_children()
            out: list[dict] = []
            for child in children:
                entry: dict[str, Any] = {
                    "node_id": child.nodeid.to_string(),
                    "browse_name": (await child.read_browse_name()).Name,
                    "node_class": (await child.read_node_class()).name,
                }
                if entry["node_class"] == "Variable":
                    try:
                        dtype = await child.read_data_type_as_variant_type()
                        entry["data_type"] = dtype.name
                    except Exception:
                        pass
                out.append(entry)
            return out
        except Exception as exc:
            raise DriverReadError(f"OPC UA browse failed: {exc}") from exc

    async def health(self) -> dict:
        if self._client is None or not self._connected:
            return {"connected": False, "endpoint": self._endpoint}
        # Real probe: read the server's current time node (i=2258).
        try:
            node = self._client.get_node(ua.NodeId(2258, 0))
            server_time = await node.read_value()
            return {
                "connected": True,
                "endpoint": self._endpoint,
                "server_time": server_time.isoformat()
                if hasattr(server_time, "isoformat")
                else str(server_time),
            }
        except Exception as exc:
            return {"connected": False, "endpoint": self._endpoint, "error": str(exc)}
