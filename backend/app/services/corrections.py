"""
backend/app/services/corrections.py

Pure logic: turn the (before, after) dicts of a PATCH into correction records.
No database, no framework, so it is unit-tested directly.
"""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from enum import Enum
from typing import Any

# Fields the server recomputes after an edit. They are consequences of a
# correction, never something the reviewer changed, so they must not count
# toward the correction rate.
DERIVED_FIELDS = frozenset({"gstin_checksum_valid", "totals_reconciled", "status"})


def to_plain(value: Any) -> Any:
    """JSON columns cannot store Decimal/date/Enum. Convert recursively."""
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, dict):
        return {k: to_plain(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [to_plain(v) for v in value]
    return value


def build_corrections(before: dict, after: dict) -> list[dict]:
    """One {field, old_value, new_value} per reviewer-edited field, sorted by field."""
    rows = []
    for field in sorted(after):
        if field in DERIVED_FIELDS or field not in before:
            continue
        rows.append(
            {
                "field": field,
                "old_value": to_plain(before[field]),
                "new_value": to_plain(after[field]),
            }
        )
    return rows
