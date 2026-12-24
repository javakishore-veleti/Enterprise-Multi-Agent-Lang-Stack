"""v2: search the ontology's sample patients.

Without criteria the list shows the first 100 patients. More rows than that
are only shown when the user narrows the search with criteria.
"""

from fastapi import APIRouter, Depends, Query

from core.auth import verify_api_key
from core.dependencies import get_ontology

DEFAULT_ROWS = 100
router = APIRouter(prefix="/v2", tags=["v2 patients"], dependencies=[Depends(verify_api_key)])


def _contains(value: str | None, needle: str) -> bool:
    return needle.lower() in (value or "").lower()


@router.get("/patients/search")
def search_patients(
    name: str = Query("", max_length=100, description="Part of the patient name"),
    blood_group: str = Query("", max_length=10, description="Blood group, for example A+"),
    diagnosis: str = Query("", max_length=100, description="Part of a diagnosis name or code"),
):
    ontology = get_ontology()
    name, blood_group, diagnosis = name.strip(), blood_group.strip(), diagnosis.strip()
    criteria = bool(name or blood_group or diagnosis)

    matches = []
    for patient in ontology.get_patients():
        if name and not (_contains(patient["name"], name) or _contains(
            f"{patient.get('first_name') or ''} {patient.get('last_name') or ''}", name
        )):
            continue
        if blood_group and not _contains(patient.get("blood_group"), blood_group):
            continue
        if diagnosis:
            found = (ontology.get_patient_diagnoses(patient["name"]) or {}).get("diagnoses", [])
            if not any(
                _contains(d.get("diagnosis_name"), diagnosis) or _contains(d.get("diagnosis_code"), diagnosis)
                for d in found
            ):
                continue
        matches.append(patient)

    matches.sort(key=lambda p: p["name"])
    items = matches[:DEFAULT_ROWS]
    return {
        "criteria_applied": criteria,
        "total_matches": len(matches),
        "returned": len(items),
        "default_rows": DEFAULT_ROWS,
        "refine_required": len(matches) > len(items),
        "items": items,
    }
