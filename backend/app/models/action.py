"""Action — a declarative description of a write/navigation (JSON contracts §6).

Actions are data, not code. The runtime (Phase 2) executes them through the
write chain: role → tag writable (access) → interlock → type/range validation →
write_tag → AuditLog.
"""

from __future__ import annotations

import uuid
from typing import TYPE_CHECKING

from sqlalchemy import Boolean
from sqlalchemy import ForeignKey, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base, make_enum
from app.models.enums import ActionType, Role
from app.models.mixins import TimestampMixin, UUIDPkMixin

if TYPE_CHECKING:
    from app.models.page import Page


class Action(UUIDPkMixin, TimestampMixin, Base):
    __tablename__ = "actions"

    page_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("pages.id", ondelete="CASCADE"), nullable=False, index=True
    )
    # e.g. "button_click:start_btn"
    trigger: Mapped[str] = mapped_column(String(255), nullable=False)
    action_type: Mapped[ActionType] = mapped_column(
        make_enum(ActionType, "action_type_enum"), nullable=False
    )
    # write_* actions target a tag; navigate_page targets a page instead.
    target_tag_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("tags.id", ondelete="CASCADE"), nullable=True
    )
    target_page_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("pages.id", ondelete="CASCADE"), nullable=True
    )
    # Value cast to the target tag's data_type at runtime; stored as text/JSON.
    value: Mapped[str | None] = mapped_column(Text, nullable=True)
    required_role: Mapped[Role] = mapped_column(
        make_enum(Role, "role_enum"),
        nullable=False,
        default=Role.operator,
    )
    # Expression (JSON contracts §2) evaluated before writing; null = no interlock.
    interlock: Mapped[str | None] = mapped_column(Text, nullable=True)
    confirm: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    page: Mapped["Page"] = relationship(
        back_populates="actions", foreign_keys=[page_id]
    )
