"""TagValue — the historian row, stored in a TimescaleDB hypertable.

At the SQLAlchemy level this is an ordinary table; the Alembic migration turns
it into a hypertable and attaches compression + retention policies (PostgreSQL/
TimescaleDB only). On SQLite (tests, embedded runtime) it stays a plain table,
which is exactly what we want.

Note: the hypertable's primary key is composite ``(time, tag_id)`` rather than a
surrogate UUID, because TimescaleDB requires the partitioning column to be part
of any unique constraint.
"""

from __future__ import annotations

import uuid

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class TagValue(Base):
    __tablename__ = "tag_values"

    time: Mapped["DateTime"] = mapped_column(
        DateTime(timezone=True), primary_key=True, nullable=False
    )
    tag_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("tags.id", ondelete="CASCADE"),
        primary_key=True,
        nullable=False,
    )
    # Exactly one of the value columns is populated, per the tag's data_type.
    value_numeric: Mapped[float | None] = mapped_column(Float, nullable=True)
    value_bool: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    value_string: Mapped[str | None] = mapped_column(Text, nullable=True)
    quality: Mapped[str] = mapped_column(String(16), nullable=False, default="good")
