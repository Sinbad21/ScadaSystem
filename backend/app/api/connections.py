"""PlcConnection listing (read-only) — lets the UI show the SIMULAZIONE badge."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require_project_role
from app.core.database import get_db
from app.models.connection import PlcConnection
from app.models.enums import DriverType, Role

router = APIRouter(prefix="/projects/{project_id}/connections", tags=["connections"])


class ConnectionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    driver_type: DriverType
    enabled: bool


@router.get(
    "",
    response_model=list[ConnectionOut],
    dependencies=[Depends(require_project_role(Role.viewer))],
)
async def list_connections(
    project_id: uuid.UUID, db: AsyncSession = Depends(get_db)
) -> list[PlcConnection]:
    result = await db.execute(
        select(PlcConnection).where(PlcConnection.project_id == project_id)
    )
    return list(result.scalars().all())
