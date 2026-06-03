"""Database engine, session factory and portable column types.

The runtime is written against an *async* SQLAlchemy session so the very same
models and queries work on PostgreSQL+TimescaleDB (server/cloud) and on SQLite
(tests today, local ``.exe`` runtime in Phase 6). Dialect-specific types are
abstracted here so nothing downstream has to care which database is underneath.
"""

from __future__ import annotations

from collections.abc import AsyncGenerator

from sqlalchemy import JSON
from sqlalchemy import Enum as SAEnum
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase

from app.core.config import settings

# JSONB on PostgreSQL (indexable, the right choice for layout_json/config_json),
# plain JSON on SQLite so tests and the embedded runtime keep working.
JSONType = JSONB().with_variant(JSON(), "sqlite")


def make_enum(enum_cls: type, name: str) -> SAEnum:
    """Portable enum column: VARCHAR + CHECK on both PostgreSQL and SQLite.

    ``native_enum=False`` keeps the schema identical across the server stack and
    the embedded runtime, and avoids PostgreSQL ``CREATE TYPE`` management in
    Alembic (no fragile shared-type juggling when an enum is reused on several
    tables, e.g. ``Role``).
    """
    return SAEnum(enum_cls, name=name, native_enum=False, length=32)


class Base(DeclarativeBase):
    """Declarative base shared by every ORM model."""


# echo only when explicitly debugging SQL; pool_pre_ping keeps long-lived PLC
# gateway connections from handing out dead DB connections after a restart.
engine = create_async_engine(
    settings.database_url,
    echo=False,
    pool_pre_ping=True,
    future=True,
)

SessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autoflush=False,
)


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """FastAPI dependency yielding a scoped async session."""
    async with SessionLocal() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise


async def check_database() -> bool:
    """Lightweight connectivity probe used by the health endpoint."""
    from sqlalchemy import text

    try:
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
        return True
    except Exception:
        return False
