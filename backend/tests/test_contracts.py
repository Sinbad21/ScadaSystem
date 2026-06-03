"""JSON-contract validator tests (scada-json-contracts.md §1–8)."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from app.schemas.contracts import (
    ActionContract,
    AlarmDefinitionContract,
    FaceplateTemplateContract,
    PageLayoutContract,
    SimulationConfigContract,
    TagTypeContract,
    extract_tag_refs,
    validate_expression,
    validate_scaling,
)


# --- §1 Scaling -------------------------------------------------------------
def test_scaling_none():
    assert validate_scaling({"type": "none"}) == {"type": "none"}


def test_scaling_linear_roundtrip():
    out = validate_scaling(
        {"type": "linear", "raw_min": 0, "raw_max": 27648, "eu_min": 0, "eu_max": 100}
    )
    assert out["clamp"] is True  # default applied
    assert out["eu_max"] == 100


def test_scaling_rejects_zero_span():
    with pytest.raises(ValidationError):
        validate_scaling(
            {"type": "linear", "raw_min": 5, "raw_max": 5, "eu_min": 0, "eu_max": 100}
        )


def test_scaling_rejects_unknown_type():
    with pytest.raises(ValidationError):
        validate_scaling({"type": "logarithmic"})


# --- §2 Expression ----------------------------------------------------------
def test_expression_extracts_tag_refs():
    refs = validate_expression("{portata_in} - {portata_out} + {portata_in}")
    assert refs == ["portata_in", "portata_out"]


def test_expression_extract_helper():
    assert extract_tag_refs("{a} > 1 and {b} < 2") == ["a", "b"]


@pytest.mark.parametrize(
    "expr",
    [
        "",
        "   ",
        "__import__('os')",
        "eval('2+2')",
        "x = 5",
        "{a}; {b}",
    ],
)
def test_expression_rejects_dangerous(expr):
    with pytest.raises(ValueError):
        validate_expression(expr)


def test_expression_allows_comparisons():
    # '==', '>=', '<=', '!=' must not be mistaken for assignment
    assert validate_expression("{a} == 1 and {b} >= 2 and {c} != 3") == ["a", "b", "c"]


# --- §3 Simulation ----------------------------------------------------------
def test_simulation_config_valid():
    cfg = SimulationConfigContract.model_validate(
        {
            "scan_interval_ms": 500,
            "tags": {
                "portata_in": {
                    "generator": {
                        "type": "sine",
                        "min": 0,
                        "max": 250,
                        "period_s": 120,
                        "noise": 3.0,
                    }
                },
                "pompa_run": {"generator": {"type": "manual", "initial": False}},
            },
            "process_model": {
                "rules": [
                    {
                        "tag": "livello_vasca",
                        "model": "integrator",
                        "rate_up": 2.0,
                        "when_up": "{pompa_carico}",
                        "rate_down": 1.5,
                        "when_down": "{valvola_scarico}",
                        "min": 0,
                        "max": 100,
                    }
                ]
            },
        }
    )
    assert cfg.tags["portata_in"].generator.type == "sine"


def test_simulation_rejects_unknown_generator():
    with pytest.raises(ValidationError):
        SimulationConfigContract.model_validate(
            {"tags": {"x": {"generator": {"type": "wobble"}}}}
        )


# --- §4 Layout --------------------------------------------------------------
def test_layout_valid():
    layout = PageLayoutContract.model_validate(
        {
            "objects": [
                {
                    "id": "pump_1",
                    "type": "pump",
                    "x": 120,
                    "y": 80,
                    "w": 64,
                    "h": 64,
                    "bindings": {
                        "state": {
                            "tag_id": "uuid-run",
                            "map": {"true": "running", "false": "stopped"},
                        }
                    },
                    "style": {"running": {"fill": "#22c55e"}},
                    "actions": [{"trigger": "click", "action_id": "uuid-act"}],
                }
            ],
            "background": {"fill": "#0b1220"},
            "size": {"w": 1920, "h": 1080},
        }
    )
    assert layout.objects[0].id == "pump_1"
    assert layout.objects[0].visible == "true"


def test_layout_rejects_bad_hex_color():
    with pytest.raises(ValidationError):
        PageLayoutContract.model_validate({"background": {"fill": "blue"}})


def test_layout_forbids_unknown_field():
    with pytest.raises(ValidationError):
        PageLayoutContract.model_validate({"objects": [], "bogus": 1})


# --- §6 Action --------------------------------------------------------------
def test_action_write_requires_target_tag():
    with pytest.raises(ValidationError):
        ActionContract.model_validate(
            {"trigger": "button_click:start", "action_type": "set_bit"}
        )


def test_action_navigate_requires_target_page():
    with pytest.raises(ValidationError):
        ActionContract.model_validate(
            {"trigger": "click", "action_type": "navigate_page"}
        )
    ok = ActionContract.model_validate(
        {
            "trigger": "click",
            "action_type": "navigate_page",
            "target_page_id": "uuid-page",
        }
    )
    assert ok.required_role.value == "operator"


# --- §8 Alarm ---------------------------------------------------------------
def test_alarm_definition_valid_with_isa_extensions():
    alarm = AlarmDefinitionContract.model_validate(
        {
            "name": "Vasca alta",
            "tag_id": "uuid-livello",
            "condition": "{livello_vasca} > 90",
            "severity": "alarm",
            "priority": 8,
            "group": "vasche",
            "on_delay_ms": 3000,
            "hysteresis": 2,
            "message": "Livello vasca sopra soglia",
        }
    )
    assert alarm.severity.value == "alarm"
    assert alarm.priority == 8


# --- §5 / §7 (contract shapes only; entities land in Phase 9) ---------------
def test_udt_contract_valid():
    udt = TagTypeContract.model_validate(
        {
            "name": "Motore",
            "members": [
                {"name": "run", "data_type": "bool", "role": "state", "access": "read"},
                {
                    "name": "cmd_start",
                    "data_type": "bool",
                    "role": "command",
                    "access": "write",
                },
            ],
        }
    )
    assert len(udt.members) == 2


def test_faceplate_template_contract_valid():
    fp = FaceplateTemplateContract.model_validate(
        {
            "name": "FP_Motore",
            "size": {"w": 80, "h": 80},
            "parameters": [{"name": "motor", "type": "udt", "udt": "Motore"}],
            "layout": {"objects": []},
        }
    )
    assert fp.name == "FP_Motore"
