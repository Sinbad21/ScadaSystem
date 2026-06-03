"""Redis client wrapper (live value cache + pub/sub fan-out).

In Phase 0 Redis is only exercised by the health probe; the runtime engine
(Phase 2) will use it for the live tag cache and the WebSocket fan-out. The
local ``.exe`` runtime swaps this for an in-memory implementation behind the
same surface, so callers never import ``redis`` directly.
"""

from __future__ import annotations

from redis import asyncio as aioredis

from app.core.config import settings

_client: aioredis.Redis | None = None


def get_redis() -> aioredis.Redis:
    """Return a lazily-created shared Redis client."""
    global _client
    if _client is None:
        _client = aioredis.from_url(
            settings.redis_url,
            encoding="utf-8",
            decode_responses=True,
        )
    return _client


async def check_redis() -> bool:
    """Lightweight connectivity probe used by the health endpoint."""
    try:
        client = get_redis()
        return bool(await client.ping())
    except Exception:
        return False


async def close_redis() -> None:
    global _client
    if _client is not None:
        await _client.aclose()
        _client = None
