"""Declarative JSON-contract validators (scada-json-contracts.md §1–8).

These Pydantic models are the single source of truth for the *shapes* of the
declarative configuration: tag scaling, expressions, simulation rules, page
layout, UDT, actions, faceplates and alarms. Every ``..._json`` field is
validated against these before being persisted — on failure the API raises an
explicit error and nothing is saved partially.

Phase 0 ships the validators (foundations). The entities/editors that *use* some
of them arrive later (UDT & Faceplate → Phase 9), but the contract shapes are
fixed now so the rest of the system never has to guess a field name.
"""

from app.schemas.contracts.action import ActionContract
from app.schemas.contracts.alarm import AlarmDefinitionContract
from app.schemas.contracts.expression import (
    extract_tag_refs,
    validate_expression,
)
from app.schemas.contracts.faceplate import (
    FaceplateInstanceContract,
    FaceplateTemplateContract,
)
from app.schemas.contracts.layout import PageLayoutContract, PageObject
from app.schemas.contracts.scaling import ScalingContract, validate_scaling
from app.schemas.contracts.simulation import SimulationConfigContract
from app.schemas.contracts.udt import TagTypeContract, UdtInstanceContract

__all__ = [
    "ActionContract",
    "AlarmDefinitionContract",
    "FaceplateInstanceContract",
    "FaceplateTemplateContract",
    "PageLayoutContract",
    "PageObject",
    "ScalingContract",
    "SimulationConfigContract",
    "TagTypeContract",
    "UdtInstanceContract",
    "extract_tag_refs",
    "validate_expression",
    "validate_scaling",
]
