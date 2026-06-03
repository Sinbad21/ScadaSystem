"""Contract §3 — Simulation rules (PlcConnection.config_json, driver=simulation).

A per-tag generator plus an optional closed-loop process model. The full
``SimulationDriver`` is Phase 7; this is the config-time validator.
"""

from __future__ import annotations

from typing import Annotated, Literal, Union

from pydantic import BaseModel, ConfigDict, Field


class _Gen(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ConstantGen(_Gen):
    type: Literal["constant"]
    value: float | bool


class RampGen(_Gen):
    type: Literal["ramp"]
    from_: float = Field(alias="from")
    to: float
    duration_s: float = Field(gt=0)
    repeat: bool = False

    model_config = ConfigDict(extra="forbid", populate_by_name=True)


class SineGen(_Gen):
    type: Literal["sine"]
    min: float
    max: float
    period_s: float = Field(gt=0)
    phase_s: float | None = None
    noise: float | None = None


class RandomGen(_Gen):
    type: Literal["random"]
    min: float
    max: float
    step: float | None = None  # random walk if set, else uniform


class _StepPoint(BaseModel):
    model_config = ConfigDict(extra="forbid")
    t_s: float = Field(ge=0)
    value: float | bool


class StepGen(_Gen):
    type: Literal["step"]
    values: list[_StepPoint] = Field(min_length=1)


class _SeqStep(BaseModel):
    model_config = ConfigDict(extra="forbid")
    value: float | bool
    duration_s: float = Field(gt=0)


class SequenceGen(_Gen):
    type: Literal["sequence"]
    steps: list[_SeqStep] = Field(min_length=1)
    loop: bool = False


class StateMachineGen(_Gen):
    type: Literal["statemachine"]
    states: list = Field(min_length=1)
    transitions: list = Field(default_factory=list)


class ManualGen(_Gen):
    type: Literal["manual"]
    initial: float | bool = False


Generator = Annotated[
    Union[
        ConstantGen,
        RampGen,
        SineGen,
        RandomGen,
        StepGen,
        SequenceGen,
        StateMachineGen,
        ManualGen,
    ],
    Field(discriminator="type"),
]


class TagSimConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")
    generator: Generator


class IntegratorRule(BaseModel):
    model_config = ConfigDict(extra="forbid")
    tag: str
    model: Literal["integrator"]
    rate_up: float
    when_up: str  # expression (§2)
    rate_down: float
    when_down: str  # expression (§2)
    min: float
    max: float
    noise: float | None = None


class FirstOrderRule(BaseModel):
    model_config = ConfigDict(extra="forbid")
    tag: str
    model: Literal["first_order"]
    target: float
    when: str  # expression (§2)
    ambient: float
    tau_s: float = Field(gt=0)
    noise: float | None = None


ProcessRule = Annotated[
    Union[IntegratorRule, FirstOrderRule],
    Field(discriminator="model"),
]


class ProcessModel(BaseModel):
    model_config = ConfigDict(extra="forbid")
    rules: list[ProcessRule] = Field(default_factory=list)


class SimulationConfigContract(BaseModel):
    model_config = ConfigDict(extra="forbid")
    scan_interval_ms: int = Field(default=500, gt=0)
    tags: dict[str, TagSimConfig] = Field(default_factory=dict)
    process_model: ProcessModel | None = None
