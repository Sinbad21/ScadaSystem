"""Contract §7 — Faceplate / template definition and instance.

Contract shape only. Composite parametric objects (template + instances with
``${param.member}`` placeholders) are a **Phase 9** feature; the schema is fixed
here for forward-consistency.
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class FaceplateParameter(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str
    type: str  # e.g. "udt"
    udt: str | None = None


class FaceplateSize(BaseModel):
    model_config = ConfigDict(extra="forbid")
    w: int = Field(gt=0)
    h: int = Field(gt=0)


class FaceplateTemplateContract(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str
    size: FaceplateSize
    parameters: list[FaceplateParameter] = Field(default_factory=list)
    # Inner layout; objects reference ${param.member} placeholders. Kept loose
    # at the contract level (resolved/validated at instance time in Phase 9).
    layout: dict[str, Any]


class FaceplateInstanceContract(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str
    type: str = "faceplate_instance"
    template: str
    x: float = 0
    y: float = 0
    params: dict[str, str] = Field(default_factory=dict)
