"""PlcConnection — a driver-typed link to a PLC (or a simulation).

``config_json`` holds the driver parameters (see JSON contracts §10), validated
against the per-driver schema before saving. Secrets (OPC UA passwords,
certificate/key material) are NEVER stored here in clear text: only a reference
to the secret store (``secret://...``) is kept; the value lives encrypted.
"""

from __future__ import annotations

import uuid
from typing import TYPE_CHECKING

from sqlalchemy import Boolean
from sqlalchemy import ForeignKey, Integer, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base, JSONType, make_enum
from app.models.enums import DriverType
from app.models.mixins import TimestampMixin, UUIDPkMixin

if TYPE_CHECKING:
    from app.models.tag import Tag


class PlcConnection(UUIDPkMixin, TimestampMixin, Base):
    __tablename__ = "plc_connections"

    project_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    driver_type: Mapped[DriverType] = mapped_column(
        make_enum(DriverType, "driver_type_enum"), nullable=False
    )
    # Driver parameters (JSON contracts §10). Secrets are references, not values.
    config_json: Mapped[dict] = mapped_column(JSONType, nullable=False, default=dict)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    # Only used by drivers without subscription support (S7 / Modbus polling).
    poll_interval_ms: Mapped[int] = mapped_column(Integer, default=1000, nullable=False)

    tags: Mapped[list["Tag"]] = relationship(
        back_populates="connection", cascade="all, delete-orphan"
    )
