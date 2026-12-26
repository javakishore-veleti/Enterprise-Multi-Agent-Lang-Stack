"""Quality criteria for one patient record, evaluated from the stored values.

The criteria live in patient_quality_criteria.json so the team can review and
version them. This module only applies them to the record the agent reads.
"""

from __future__ import annotations

import json
from pathlib import Path

CRITERIA_PATH = Path(__file__).with_name("patient_quality_criteria.json")


def load_criteria(path: Path = CRITERIA_PATH) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _has_value(field: str, row: dict) -> bool:
    value = row.get(field)
    if field == "diagnoses":
        # collect() of an empty OPTIONAL MATCH gives one entry with null code and name.
        return any((d or {}).get("code") or (d or {}).get("name") for d in (value or []))
    return value is not None and str(value).strip() != ""


def evaluate(row: dict | None, criteria: dict | None = None) -> dict:
    """Return which criteria the stored record meets, with the version used."""
    criteria = criteria or load_criteria()
    row = row or {}
    met, missing = [], []
    for c in criteria["criteria"]:
        (met if _has_value(c["field"], row) else missing).append(c["label"])
    return {
        "version": criteria["version"],
        "met": met,
        "missing": missing,
        "met_count": len(met),
        "total": len(criteria["criteria"]),
    }
