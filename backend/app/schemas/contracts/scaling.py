"""Contract §1 — Tag scaling (raw→EU).

```
{ "type": "none" }
{ "type": "linear", "raw_min": 0, "raw_max": 27648, "eu_min": 0, "eu_max": 100, "clamp": true }
{ "type": "sqrt",   "raw_min": 0, "raw_max": 27648, "eu_min": 0, "eu_max": 250, "clamp": true }
```
"""

from __future__ import annotations

from typing import Annotated, Literal, Union

from pydantic import BaseModel, ConfigDict, Field, model_validator


class _ScaledBase(BaseModel):
    model_config = ConfigDict(extra="forbid")

    raw_min: float
    raw_max: float
    eu_min: float
    eu_max: float
    clamp: bool = True

    @model_validator(mode="after")
    def _check_span(self) -> "_ScaledBase":
        # raw span must be non-zero (division by zero in raw→EU otherwise).
        if self.raw_max == self.raw_min:
            raise ValueError("raw_max must differ from raw_min")
        return self


class NoneScaling(BaseModel):
    model_config = ConfigDict(extra="forbid")
    type: Literal["none"] = "none"


class LinearScaling(_ScaledBase):
    type: Literal["linear"]


class SqrtScaling(_ScaledBase):
    type: Literal["sqrt"]


ScalingContract = Annotated[
    Union[NoneScaling, LinearScaling, SqrtScaling],
    Field(discriminator="type"),
]


def validate_scaling(data: dict) -> dict:
    """Validate a scaling config dict and return its normalised form.

    Raises ``pydantic.ValidationError`` on a malformed shape.
    """
    from pydantic import TypeAdapter

    adapter = TypeAdapter(ScalingContract)
    return adapter.validate_python(data).model_dump()
