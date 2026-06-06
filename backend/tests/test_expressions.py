"""Safe expression evaluator tests (§2)."""

from __future__ import annotations

import pytest

from app.core.expressions import ExpressionError, evaluate, extract_tags


def test_arithmetic_and_tags():
    assert evaluate("{a} + {b} * 2", {"a": 1, "b": 3}) == 7


def test_comparison_and_logic():
    ctx = {"livello": 92, "bypass": False}
    assert evaluate("{livello} > 90 and not {bypass}", ctx) is True
    assert evaluate("{livello} > 95 or {bypass}", ctx) is False


def test_if_function():
    assert evaluate("if({x} > 0, 10, -10)", {"x": 5}) == 10
    assert evaluate("if({x} > 0, 10, -10)", {"x": -5}) == -10


def test_whitelisted_functions():
    assert evaluate("clamp({x}, 0, 100)", {"x": 150}) == 100
    assert evaluate("avg({a}, {b}, {c})", {"a": 1, "b": 2, "c": 3}) == 2
    assert evaluate("max({a}, {b})", {"a": 1, "b": 9}) == 9
    assert evaluate("abs(0 - {x})", {"x": 7}) == 7


def test_bool_literals():
    assert evaluate("{run} == true", {"run": True}) is True
    assert evaluate("{run} != false", {"run": True}) is True


def test_extract_tags():
    assert extract_tags("{portata_in} - {portata_out} + {portata_in}") == [
        "portata_in",
        "portata_out",
    ]


def test_unknown_tag_raises():
    with pytest.raises(ExpressionError):
        evaluate("{missing} > 1", {"present": 1})


@pytest.mark.parametrize(
    "expr",
    [
        "__import__('os')",
        "eval('2+2')",
        "{a}.something",
        "open('x')",
        "{a} = 5",
        "",
    ],
)
def test_rejects_dangerous_or_invalid(expr):
    with pytest.raises(ExpressionError):
        evaluate(expr, {"a": 1})


def test_time_window_rejected_for_now():
    with pytest.raises(ExpressionError):
        evaluate("avg({t}, 5m)", {"t": 1})
