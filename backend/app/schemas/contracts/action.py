"""Contract §6 — Action.

Execution chain (runtime, Phase 2): role → tag writable (access) → interlock →
type/range validation → write_tag → AuditLog. ``navigate_page`` uses
``target_page_id`` instead of ``target_tag_id``.
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, model_validator

from app.models.enums import ActionType, Role


class ActionContract(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str | None = None
    page_id: str | None = None
    trigger: str
    action_type: ActionType
    target_tag_id: str | None = None
    target_page_id: str | None = None
    value: Any | None = None  # cast to the target tag's data_type at runtime
    required_role: Role = Role.operator
    interlock: str | None = None  # expression (§2)
    confirm: bool = False

    @model_validator(mode="after")
    def _check_target(self) -> "ActionContract":
        if self.action_type == ActionType.navigate_page:
            if not self.target_page_id:
                raise ValueError("navigate_page requires target_page_id")
        else:
            # write_tag / set_bit / reset_bit / toggle_bit / write_value
            if not self.target_tag_id:
                raise ValueError(f"{self.action_type.value} requires target_tag_id")
        return self
