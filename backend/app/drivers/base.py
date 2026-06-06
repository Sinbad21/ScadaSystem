"""Abstract driver interface (Fase 1 — cuore del sistema multi-PLC).

Every protocol implements ``BaseDriver`` so the runtime never needs to know
which protocol sits underneath. Drivers that support server-side push
(OPC UA) set ``supports_subscription = True`` and implement ``subscribe()``;
the others (S7, Modbus) are polled by the runtime via ``read_tags()``.
"""

from __future__ import annotations

import enum
import time
from abc import ABC, abstractmethod
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import TypedDict


class Quality(enum.Enum):
    """Value quality, aligned with the WebSocket/historian quality strings."""

    GOOD = "good"
    BAD = "bad"
    UNCERTAIN = "uncertain"


@dataclass
class TagValue:
    """A single reading: value + quality + timestamp.

    ``timestamp`` is epoch seconds. For OPC UA it is the server's
    ``SourceTimestamp`` (not the local Python clock), as required by the spec.
    """

    value: object  # bool | int | float | str
    quality: Quality
    timestamp: float
    error: str | None = None

    @classmethod
    def bad(cls, error: str | None = None) -> "TagValue":
        return cls(value=None, quality=Quality.BAD, timestamp=time.time(), error=error)


class TagSpec(TypedDict, total=False):
    """The minimal tag description a driver needs.

    The runtime builds these from ``Tag`` rows; tests pass plain dicts.
    - ``name``: symbolic name (the key used in the returned mapping / on_change)
    - ``address``: protocol address (OPC UA NodeId, S7 DB offset, Modbus reg…)
    - ``data_type``: bool | int | uint | real | string (drives type coercion)
    """

    name: str
    address: str
    data_type: str


OnChange = Callable[[str, TagValue], Awaitable[None]]


class BaseDriver(ABC):
    # True only for drivers with native server push (OPC UA).
    supports_subscription: bool = False

    @abstractmethod
    async def connect(self) -> bool: ...

    @abstractmethod
    async def disconnect(self) -> None: ...

    @abstractmethod
    async def is_connected(self) -> bool: ...

    @abstractmethod
    async def read_tags(self, tags: list[TagSpec]) -> dict[str, TagValue]:
        """Batch-read tags. Returns ``{tag_name: TagValue}``. Used by polling."""

    @abstractmethod
    async def write_tag(self, tag: TagSpec, value: object) -> bool:
        """Write a value to a tag. Raises ``DriverWriteError`` on failure."""

    @abstractmethod
    async def health(self) -> dict:
        """Connection state (+ CPU/server info where available)."""

    async def subscribe(self, tags: list[TagSpec], on_change: OnChange) -> None:
        """Register a push subscription (override in drivers that support it)."""
        raise NotImplementedError(
            "This driver does not support subscriptions; use polling via read_tags()."
        )
