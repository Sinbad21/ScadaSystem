"""Tag read + write endpoints (Fase 2 — minimal, for the live monitor).

Writes honour the safety chain: role (operator+) → tag writable (access) →
type coercion → driver write → AuditLog. Full Action execution and the editor
arrive in Phase 3; this is the primitive the runtime exposes.
"""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, require_project_role
from app.core.database import get_db
from app.models.audit import AuditLog
from app.models.enums import DataType, EditSource, Role, TagAccess
from app.models.tag import Tag
from app.models.user import User
from app.runtime.engine import get_runtime
from app.schemas.tag import TagOut, TagWrite

router = APIRouter(prefix="/projects/{project_id}/tags", tags=["tags"])


@router.get(
    "",
    response_model=list[TagOut],
    dependencies=[Depends(require_project_role(Role.viewer))],
)
async def list_tags(project_id: uuid.UUID, db: AsyncSession = Depends(get_db)) -> list[Tag]:
    result = await db.execute(select(Tag).where(Tag.project_id == project_id))
    return list(result.scalars().all())


def _coerce(value: object, data_type: DataType) -> object:
    if data_type == DataType.bool:
        if isinstance(value, bool):
            return value
        if isinstance(value, str):
            return value.strip().lower() in ("true", "1", "on", "yes")
        return bool(value)
    if data_type in (DataType.int, DataType.uint):
        return int(value)
    if data_type == DataType.real:
        return float(value)
    return str(value)


@router.post(
    "/{tag_id}/write",
    dependencies=[Depends(require_project_role(Role.operator))],
)
async def write_tag(
    project_id: uuid.UUID,
    tag_id: uuid.UUID,
    payload: TagWrite,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    tag = await db.get(Tag, tag_id)
    if tag is None or tag.project_id != project_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Tag not found")
    if tag.access not in (TagAccess.write, TagAccess.readwrite):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Tag '{tag.name}' is not writable (access={tag.access.value})",
        )

    try:
        value = _coerce(payload.value, tag.data_type)
    except (TypeError, ValueError):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"value not compatible with data_type {tag.data_type.value}",
        )

    runtime = get_runtime()
    if runtime is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="runtime engine not available",
        )
    try:
        await runtime.write(str(tag_id), value)
    except KeyError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"tag not served by a running connection: {exc}",
        ) from exc

    db.add(
        AuditLog(
            user_id=current_user.id,
            project_id=project_id,
            action_type="write_tag",
            tag_id=tag_id,
            new_value=str(value),
            source=EditSource.manual,
        )
    )
    return {"ok": True, "tag_id": str(tag_id), "value": value}
