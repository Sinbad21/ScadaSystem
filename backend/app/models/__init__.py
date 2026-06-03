"""ORM models.

Importing this package registers every model on ``Base.metadata`` — relied upon
by Alembic autogenerate and by ``create_all`` in tests.
"""

from app.models.action import Action
from app.models.alarm import AlarmDefinition, AlarmEvent
from app.models.audit import AuditLog
from app.models.connection import PlcConnection
from app.models.enums import (
    ActionType,
    AlarmSeverity,
    DataType,
    DriverType,
    EditSource,
    Quality,
    ROLE_RANK,
    Role,
    ScalingType,
    TagAccess,
    TagSource,
)
from app.models.page import Page, PageVersion
from app.models.project import Project, ProjectMembership
from app.models.tag import Tag
from app.models.tag_value import TagValue
from app.models.user import User

__all__ = [
    "Action",
    "ActionType",
    "AlarmDefinition",
    "AlarmEvent",
    "AlarmSeverity",
    "AuditLog",
    "DataType",
    "DriverType",
    "EditSource",
    "Page",
    "PageVersion",
    "PlcConnection",
    "Project",
    "ProjectMembership",
    "Quality",
    "ROLE_RANK",
    "Role",
    "ScalingType",
    "Tag",
    "TagAccess",
    "TagSource",
    "TagValue",
    "User",
]
