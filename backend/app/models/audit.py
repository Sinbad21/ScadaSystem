"""AuditLog — every PLC write is recorded here (no anonymous/untracked write)."""

from __future__ import annotations

import uuid

from sqlalchemy import DateTime, ForeignKey, String, Text, Uuid, func
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, make_enum
from app.models.enums import EditSource
from app.models.mixins import UUIDPkMixin


class AuditLog(UUIDPkMixin, Base):
    __tablename__ = "audit_logs"

    user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    project_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    timestamp: Mapped["DateTime"] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False, index=True
    )
    action_type: Mapped[str] = mapped_column(String(64), nullable=False)
    tag_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("tags.id", ondelete="SET NULL"), nullable=True
    )
    old_value: Mapped[str | None] = mapped_column(Text, nullable=True)
    new_value: Mapped[str | None] = mapped_column(Text, nullable=True)
    source: Mapped[EditSource] = mapped_column(
        make_enum(EditSource, "edit_source_enum"),
        nullable=False,
        default=EditSource.manual,
    )
