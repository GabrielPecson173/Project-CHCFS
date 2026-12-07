"""Placeholder filling. Plain substitution only, never str.format."""

import re
from collections.abc import Mapping
from typing import Final

PLACEHOLDERS: Final = (
    "patient_name",
    "first_name",
    "appointment_type",
    "date",
    "time",
    "health_center",
    "center_contact",
    "instructions",
)

_TOKEN = re.compile(r"\{([A-Za-z0-9_]*)\}")


def unknown_placeholders(text: str) -> list[str]:
    return sorted({name for name in _TOKEN.findall(text) if name not in PLACEHOLDERS})


def render_text(text: str, context: Mapping[str, str]) -> str:
    """Missing values become empty. Extra blank lines are collapsed."""
    filled = _TOKEN.sub(lambda match: context.get(match[1], ""), text)
    return re.sub(r"\n{3,}", "\n\n", filled).strip()
