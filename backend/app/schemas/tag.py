"""Tag API schemas (read + write)."""

from __future__ import annotations

import uuid
from typing import Any

from pydantic import BaseModel, ConfigDict

from app.models.enums import DataType, TagAccess, TagSource


class TagOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    data_type: DataType
    access: TagAccess
    source: TagSource
    unit: str | None = None
    description: str | None = None
    plc_connection_id: uuid.UUID | None = None


class TagWrite(BaseModel):
    value: Any
