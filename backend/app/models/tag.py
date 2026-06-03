"""Tag — the bridge between a real PLC point and the graphic objects.

Carries scaling (raw→EU), access mode (the source of truth for read/write),
optional expression source (calculated tags) and a per-tag history deadband.
"""

from __future__ import annotations

import uuid
from typing import TYPE_CHECKING

from sqlalchemy import Float, ForeignKey, String, Text, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base, JSONType, make_enum
from app.models.enums import DataType, ScalingType, TagAccess, TagSource
from app.models.mixins import TimestampMixin, UUIDPkMixin

if TYPE_CHECKING:
    from app.models.connection import PlcConnection


class Tag(UUIDPkMixin, TimestampMixin, Base):
    __tablename__ = "tags"
    __table_args__ = (
        UniqueConstraint("project_id", "name", name="uq_tag_project_name"),
    )

    project_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    # Nullable: calculated tags (source=expression) need no PLC connection.
    plc_connection_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey("plc_connections.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    name: Mapped[str] = mapped_column(String(255), nullable=False)
    # NodeId (OPC UA), DB+offset (S7), or register (Modbus); null for calculated.
    address: Mapped[str | None] = mapped_column(String(255), nullable=True)
    data_type: Mapped[DataType] = mapped_column(
        make_enum(DataType, "data_type_enum"), nullable=False
    )
    access: Mapped[TagAccess] = mapped_column(
        make_enum(TagAccess, "tag_access_enum"), nullable=False, default=TagAccess.read
    )
    source: Mapped[TagSource] = mapped_column(
        make_enum(TagSource, "tag_source_enum"), nullable=False, default=TagSource.plc
    )
    # Expression for calculated tags (source=expression); see JSON contracts §2.
    expression: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Scaling raw→EU (none | linear | sqrt); see JSON contracts §1.
    scaling_type: Mapped[ScalingType] = mapped_column(
        make_enum(ScalingType, "scaling_type_enum"),
        nullable=False,
        default=ScalingType.none,
    )
    scaling_json: Mapped[dict | None] = mapped_column(JSONType, nullable=True)

    unit: Mapped[str | None] = mapped_column(String(64), nullable=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Optional history deadband: only store to TimescaleDB when the value moves
    # by more than this threshold (keeps the hypertable from bloating).
    deadband: Mapped[float | None] = mapped_column(Float, nullable=True)

    connection: Mapped["PlcConnection | None"] = relationship(back_populates="tags")
