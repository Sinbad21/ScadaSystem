"""Application configuration.

Settings are read from environment variables (and an optional ``.env`` file).
The same code runs against the cloud/server stack (PostgreSQL + TimescaleDB +
Redis) and, in later phases, the local runtime (SQLite + in-memory) by simply
pointing ``DATABASE_URL`` / ``REDIS_URL`` at different backends. Nothing here is
PLC-specific — Phase 0 is only the foundations.
"""

from __future__ import annotations

from functools import lru_cache

from pydantic import Field, field_validator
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
    cors_origins: list[str] = Field(
        default=[
            "http://localhost:3000",
            "http://localhost:5173",
            "http://127.0.0.1:3000",
            "http://127.0.0.1:5173",
        ]
    )

    # --- Storico / TimescaleDB policy defaults (configurable per project) -
    history_compress_after_days: int = Field(default=7)
    history_retention_months: int = Field(default=12)

    @field_validator("cors_origins", mode="before")
    @classmethod
    def _split_cors(cls, value: object) -> object:
        """Allow CORS_ORIGINS to be a comma-separated string in env files."""
        if isinstance(value, str):
            stripped = value.strip()
            if stripped.startswith("["):
                return value  # let pydantic parse the JSON list
            return [item.strip() for item in stripped.split(",") if item.strip()]
        return value

    @property
    def is_sqlite(self) -> bool:
        return self.database_url.startswith("sqlite")


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
