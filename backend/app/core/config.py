"""Application configuration.

Settings are read from environment variables (and an optional ``.env`` file).
The same code runs against the cloud/server stack (PostgreSQL + TimescaleDB +
Redis) and, in later phases, the local runtime (SQLite + in-memory) by simply
pointing ``DATABASE_URL`` / ``REDIS_URL`` at different backends. Nothing here is
PLC-specific — Phase 0 is only the foundations.
"""

from __future__ import annotations

from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # --- Environment -----------------------------------------------------
    env: str = Field(default="development", description="development | production")
    debug: bool = Field(default=True)

    # Start the runtime engine (connection manager) on app startup. Disabled in
    # tests, which construct/inject their own engine.
    runtime_autostart: bool = Field(default=True)

    # --- Database --------------------------------------------------------
    # Async SQLAlchemy URL. Server/cloud → PostgreSQL+TimescaleDB (asyncpg);
    # tests / local runtime → SQLite (aiosqlite). Override via env in compose.
    database_url: str = Field(
        default="postgresql+asyncpg://scada:scada@localhost:5432/scada",
        description="Async SQLAlchemy database URL",
    )

    # --- Redis (live cache + pub/sub fan-out) ----------------------------
    redis_url: str = Field(default="redis://localhost:6379/0")

    # --- Security / JWT --------------------------------------------------
    # NEVER ship the default secret to production: override JWT_SECRET in env.
    # (>= 32 bytes to satisfy the HS256 recommended key length.)
    jwt_secret: str = Field(default="change-me-in-production-please-0123456789")
    jwt_algorithm: str = Field(default="HS256")
    access_token_expire_minutes: int = Field(default=720)  # 12h

    # --- CORS ------------------------------------------------------------
    # Stored as a plain string (comma-separated, or a JSON array) and parsed via
    # ``cors_origins_list``. Keeping it a ``str`` avoids pydantic-settings'
    # automatic JSON-decoding of complex env vars, so "a,b,c" just works.
    cors_origins: str = Field(
        default=(
            "http://localhost:3000,http://localhost:5173,"
            "http://127.0.0.1:3000,http://127.0.0.1:5173"
        )
    )

    # --- Storico / TimescaleDB policy defaults (configurable per project) -
    history_compress_after_days: int = Field(default=7)
    history_retention_months: int = Field(default=12)

    @property
    def cors_origins_list(self) -> list[str]:
        """Parse CORS_ORIGINS (comma-separated or JSON array) into a list."""
        raw = self.cors_origins.strip()
        if not raw:
            return []
        if raw.startswith("["):
            import json

            return list(json.loads(raw))
        return [item.strip() for item in raw.split(",") if item.strip()]

    @property
    def is_sqlite(self) -> bool:
        return self.database_url.startswith("sqlite")


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
