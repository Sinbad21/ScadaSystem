"""AlarmDefinition (when a tag is in alarm) and AlarmEvent (its lifecycle).

Phase 0 keeps the core fields; ISA-18.2 extensions (priority, group, delays,
hysteresis, shelving, suppression) arrive in Phase 8 with their own migration.
``condition`` is an expression (JSON contracts §2/§8).
"""

from __future__ import annotations

import uuid
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base, make_enum
from app.models.enums import AlarmSeverity
from app.models.mixins import TimestampMixin, UUIDPkMixin

if TYPE_CHECKING:
    pass


class AlarmDefinition(UUIDPkMixin, TimestampMixin, Base):
    __tablename__ = "alarm_definitions"

    project_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    tag_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("tags.id", ondelete="CASCADE"), nullable=False, index=True
    )
    # Boolean expression (JSON contracts §2); e.g. "{livello_vasca} > 90".
    condition: Mapped[str] = mapped_column(Text, nullable=False)
    severity: Mapped[AlarmSeverity] = mapped_column(
        make_enum(AlarmSeverity, "alarm_severity_enum"),
        nullable=False,
        default=AlarmSeverity.warning,
    )
    message: Mapped[str | None] = mapped_column(Text, nullable=True)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    events: Mapped[list["AlarmEvent"]] = relationship(
        back_populates="definition", cascade="all, delete-orphan"
    )


class AlarmEvent(UUIDPkMixin, Base):
    __tablename__ = "alarm_events"

    alarm_definition_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("alarm_definitions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    project_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    raised_at: Mapped["DateTime"] = mapped_column(
        DateTime(timezone=True), nullable=False, index=True
    )
    # NULL while still active.
    cleared_at: Mapped["DateTime | None"] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    acknowledged_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    acknowledged_at: Mapped["DateTime | None"] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    value_at_raise: Mapped[float | None] = mapped_column(Float, nullable=True)

    definition: Mapped["AlarmDefinition"] = relationship(back_populates="events")
