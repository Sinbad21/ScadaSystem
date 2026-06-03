"""Shared primitives for the JSON contracts."""

from __future__ import annotations

import re
from typing import Annotated

from pydantic import Field

# Colours are hex strings (#rrggbb or #rgb); times always carry an explicit
# suffix (_ms, _s) on the field name (contracts "Convenzioni").
HexColor = Annotated[str, Field(pattern=r"^#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6})$")]

# A tag reference inside an expression: {tag_name} (single brace).
TAG_REF_RE = re.compile(r"\{([a-zA-Z_][a-zA-Z0-9_.]*)\}")

# A faceplate parameter placeholder: ${param.member} (dollar-brace).
PARAM_REF_RE = re.compile(r"\$\{([a-zA-Z_][a-zA-Z0-9_]*)\.([a-zA-Z_][a-zA-Z0-9_]*)\}")
