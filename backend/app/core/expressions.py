"""Safe expression evaluator (the declarative logic language, §2).

Parses with Python's ``ast`` and evaluates over a **whitelisted** AST — no
``eval``, no attribute access, no calls except a fixed function set. Used by
calculated tags, the simulation process model (``when`` conditions), and later
alarm conditions and object visibility.

Supported: tag refs ``{name}`` → current value; numeric/string/bool literals
(``true``/``false``); arithmetic ``+ - * / %``; comparisons ``> < >= <= == !=``;
logic ``and or not``; grouping ``( )``; conditional ``if(cond, a, b)``; and the
functions ``min, max, abs, round, clamp, avg``.

Not yet supported (Phase 14): time-window functions like ``avg({t}, 5m)`` —
they need the historian and are rejected explicitly rather than mis-evaluated.
"""

from __future__ import annotations

import ast
import operator
import re
from typing import Any, Callable

from app.schemas.contracts.common import TAG_REF_RE

# Reject time-window/duration literals (e.g. 5m, 1h, 30s, 2d) up front.
_DURATION_RE = re.compile(r"\b\d+(?:\.\d+)?\s*[smhd]\b")
# A word-boundary if( call → mapped to the _IF function (if is a Python keyword).
_IF_RE = re.compile(r"\bif\s*\(")


class ExpressionError(ValueError):
    """Raised when an expression is invalid or uses a forbidden construct."""


def _fn_clamp(x: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, x))


def _fn_avg(*args: float) -> float:
    if not args:
        raise ExpressionError("avg() needs at least one argument")
    return sum(args) / len(args)


def _fn_if(cond: Any, a: Any, b: Any) -> Any:
    return a if cond else b


_FUNCTIONS: dict[str, Callable[..., Any]] = {
    "min": min,
    "max": max,
    "abs": abs,
    "round": round,
    "clamp": _fn_clamp,
    "avg": _fn_avg,
    "_IF": _fn_if,
}

_BIN_OPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.Mod: operator.mod,
}

_CMP_OPS = {
    ast.Gt: operator.gt,
    ast.Lt: operator.lt,
    ast.GtE: operator.ge,
    ast.LtE: operator.le,
    ast.Eq: operator.eq,
    ast.NotEq: operator.ne,
}

_LITERAL_NAMES = {"true": True, "false": False, "True": True, "False": False}


def _preprocess(expression: str) -> str:
    if _DURATION_RE.search(expression):
        raise ExpressionError(
            "time-window functions (e.g. avg({tag}, 5m)) are not supported yet"
        )
    # {tag.name} → _T("tag.name") ; if(...) → _IF(...)
    expr = TAG_REF_RE.sub(lambda m: f'_T("{m.group(1)}")', expression)
    expr = _IF_RE.sub("_IF(", expr)
    return expr


def extract_tags(expression: str) -> list[str]:
    """Distinct tag names referenced, in order."""
    seen: list[str] = []
    for m in TAG_REF_RE.finditer(expression):
        if m.group(1) not in seen:
            seen.append(m.group(1))
    return seen


def compile_expression(expression: str) -> ast.Expression:
    """Parse + validate an expression once; raises ExpressionError if invalid."""
    if not expression or not expression.strip():
        raise ExpressionError("expression must not be empty")
    try:
        tree = ast.parse(_preprocess(expression), mode="eval")
    except SyntaxError as exc:
        raise ExpressionError(f"syntax error: {exc.msg}") from exc
    _validate(tree)
    return tree


def evaluate(expression: str | ast.Expression, context: dict[str, Any]) -> Any:
    """Evaluate an expression against ``context`` ({tag_name: value})."""
    tree = expression if isinstance(expression, ast.Expression) else compile_expression(expression)
    return _eval_node(tree.body, context)


# --- validation (whitelist) -------------------------------------------------
_ALLOWED_NODES = (
    ast.Expression,
    ast.BoolOp,
    ast.And,
    ast.Or,
    ast.UnaryOp,
    ast.Not,
    ast.USub,
    ast.UAdd,
    ast.BinOp,
    ast.Compare,
    ast.Call,
    ast.Name,
    ast.Load,
    ast.Constant,
)


def _validate(tree: ast.Expression) -> None:
    for node in ast.walk(tree):
        if isinstance(node, tuple(_ALLOWED_NODES)):
            continue
        if isinstance(node, tuple(_BIN_OPS) + tuple(_CMP_OPS)):
            continue
        raise ExpressionError(f"disallowed expression element: {type(node).__name__}")
    # Calls may only target whitelisted function names (or the _T tag lookup).
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            if not isinstance(node.func, ast.Name):
                raise ExpressionError("only direct function calls are allowed")
            if node.func.id not in _FUNCTIONS and node.func.id != "_T":
                raise ExpressionError(f"unknown function: {node.func.id}")
            if node.keywords:
                raise ExpressionError("keyword arguments are not allowed")


# --- evaluation -------------------------------------------------------------
def _eval_node(node: ast.AST, ctx: dict[str, Any]) -> Any:
    if isinstance(node, ast.Constant):
        return node.value
    if isinstance(node, ast.Name):
        if node.id in _LITERAL_NAMES:
            return _LITERAL_NAMES[node.id]
        if node.id in _FUNCTIONS or node.id == "_T":
            return node.id
        raise ExpressionError(f"unknown name: {node.id}")
    if isinstance(node, ast.BoolOp):
        values = [_eval_node(v, ctx) for v in node.values]
        if isinstance(node.op, ast.And):
            return all(values)
        return any(values)
    if isinstance(node, ast.UnaryOp):
        operand = _eval_node(node.operand, ctx)
        if isinstance(node.op, ast.Not):
            return not operand
        if isinstance(node.op, ast.USub):
            return -operand
        return +operand
    if isinstance(node, ast.BinOp):
        left = _eval_node(node.left, ctx)
        right = _eval_node(node.right, ctx)
        return _BIN_OPS[type(node.op)](left, right)
    if isinstance(node, ast.Compare):
        left = _eval_node(node.left, ctx)
        result = True
        for op, comparator in zip(node.ops, node.comparators):
            right = _eval_node(comparator, ctx)
            result = result and _CMP_OPS[type(op)](left, right)
            left = right
        return result
    if isinstance(node, ast.Call):
        func_name = node.func.id  # type: ignore[attr-defined]
        if func_name == "_T":
            tag_name = node.args[0].value  # type: ignore[attr-defined]
            if tag_name not in ctx:
                raise ExpressionError(f"unknown tag in expression: {tag_name}")
            return ctx[tag_name]
        args = [_eval_node(a, ctx) for a in node.args]
        return _FUNCTIONS[func_name](*args)
    raise ExpressionError(f"cannot evaluate node: {type(node).__name__}")
