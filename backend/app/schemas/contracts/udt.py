"""Contract §5 — UDT (TagType) definition and instance.

Contract shape only. The ``TagType`` entity, instantiation engine and editor
support land in **Phase 9**; the schema is fixed here so nothing downstream
guesses field names.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import DataType, TagAccess

MemberRole = Literal["state", "command", "alarm", "value"]


class UdtMember(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str
    data_type: DataType
    role: MemberRole
    access: TagAccess = TagAccess.read
    unit: str | None = None


class TagTypeContract(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str
    members: list[UdtMember] = Field(min_length=1)


class UdtInstanceContract(BaseModel):
    """Instance → creates tags ``instance_name.member`` mapped to real addresses."""

    model_config = ConfigDict(extra="forbid")
    udt: str
    instance_name: str
    connection_id: str
    address_map: dict[str, str]
