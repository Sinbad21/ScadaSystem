"""Project routes — minimal, but enough to exercise per-project RBAC.

Creating a project makes the creator an ``admin`` via ``ProjectMembership``.
Reading a project requires ``viewer``+; managing members requires ``admin``.
The full CRUD for connections/tags/pages belongs to later phases.
"""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, require_project_role
from app.core.database import get_db
from app.models.enums import Role
from app.models.project import Project, ProjectMembership
from app.models.user import User
from app.schemas.project import (
    MembershipCreate,
    MembershipOut,
    ProjectCreate,
    ProjectOut,
)

router = APIRouter(prefix="/projects", tags=["projects"])


@router.post("", response_model=ProjectOut, status_code=status.HTTP_201_CREATED)
async def create_project(
    payload: ProjectCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Project:
    project = Project(
        name=payload.name,
        description=payload.description,
        owner_id=current_user.id,
    )
    db.add(project)
    await db.flush()
    # The owner is admin on their own project.
    db.add(
        ProjectMembership(
            user_id=current_user.id, project_id=project.id, role=Role.admin
        )
    )
    await db.flush()
    await db.refresh(project)
    return project


@router.get("", response_model=list[ProjectOut])
async def list_my_projects(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[Project]:
    if current_user.is_superadmin:
        result = await db.execute(select(Project))
        return list(result.scalars().all())
    result = await db.execute(
        select(Project)
        .join(ProjectMembership, ProjectMembership.project_id == Project.id)
        .where(ProjectMembership.user_id == current_user.id)
    )
    return list(result.scalars().all())


@router.get(
    "/{project_id}",
    response_model=ProjectOut,
    dependencies=[Depends(require_project_role(Role.viewer))],
)
async def get_project(
    project_id: uuid.UUID, db: AsyncSession = Depends(get_db)
) -> Project:
    project = await db.get(Project, project_id)
    if project is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Project not found"
        )
    return project


@router.get(
    "/{project_id}/members",
    response_model=list[MembershipOut],
    dependencies=[Depends(require_project_role(Role.viewer))],
)
async def list_members(
    project_id: uuid.UUID, db: AsyncSession = Depends(get_db)
) -> list[ProjectMembership]:
    result = await db.execute(
        select(ProjectMembership).where(ProjectMembership.project_id == project_id)
    )
    return list(result.scalars().all())


@router.post(
    "/{project_id}/members",
    response_model=MembershipOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_project_role(Role.admin))],
)
async def add_member(
    project_id: uuid.UUID,
    payload: MembershipCreate,
    db: AsyncSession = Depends(get_db),
) -> ProjectMembership:
    # Resolve the target user by id or email.
    if payload.user_id is not None:
        target = await db.get(User, payload.user_id)
    elif payload.email is not None:
        result = await db.execute(
            select(User).where(func.lower(User.email) == payload.email.lower())
        )
        target = result.scalar_one_or_none()
    else:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Provide user_id or email",
        )
    if target is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="User not found"
        )

    existing = await db.execute(
        select(ProjectMembership).where(
            ProjectMembership.user_id == target.id,
            ProjectMembership.project_id == project_id,
        )
    )
    membership = existing.scalar_one_or_none()
    if membership is not None:
        membership.role = payload.role  # idempotent: update the role
    else:
        membership = ProjectMembership(
            user_id=target.id, project_id=project_id, role=payload.role
        )
        db.add(membership)
    await db.flush()
    await db.refresh(membership)
    return membership
