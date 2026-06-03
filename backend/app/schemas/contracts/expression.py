"""Contract §2 — Expression language (validation foundation).

An expression *calculates*, never writes. It lives in calculated tags
(``Tag.expression``), alarm conditions, object ``visible``/``enabled`` and the
conditions of scheduled tasks/triggers/interlocks.

Phase 0 ships a **lightweight, safe validator**: it extracts the ``{tag}``
references and rejects obviously dangerous constructs (``eval``, ``import``,
assignments, dunders, side effects). The full grammar (``lark`` / AST evaluator
with the function whitelist) belongs to the runtime in Phase 2 — but crucially
there is **never an ``eval()``**, here or there.
"""

from __future__ import annotations

import re

from app.schemas.contracts.common import TAG_REF_RE

# Tokens that must never appear in a declarative expression. This is a coarse
# safety net for config-time; the Phase 2 parser enforces the full whitelist.
_FORBIDDEN_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"\beval\b"),
    re.compile(r"\bexec\b"),
    re.compile(r"\bimport\b"),
    re.compile(r"\blambda\b"),
    re.compile(r"__"),  # dunder access
    re.compile(r";"),  # statement separator / side effects
    re.compile(r"`"),  # backticks
)

# Assignment ('=') is forbidden, but the comparison/operators ==, !=, >=, <=
# are allowed. Detect a bare '=' that is not part of one of those.
_BARE_ASSIGN_RE = re.compile(r"(?<![=!<>])=(?!=)")


def extract_tag_refs(expression: str) -> list[str]:
    """Return the distinct ``{tag_name}`` references, in order of appearance."""
    seen: list[str] = []
    for match in TAG_REF_RE.finditer(expression):
        name = match.group(1)
        if name not in seen:
            seen.append(name)
    return seen


def validate_expression(expression: str) -> list[str]:
    """Validate an expression string and return its referenced tag names.

    Raises ``ValueError`` if the expression is empty or contains a forbidden
    construct. Does **not** check that the referenced tags exist — that is done
    by the API at save time against the project's tags.
    """
    if not expression or not expression.strip():
        raise ValueError("expression must not be empty")

    for pattern in _FORBIDDEN_PATTERNS:
        if pattern.search(expression):
            raise ValueError(
                f"expression contains a forbidden construct: {pattern.pattern!r}"
            )
    if _BARE_ASSIGN_RE.search(expression):
        raise ValueError("assignment ('=') is not allowed in an expression")

    return extract_tag_refs(expression)
