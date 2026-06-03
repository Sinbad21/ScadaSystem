"""Contract §8 — AlarmDefinition.

``condition`` is a boolean expression (§2). The ISA-18.2 fields (priority,
group, on/off-delay, hysteresis) are accepted here for forward-consistency but
only the core subset is persisted in Phase 0 — the full lifecycle and these
extensions land in **Phase 8**.
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import AlarmSeverity


class AlarmDefinitionContract(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str
    tag_id: str
    condition: str  # boolean expression (§2)
    severity: AlarmSeverity = AlarmSeverity.warning
    message: str | None = None
    enabled: bool = True

    # --- ISA-18.2 extensions (Phase 8); optional at the contract level --------
    priority: int | None = Field(default=None, ge=0)
    group: str | None = None
    on_delay_ms: int | None = Field(default=None, ge=0)
    off_delay_ms: int | None = Field(default=None, ge=0)
    hysteresis: float | None = None
