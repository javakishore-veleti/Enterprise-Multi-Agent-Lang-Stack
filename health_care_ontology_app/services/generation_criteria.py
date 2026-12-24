"""Generation criteria for v2 patient data (options read from the OWL, validation).

The admin UI builds its checkboxes from ``criteria_options()``, which lists the
subclasses of a few OWL classes in the multi-million ontology copy. A request
is checked with ``validate_selection()`` before any batch is written.
"""

from __future__ import annotations

import copy
import re
import threading
from pathlib import Path
from typing import Any

from core.config import get_settings

MAX_RECORD_COUNT = 10_000_000
RECORDS_PER_FILE = 10_000
REQUIRED_GROUPS = ("departments", "treatments", "record_types")

# (key, label, OWL parent class). Options are the parent's subclasses.
GROUPS: tuple[tuple[str, str, str], ...] = (
    ("departments", "Departments", "Department"),
    ("treatments", "Treatments", "Treatment"),
    ("record_types", "Medical record types", "MedicalRecord"),
    ("lab_tests", "Laboratory tests", "LaboratoryTest"),
)

# Boundaries between words: "CardiologyDepartment" -> "Cardiology Department",
# and acronyms stay together: "ICUDepartment" -> "ICU Department".
_WORD_BOUNDARY = re.compile(r"(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])")

_CACHE: dict[str, dict[str, Any]] = {}
_CACHE_LOCK = threading.Lock()


def humanize(name: str) -> str:
    return _WORD_BOUNDARY.sub(" ", name)


def owl_path() -> Path:
    settings = get_settings()
    path = Path(settings["owl_multi_million_file"])
    if not path.is_absolute():
        path = Path(settings["project_root"]) / path
    return path.resolve()


def _load_classes(path: Path) -> dict[str, Any]:
    from owlready2 import World  # imported lazily: loading the OWL is slow

    world = World()  # private world: the copy shares its IRI with the main ontology
    onto = world.get_ontology(str(path)).load()
    return {cls.name: cls for cls in onto.classes()}


def _build_options(path: Path) -> dict[str, Any]:
    classes = _load_classes(path)
    groups = []
    for key, label, parent_name in GROUPS:
        parent = classes.get(parent_name)
        if parent is None:
            raise RuntimeError(f"OWL file has no class named {parent_name}")
        names = sorted({c.name for c in parent.descendants() if c.name != parent_name})
        groups.append({
            "key": key,
            "label": label,
            "options": [{"name": n, "label": humanize(n)} for n in names],
        })
    return {
        "owl_file": path.name,
        "groups": groups,
        "limits": {"max_records": MAX_RECORD_COUNT, "records_per_file": RECORDS_PER_FILE},
    }


def criteria_options() -> dict[str, Any]:
    """Return the criteria groups for the multi-million OWL (cached per file path)."""
    path = owl_path()
    cache_key = str(path)
    with _CACHE_LOCK:
        cached = _CACHE.get(cache_key)
    if cached is None:
        built = _build_options(path)
        with _CACHE_LOCK:
            cached = _CACHE.setdefault(cache_key, built)
    return copy.deepcopy(cached)


def validate_selection(raw: dict[str, Any]) -> dict[str, Any]:
    """Check a generation request and return its normalized form.

    Raises ``ValueError`` with a message that is safe to show the user.
    """
    record_count = raw.get("record_count")
    if isinstance(record_count, bool) or not isinstance(record_count, int):
        raise ValueError("record_count must be an integer")
    if not 1 <= record_count <= MAX_RECORD_COUNT:
        raise ValueError(f"record_count must be between 1 and {MAX_RECORD_COUNT}")

    options = criteria_options()
    valid = {g["key"]: {o["name"] for o in g["options"]} for g in options["groups"]}

    selection: dict[str, list[str]] = {}
    for key, _label, _parent in GROUPS:
        values = raw.get(key) or []
        if not isinstance(values, list) or not all(isinstance(v, str) for v in values):
            raise ValueError(f"{key} must be a list of names")
        unique = list(dict.fromkeys(values))
        if key in REQUIRED_GROUPS and not unique:
            raise ValueError(f"{key} must not be empty; select at least one option")
        unknown = [v for v in unique if v not in valid[key]]
        if unknown:
            raise ValueError(f"Unknown {key} option(s): {', '.join(unknown)}")
        selection[key] = unique

    return {"record_count": record_count, **selection}


def criteria_document(
    *,
    batch_name: str,
    requested_at: str,
    record_count: int,
    owl_file: str,
    selection: dict[str, Any],
) -> dict[str, Any]:
    """Content of the criteria JSON stored next to the patient files."""
    return {
        "batch_name": batch_name,
        "requested_at": requested_at,
        "record_count": record_count,
        "source": "owl",
        "owl_file": owl_file,
        "criteria": {key: list(selection[key]) for key, _l, _p in GROUPS},
    }
