"""
Build the patient-free copy of the healthcare ontology.

Reads the OWL file named by get_settings()["owl_file"], destroys every
individual (patient and other instance data) and keeps all classes and
properties, then writes the result to get_settings()["owl_multi_million_file"].

Idempotent: the output is always regenerated from the source file, so
running it again produces the same result. The source file is never
written to.

Usage (from health_care_ontology_app/):
    ../.venv/bin/python scripts/make_multi_million_ontology.py
"""

import os
import sys
from pathlib import Path

APP_ROOT = Path(__file__).resolve().parent.parent
if str(APP_ROOT) not in sys.path:
    sys.path.insert(0, str(APP_ROOT))

from owlready2 import World, destroy_entity  # noqa: E402

from core.config import get_settings  # noqa: E402


def _resolve(path_value: str) -> Path:
    path = Path(path_value)
    if not path.is_absolute():
        path = Path(get_settings()["project_root"]) / path
    return path.resolve()


def _counts(onto) -> dict:
    return {
        "classes": len(list(onto.classes())),
        "object_properties": len(list(onto.object_properties())),
        "data_properties": len(list(onto.data_properties())),
        "individuals": len(list(onto.individuals())),
    }


def build(source: Path, target: Path) -> dict:
    # A private World keeps this copy from colliding with any ontology
    # already loaded in the default world (both files share one IRI).
    world = World()
    onto = world.get_ontology(str(source)).load()
    before = _counts(onto)
    print(f"Source: {source}")
    print(f"Before: {before}")

    for individual in list(onto.individuals()):
        destroy_entity(individual)

    after = _counts(onto)
    print(f"After destroying individuals (in memory): {after}")

    if after["classes"] != before["classes"]:
        raise RuntimeError("Class count changed; refusing to write the copy.")

    target.parent.mkdir(parents=True, exist_ok=True)
    onto.save(file=str(target), format="rdfxml")
    print(f"Written: {target}")

    # Verify by reloading the written file in a fresh World.
    verify_world = World()
    reloaded = verify_world.get_ontology(str(target)).load()
    reloaded_counts = _counts(reloaded)
    print(f"Reloaded copy: {reloaded_counts}")

    if reloaded_counts["individuals"] != 0:
        raise RuntimeError("Copy still contains individuals.")
    if reloaded_counts["classes"] != before["classes"]:
        raise RuntimeError("Copy class count differs from source.")

    return {"before": before, "after": reloaded_counts, "target": str(target)}


def main() -> None:
    settings = get_settings()
    source = _resolve(settings["owl_file"])
    target = _resolve(settings["owl_multi_million_file"])

    if not source.exists():
        raise SystemExit(f"Source OWL file not found: {source}")
    if source == target:
        raise SystemExit("Target must differ from the source OWL file.")

    build(source, target)


if __name__ == "__main__":
    main()
