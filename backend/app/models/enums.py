"""Domain enumerations shared across models and JSON-contract validators.

Values mirror the master prompt (Fase 0) and the JSON contracts document, so
field names and allowed values stay consistent between the database, the
declarative config and the API.
"""

from __future__ import annotations

import enum


class Role(str, enum.Enum):
    """Per-project role (lives on ProjectMembership, never globally on User)."""

    admin = "admin"
    editor = "editor"
    operator = "operator"
    viewer = "viewer"


# Ordered privilege ranking for RBAC checks (higher == more privileged).
ROLE_RANK: dict[Role, int] = {
    Role.viewer: 0,
    Role.operator: 1,
    Role.editor: 2,
    Role.admin: 3,
}


class DriverType(str, enum.Enum):
    opcua = "opcua"
    s7comm = "s7comm"
    modbus = "modbus"
    simulation = "simulation"


class DataType(str, enum.Enum):
    bool = "bool"
    int = "int"
    uint = "uint"
    real = "real"
    string = "string"


class TagAccess(str, enum.Enum):
    """Source of truth for what may be read vs written on a tag."""

    read = "read"
    write = "write"
    readwrite = "readwrite"


class TagSource(str, enum.Enum):
    plc = "plc"
    expression = "expression"


class ScalingType(str, enum.Enum):
    none = "none"
    linear = "linear"
    sqrt = "sqrt"


class ActionType(str, enum.Enum):
    write_tag = "write_tag"
    set_bit = "set_bit"
    reset_bit = "reset_bit"
    toggle_bit = "toggle_bit"
    write_value = "write_value"
    navigate_page = "navigate_page"


class AlarmSeverity(str, enum.Enum):
    info = "info"
    warning = "warning"
    alarm = "alarm"
    critical = "critical"


class Quality(str, enum.Enum):
    """Aligned with BaseDriver.Quality (Phase 1)."""

    good = "good"
    bad = "bad"
    uncertain = "uncertain"


class EditSource(str, enum.Enum):
    """Provenance of a page version / audit entry."""

    manual = "manual"
    ai = "ai"
