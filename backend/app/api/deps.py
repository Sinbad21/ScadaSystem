"""Shared API dependencies: DB session, current user, per-project RBAC.

The role is resolved at request time from ``ProjectMembership`` — the single
source of truth for authorisation — so every query is scoped to (user, project)
and a permission change is effective immediately (never cached in the JWT).
"""

from __future__ import annotations

import uuid

import jwt
from fastapi import Depends, HTTPException, Path, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import SessionLocal, get_db
from app.core.security import decode_token
from app.models.enums import ROLE_RANK, Role
from app.models.project import ProjectMembership
from app.models.user import User

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/login")


def get_session_factory():
    """Return the async session factory (overridable in tests).

    Used where a request needs short-lived sessions outside the normal ``get_db``
    request lifecycle (e.g. the WebSocket endpoint, which only touches the DB at
    auth time and must not hold a session for the whole connection).
    """
    return SessionLocal

_CREDENTIALS_EXC = HTTPException(
    status_code=status.HTTP_401_UNAUTHORIZED,
    detail="Could not validate credentials",
    headers={"WWW-Authenticate": "Bearer"},
)


async def get_current_user(
    token: str = Depends(oauth2_scheme),
    db: AsyncSession = Depends(get_db),
) -> User:
    try:
        payload = decode_token(token)
        subject = payload.get("sub")
        if subject is None:
            raise _CREDENTIALS_EXC
        user_id = uuid.UUID(str(subject))
    except (jwt.PyJWTError, ValueError) as exc:
        raise _CREDENTIALS_EXC from exc

    user = await db.get(User, user_id)
    if user is None or not user.is_active:
        raise _CREDENTIALS_EXC
    return user


async def get_user_role(
    db: AsyncSession, user: User, project_id: uuid.UUID
) -> Role | None:
    """Return the user's role on a project, or ``None`` if not a member.

    A superadmin is treated as ``admin`` on every project (platform management).
    """
    if user.is_superadmin:
        return Role.admin
    result = await db.execute(
        select(ProjectMembership.role).where(
            ProjectMembership.user_id == user.id,
            ProjectMembership.project_id == project_id,
        )
    )
    return result.scalar_one_or_none()


def require_project_role(minimum: Role):
    """Dependency factory enforcing a minimum role on the path's ``project_id``.

    Usage::

        @router.get("/{project_id}", dependencies=[Depends(require_project_role(Role.viewer))])
    """

    async def _dependency(
        project_id: uuid.UUID = Path(...),
        user: User = Depends(get_current_user),
        db: AsyncSession = Depends(get_db),
    ) -> Role:
        role = await get_user_role(db, user, project_id)
        if role is None:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Not a member of this project",
            )
        if ROLE_RANK[role] < ROLE_RANK[minimum]:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Requires role '{minimum.value}' or higher (you are '{role.value}')",
            )
        return role

    return _dependency
