"""Page and PageVersion.

``layout_json`` is the declarative drawing (JSON contracts §4). Every save —
manual or AI — creates a new ``PageVersion`` snapshot so rollback is always
possible.
"""

from __future__ import annotations

import uuid
from typing import TYPE_CHECKING

from sqlalchemy import ForeignKey, Integer, String, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base, JSONType, make_enum
from app.models.enums import EditSource
from app.models.mixins import TimestampMixin, UUIDPkMixin

if TYPE_CHECKING:
    from app.models.action import Action


class Page(UUIDPkMixin, TimestampMixin, Base):
    __tablename__ = "pages"
    __table_args__ = (
        UniqueConstraint("project_id", "name", name="uq_page_project_name"),
    )

    project_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    layout_json: Mapped[dict] = mapped_column(JSONType, nullable=False, default=dict)
    current_version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)

    versions: Mapped[list["PageVersion"]] = relationship(
        back_populates="page", cascade="all, delete-orphan"
    )
    # Action has two FKs to pages (page_id and target_page_id for navigate_page),
    # so the join column must be stated explicitly.
    actions: Mapped[list["Action"]] = relationship(
        back_populates="page",
        cascade="all, delete-orphan",
        foreign_keys="Action.page_id",
    )


class PageVersion(UUIDPkMixin, TimestampMixin, Base):
    __tablename__ = "page_versions"
    __table_args__ = (
        UniqueConstraint("page_id", "version", name="uq_pageversion_page_version"),
    )

    page_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("pages.id", ondelete="CASCADE"), nullable=False, index=True
    )
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    layout_json: Mapped[dict] = mapped_column(JSONType, nullable=False)
    author_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    source: Mapped[EditSource] = mapped_column(
        make_enum(EditSource, "edit_source_enum"),
        nullable=False,
        default=EditSource.manual,
    )

    page: Mapped["Page"] = relationship(back_populates="versions")
