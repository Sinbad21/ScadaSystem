"""Contract §4 — Page object (Page.layout_json).

The declarative drawing the runtime renders against live values. ``visible`` /
``enabled`` are expressions (§2) or the literals ``"true"`` / ``"false"``.
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.contracts.common import HexColor


class ObjectBinding(BaseModel):
    """A single binding of an object property to a tag.

    ``tag_id`` is a saved-config reference (UUID). ``map`` translates the tag
    value to a style key; ``format`` is a label template like ``"{v} rpm"``.
    """

    model_config = ConfigDict(extra="forbid")
    tag_id: str | None = None
    map: dict[str, str] | None = None
    format: str | None = None


class ObjectAction(BaseModel):
    """Reference to an Action (§6) fired by a trigger on this object."""

    model_config = ConfigDict(extra="forbid")
    trigger: str
    action_id: str


class PageObject(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    type: str  # must be in the object library (Phase 4); not enforced in Phase 0
    x: float = 0
    y: float = 0
    w: float = 0
    h: float = 0
    rotation: float = 0
    z: int = 0
    bindings: dict[str, ObjectBinding] = Field(default_factory=dict)
    style: dict[str, dict[str, Any]] = Field(default_factory=dict)
    # Expression (§2) or "true"/"false".
    visible: str = "true"
    enabled: str = "true"
    actions: list[ObjectAction] = Field(default_factory=list)


class Background(BaseModel):
    model_config = ConfigDict(extra="forbid")
    fill: HexColor | None = None


class CanvasSize(BaseModel):
    model_config = ConfigDict(extra="forbid")
    w: int = Field(gt=0)
    h: int = Field(gt=0)


class PageLayoutContract(BaseModel):
    model_config = ConfigDict(extra="forbid")
    objects: list[PageObject] = Field(default_factory=list)
    background: Background | None = None
    size: CanvasSize | None = None
